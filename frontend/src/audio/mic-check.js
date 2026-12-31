const PATIENCE_MS = 6000
const VOICE_MS = 200 // shorter sounds can be a click or a cough

// Notices that the guest hasn't been heard at all, which often means that the
// wrong microphone is chosen. One real word proves that it works.
export class MicCheck {
  heardMs = 0
  waitedMs = 0
  working = false

  // Returns true or false when "we can't hear you" starts or stops being true
  add(ms, isVoice) {
    if (this.working) return undefined
    if (isVoice) this.heardMs += ms
    if (this.heardMs >= VOICE_MS) return this.heard()
    const before = this.waitedMs
    this.waitedMs += ms
    return before < PATIENCE_MS && this.waitedMs >= PATIENCE_MS ? true : undefined
  }

  heard() {
    if (this.working) return undefined
    this.working = true
    return this.waitedMs >= PATIENCE_MS ? false : undefined
  }
}

// "Default - USB Earphones (04e8:a051)" -> "USB Earphones"
export function microphoneName(label) {
  return label.replace(/^(Default|Communications) - /, "").replace(/ \([0-9a-f]{4}:[0-9a-f]{4}\)$/i, "")
}
