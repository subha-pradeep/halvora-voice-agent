const QUIETEST_VOICE = 0.01
const LOUDER_THAN_NOISE = 3

// Decides whether a 20 ms piece of sound has a voice in it. We only use this
// to measure how long Aria takes to answer.
export class VoiceDetector {
  noise = 0.003

  isVoice(samples) {
    let sum = 0
    for (const sample of samples) sum += (sample / 32768) ** 2
    const loudness = Math.sqrt(sum / samples.length)

    // Follow the room: quickly when it gets quieter, slowly when it gets louder
    this.noise += (loudness - this.noise) * (loudness < this.noise ? 0.2 : 0.002)
    return loudness > Math.max(QUIETEST_VOICE, this.noise * LOUDER_THAN_NOISE)
  }
}
