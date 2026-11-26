/* global AudioWorkletProcessor, registerProcessor */
class VoiceProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.position = 0;
    this.frame = new Int16Array(480);
    this.energy = 0;
  }

  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!samples) return true;
    // The capture context is explicitly opened at 24 kHz.
    for (const sample of samples) {
      this.energy += sample * sample;
      this.frame[this.position++] = Math.round(Math.max(-1, Math.min(1, sample)) * 32767);
      if (this.position === this.frame.length) {
        const { buffer } = this.frame;
        this.port.postMessage({ buffer, level: Math.sqrt(this.energy / this.frame.length) }, [buffer]);
        this.frame = new Int16Array(480);
        this.position = 0;
        this.energy = 0;
      }
    }
    return true;
  }
}
registerProcessor("supportpilot-voice", VoiceProcessor);
