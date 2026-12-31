import { saveMetric } from "@/api"
import workletUrl from "@/audio/mic-worklet.js?url&no-inline"
import { Player } from "@/audio/player"
import { VoiceDetector } from "@/audio/vad"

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
    const microphone = new AudioWorkletNode(this.micContext, "mic")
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
    if (this.voice.isVoice(new Int16Array(frame))) this.lastVoiceAt = performance.now()
    // The player exists once the server is ready to listen
    if (this.player && this.socket.readyState === WebSocket.OPEN) this.socket.send(frame)
  }

  voice = new VoiceDetector()

  playSound(bytes) {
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
