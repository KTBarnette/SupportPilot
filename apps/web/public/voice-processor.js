/* global AudioWorkletProcessor, registerProcessor, currentFrame, sampleRate */
const FRAME_SAMPLES = 480;
const REFERENCE_SIZE = 8192;
const REFERENCE_MASK = REFERENCE_SIZE - 1;
const MAX_DELAY = 5760; // Search the preceding 240 ms of speaker output.
const MIN_CORRELATION_SQUARED = 0.25;

class VoiceProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.position = 0;
    this.mic = new Float32Array(FRAME_SAMPLES);
    this.reference = new Float32Array(REFERENCE_SIZE);
    this.cursor = 0;
    this.lastOutput = -Infinity;
    this.lastGeneration = 0;
    this.port.onmessage = ({ data }) => {
      if (data.type === "play" && data.generation > this.lastGeneration) {
        this.lastGeneration = data.generation;
        this.playback = { samples: new Float32Array(data.samples), generation: data.generation, offset: 0 };
      } else if (data.type === "stop" && this.playback?.generation === data.generation) {
        this.stopped = this.playback.generation;
        this.playback = undefined;
      }
    };
  }

  emitFrame(contextTime) {
    const start = this.cursor - FRAME_SAMPLES;
    const overlap = Boolean(this.playback) || this.cursor - this.lastOutput <= MAX_DELAY + FRAME_SAMPLES;
    let rawEnergy = 0;
    let sampledEnergy = 0;
    for (let i = 0; i < FRAME_SAMPLES; i++) rawEnergy += this.mic[i] ** 2;
    for (let i = 0; i < FRAME_SAMPLES; i += 6) sampledEnergy += this.mic[i] ** 2;
    let delay = 0;
    let score = 0;
    let gain = 0;

    if (overlap && sampledEnergy > 0.0008) {
      const fit = (candidate) => {
        let referenceEnergy = 0;
        let dot = 0;
        for (let i = 0; i < FRAME_SAMPLES; i += 6) {
          const sample = this.reference[(start - candidate + i) & REFERENCE_MASK];
          referenceEnergy += sample * sample;
          dot += this.mic[i] * sample;
        }
        if (referenceEnergy <= 0.001) return;
        const match = dot * dot / (referenceEnergy * sampledEnergy);
        if (match > score) {
          score = match;
          delay = candidate;
          gain = dot / referenceEnergy;
        }
      };
      for (let candidate = 0; candidate <= MAX_DELAY; candidate += 12) fit(candidate);
      const coarse = delay;
      for (let candidate = Math.max(0, coarse - 11); candidate <= Math.min(MAX_DELAY, coarse + 11); candidate++) {
        fit(candidate);
      }
    }

    const pcm = new Int16Array(FRAME_SAMPLES);
    let residualEnergy = 0;
    const matched = score >= MIN_CORRELATION_SQUARED;
    for (let i = 0; i < FRAME_SAMPLES; i++) {
      const estimate = matched ? gain * this.reference[(start - delay + i) & REFERENCE_MASK] : 0;
      const residual = this.mic[i] - estimate;
      residualEnergy += residual * residual;
      pcm[i] = Math.round(Math.max(-1, Math.min(1, residual)) * 32767);
    }

    const { buffer } = pcm;
    this.port.postMessage({
      type: "mic",
      buffer,
      rawLevel: Math.sqrt(rawEnergy / FRAME_SAMPLES),
      level: Math.sqrt(residualEnergy / FRAME_SAMPLES),
      overlap,
      matched,
      contextTime,
    }, [buffer]);
  }

  process(inputs, outputs) {
    const input = inputs[0]?.[0];
    const output = outputs[0][0];
    const playback = this.playback;
    if (playback?.offset === 0) {
      this.port.postMessage({ type: "playback_started", generation: playback.generation });
    }
    for (let i = 0; i < output.length; i++) {
      const sample = playback && playback.offset < playback.samples.length
        ? playback.samples[playback.offset++]
        : 0;
      output[i] = sample;
      this.reference[this.cursor++ & REFERENCE_MASK] = sample;
      if (Math.abs(sample) >= 0.0001) this.lastOutput = this.cursor;
      this.mic[this.position++] = input?.[i] ?? 0;
      if (this.position === FRAME_SAMPLES) {
        this.emitFrame((currentFrame + i + 1) / sampleRate);
        this.position = 0;
      }
    }
    if (this.stopped !== undefined && !playback) {
      this.port.postMessage({
        type: "playback_stopped", generation: this.stopped, contextTime: currentFrame / sampleRate,
      });
      this.stopped = undefined;
    }
    if (playback && playback.offset === playback.samples.length) {
      this.playback = undefined;
      this.port.postMessage({ type: "playback_ended", generation: playback.generation });
    }
    return true;
  }
}
registerProcessor("supportpilot-voice", VoiceProcessor);
