import { saveMetric } from "@/api"
import { MicCheck, microphoneName } from "@/audio/mic-check"
import workletUrl from "@/audio/mic-worklet.js?url&no-inline"
import { Player } from "@/audio/player"
import { VoiceDetector } from "@/audio/vad"

const FRAME_MS = 20 // how much sound the microphone sends at a time
const BUFFER_SECONDS = { standard: 0.15, low: 0.04 }

const MICROPHONE = {
  // Without echo cancellation, Aria would hear and interrupt herself
  audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
}

const MIC_PROBLEMS = {
  NotAllowedError: "mic-blocked",
  NotFoundError: "mic-missing",
  NotReadableError: "mic-busy",
}

// One conversation with Aria. It starts straight away, and tells the page what
// happens through onEvent. Create it in a click, or browsers won't allow sound.
export class Call {
  ended = false
  lastVoiceAt = 0
  waitingSince = null // when the guest stopped talking, until Aria is heard
  waitMs = null // how long that was, until the server's timings arrive

  constructor(mode, onEvent) {
    this.mode = mode
    this.onEvent = onEvent
    this.start().catch((error) => this.fail(MIC_PROBLEMS[error.name] ?? "mic-failed"))
  }

  async start() {
    if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
      this.fail("unsupported")
      return
    }
    this.micContext = new AudioContext()
    const stream = await navigator.mediaDevices.getUserMedia(MICROPHONE)
    this.stream = stream
    if (this.ended) {
      this.release()
      return
    }
    await this.micContext.audioWorklet.addModule(workletUrl)
    if (this.ended) return

    stream.getAudioTracks()[0].onended = () => this.fail("mic-missing")
    // Mixes both channels of a stereo microphone, in case only one has a voice
    const microphone = new AudioWorkletNode(this.micContext, "mic", {
      channelCount: 1,
      channelCountMode: "explicit",
    })
    microphone.port.onmessage = ({ data }) => this.sendSound(data)
    this.micContext.createMediaStreamSource(stream).connect(microphone)
    // It makes no sound, but some browsers only run what leads to the speaker
    microphone.connect(this.micContext.destination)

    this.connect()
  }

  connect() {
    const url = new URL(`/ws/talk?profile=${this.mode}`, window.location.href)
    url.protocol = url.protocol.replace("http", "ws")
    this.socket = new WebSocket(url)
    this.socket.binaryType = "arraybuffer"
    this.socket.onopen = () => this.socket.send(JSON.stringify({ type: "start" }))
    this.socket.onclose = () => this.fail("lost")
    this.socket.onmessage = ({ data }) => {
      if (this.ended) return
      if (typeof data === "string") this.receive(JSON.parse(data))
      else this.playSound(data)
    }
  }

  receive(message) {
    if (message.type === "ready") {
      this.player = new Player({
        sampleRate: message.sample_rate,
        bufferSeconds: BUFFER_SECONDS[this.mode],
        onSilence: () => this.onEvent({ type: "silence" }),
      })
    } else if (message.type === "clear") {
      this.player.clear()
      this.waitingSince = null
    } else if (message.type === "transcript_interim") {
      this.tellMic(this.micCheck.heard())
    } else if (message.type === "transcript_final") {
      this.waitingSince = this.lastVoiceAt
      this.waitMs = null
    } else if (message.type === "turn_metrics") {
      this.saveTurn(message)
    } else if (message.type === "error") {
      this.fail(message.code, message.message)
      return
    }
    this.onEvent(message)
  }

  sendSound(frame) {
    const isVoice = this.voice.isVoice(new Int16Array(frame))
    if (isVoice) this.lastVoiceAt = performance.now()
    // The player exists once the server is ready to listen
    if (!this.player || this.socket.readyState !== WebSocket.OPEN) return
    this.socket.send(frame)
    // While Aria speaks, the guest listens, and the microphone may hear her
    if (this.greeted && !this.player.isPlaying) this.tellMic(this.micCheck.add(FRAME_MS, isVoice))
  }

  tellMic(unheard) {
    if (unheard === undefined) return
    const name = microphoneName(this.stream.getAudioTracks()[0].label)
    this.onEvent({ type: "microphone", unheard: unheard ? { name } : null })
  }

  voice = new VoiceDetector()
  micCheck = new MicCheck()
  greeted = false // Aria has started to speak

  playSound(bytes) {
    this.greeted = true
    const heardAt = this.player.play(bytes)
    this.onEvent({ type: "sound" })
    if (this.waitingSince) {
      this.waitMs = Math.round(heardAt - this.waitingSince)
      this.waitingSince = null
      this.onEvent({ type: "latency", ms: this.waitMs })
    }
  }

  saveTurn(timings) {
    if (this.waitMs === null) return
    saveMetric({
      platform: "web",
      mode: this.mode,
      voice_to_voice_ms: this.waitMs,
      end_of_turn_ms: timings.end_of_turn_ms,
      llm_ttft_ms: timings.llm_ttft_ms,
      tts_ttfb_ms: timings.tts_ttfb_ms,
      response_ms: timings.response_ms,
      llm_provider: timings.provider,
      llm_model: timings.model,
      fallback_used: timings.fallback_used,
    })
    this.waitMs = null
  }

  fail(code, message) {
    if (this.ended) return
    this.release()
    this.onEvent({ type: "error", code, message })
  }

  end() {
    if (this.ended) return
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ type: "stop" }))
    }
    this.release()
    this.onEvent({ type: "ended" })
  }

  // Turns off the microphone and closes everything
  release() {
    this.ended = true
    this.stream?.getTracks().forEach((track) => track.stop())
    this.socket?.close()
    this.player?.close()
    if (this.micContext && this.micContext.state !== "closed") this.micContext.close()
  }
}
