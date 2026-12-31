// Plays Aria's voice, which arrives in many small pieces, without gaps.
export class Player {
  constructor({ sampleRate, bufferSeconds, onSilence }) {
    this.context = new AudioContext({ sampleRate })
    this.bufferSeconds = bufferSeconds
    this.onSilence = onSilence
    this.playing = new Set()
    this.nextStart = 0
  }

  get isPlaying() {
    return this.playing.size > 0
  }

  // Returns the moment this piece can be heard, on the performance.now() clock
  play(bytes) {
    const { context } = this
    const samples = new Int16Array(bytes)
    const buffer = context.createBuffer(1, samples.length, context.sampleRate)
    const channel = buffer.getChannelData(0)
    for (let i = 0; i < samples.length; i += 1) channel[i] = samples[i] / 32768

    // After a silence, wait a moment, so that a late piece doesn't cause a gap
    if (this.nextStart < context.currentTime) {
      this.nextStart = context.currentTime + this.bufferSeconds
    }
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    source.start(this.nextStart)

    this.playing.add(source)
    source.onended = () => {
      if (this.playing.delete(source) && this.playing.size === 0) this.onSilence()
    }

    const delay = this.nextStart - context.currentTime + (context.outputLatency || 0)
    this.nextStart += buffer.duration
    return performance.now() + delay * 1000
  }

  // The guest interrupted, so stop at once
  clear() {
    for (const source of this.playing) {
      source.onended = null
      source.stop()
    }
    this.playing.clear()
    this.nextStart = 0
  }

  close() {
    this.clear()
    this.context.close()
  }
}
