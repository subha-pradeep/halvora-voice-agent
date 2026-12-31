// Runs in the browser's audio thread. Turns the microphone's sound (often
// 48,000 samples a second) into what the server expects: 16,000 samples a
// second, as 16-bit numbers, in pieces of 20 ms.
//
// This file is loaded on its own, so it can't import anything.

const TARGET_RATE = 16000
const FRAME_SAMPLES = 320

// A microphone that delivers nothing counts as silent
const SILENCE = new Float32Array(128)

class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.step = sampleRate / TARGET_RATE // input samples for each output sample
    this.position = 0
    this.sum = 0
    this.count = 0
    this.average = 0
    this.frame = new Int16Array(FRAME_SAMPLES)
    this.filled = 0
  }

  process([input]) {
    for (const sample of input[0] ?? SILENCE) {
      this.sum += sample
      this.count += 1
      this.position += 1
      while (this.position >= this.step) {
        this.position -= this.step
        // The average of the samples in between keeps hiss out of the result
        if (this.count > 0) this.average = this.sum / this.count
        this.sum = 0
        this.count = 0
        this.add(this.average)
      }
    }
    return true
  }

  add(sample) {
    this.frame[this.filled] = Math.max(-1, Math.min(1, sample)) * 32767
    this.filled += 1
    if (this.filled === FRAME_SAMPLES) {
      this.port.postMessage(this.frame.buffer, [this.frame.buffer])
      this.frame = new Int16Array(FRAME_SAMPLES)
      this.filled = 0
    }
  }
}

registerProcessor("mic", MicProcessor)
