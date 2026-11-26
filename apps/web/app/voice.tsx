"use client";

import { useEffect, useRef, useState } from "react";

type Message = { role: "user" | "assistant"; content: string };
type Frame = { buffer: ArrayBuffer; level: number };
type VoiceEvent =
  | { type: "ready"; history: Message[] }
  | { type: "partial" | "final" | "answer"; generation: number; text: string }
  | { type: "turn_error"; generation: number; message: string }
  | { type: "error"; message: string };

type Capture = {
  context?: AudioContext;
  stream?: MediaStream;
  socket?: WebSocket;
  node?: AudioWorkletNode;
  speech?: SpeechSynthesisUtterance;
};

function release(capture: Capture) {
  capture.socket?.close();
  capture.node?.disconnect();
  capture.stream?.getTracks().forEach((track) => track.stop());
  if (capture.context) void capture.context.close().catch(() => {});
  if (capture.speech) window.speechSynthesis?.cancel();
}

export default function Voice() {
  const active = useRef<Capture | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [status, setStatus] = useState("Voice off");
  const [caption, setCaption] = useState("");
  const [history, setHistory] = useState<Message[]>([]);
  const [wave, setWave] = useState<number[]>(Array(24).fill(0));
  const [interruption, setInterruption] = useState<number | null>(null);

  function stop(message = "Voice off", capture = active.current) {
    if (!capture || active.current !== capture) return;
    active.current = null;
    release(capture);
    setEnabled(false);
    setCaption("");
    setWave(Array(24).fill(0));
    setStatus(message);
  }

  useEffect(() => () => {
    const capture = active.current;
    active.current = null;
    if (capture) release(capture);
  }, []);

  async function start() {
    const capture: Capture = {};
    active.current = capture;
    setEnabled(true);
    setStatus("Connecting");
    setInterruption(null);
    window.speechSynthesis?.getVoices();

    try {
      const response = await fetch("/api/sessions", { method: "POST" });
      if (active.current !== capture) return;
      if (!response.ok) {
        const { detail } = await response.json();
        stop(typeof detail === "string" ? detail : "Voice session unavailable.", capture);
        return;
      }
      const { history } = await response.json();
      if (active.current !== capture) return;
      setHistory(history);
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
        throw new Error("Microphone access requires a supported browser on localhost.");
      }

      capture.context = new AudioContext({ sampleRate: 24000 });
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (active.current !== capture) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      capture.stream = stream;
      for (const track of stream.getTracks()) {
        track.addEventListener("ended", () => stop("Microphone disconnected.", capture));
      }
      const context = capture.context;
      await context.resume();
      await context.audioWorklet.addModule("/voice-processor.js");
      if (active.current !== capture) return;
      const node = new AudioWorkletNode(context, "supportpilot-voice", {
        channelCount: 1, channelCountMode: "explicit",
      });
      capture.node = node;
      const socket = new WebSocket(new URL("/api/voice", location.href.replace(/^http/, "ws")));
      capture.socket = socket;

      let ready = false;
      let generation = 0;
      let phase: "idle" | "recording" | "waiting" = "idle";
      let voiced = 0;
      let silent = 0;
      let frames = 0;
      let waveTick = 0;
      const preRoll: ArrayBuffer[] = [];

      function append(role: Message["role"], text: string) {
        setHistory((previous) => [...previous, { role, content: text }].slice(-6));
      }

      function speak(text: string) {
        const synth = window.speechSynthesis;
        const voice = synth?.getVoices().find((option) => option.localService && /^en\b/i.test(option.lang));
        if (!voice) {
          setStatus("Answer ready. No local English playback voice is available.");
          return;
        }
        const speech = new SpeechSynthesisUtterance(text);
        speech.voice = voice;
        capture.speech = speech;
        const finish = (message: string) => {
          if (active.current === capture && capture.speech === speech) {
            capture.speech = undefined;
            setStatus(message);
          }
        };
        speech.onend = () => finish("Listening");
        speech.onerror = () => finish("Playback unavailable. Listening.");
        setStatus("Speaking");
        synth.speak(speech);
      }

      socket.onmessage = ({ data }) => {
        if (active.current !== capture) return;
        const event: VoiceEvent = JSON.parse(data);
        if (event.type === "error") {
          stop(event.message, capture);
          return;
        }
        if (event.type === "ready") {
          setHistory(event.history);
          context.createMediaStreamSource(stream).connect(node);
          const mute = context.createGain();
          mute.gain.value = 0;
          node.connect(mute).connect(context.destination);
          ready = true;
          setStatus("Listening");
          return;
        }
        if (event.generation !== generation) return;
        if (event.type === "partial") {
          setCaption((previous) => (previous + event.text).slice(-800));
        } else if (event.type === "final") {
          phase = "idle";
          setCaption("");
          if (event.text) append("user", event.text);
          setStatus(event.text ? "Thinking" : "No speech transcribed. Listening.");
        } else if (event.type === "answer") {
          append("assistant", event.text);
          speak(event.text);
        } else if (event.type === "turn_error") {
          setStatus(event.message);
        }
      };
      socket.onclose = () => stop("Voice disconnected. Start voice to reconnect.", capture);
      socket.onerror = () => stop("Voice connection unavailable.", capture);

      node.port.onmessage = ({ data: { buffer, level } }: MessageEvent<Frame>) => {
        if (!ready || active.current !== capture || socket.readyState !== WebSocket.OPEN) return;
        if (++waveTick % 3 === 0) {
          setWave((previous) => [...previous.slice(1), Math.min(1, level * 5)]);
        }
        if (phase === "waiting") return;
        const loud = level >= 0.018;
        if (phase === "idle") {
          preRoll.push(buffer);
          if (preRoll.length > 8) preRoll.shift();
          voiced = loud ? voiced + 1 : 0;
          if (voiced < 3) return;
          const detected = performance.now();
          if (capture.speech) {
            capture.speech = undefined;
            window.speechSynthesis.cancel();
            setInterruption(Math.round(performance.now() - detected));
          }
          generation++;
          phase = "recording";
          silent = 0;
          frames = preRoll.length;
          setCaption("");
          setStatus("Recording");
          socket.send("start");
          for (const frame of preRoll) socket.send(frame);
          preRoll.length = 0;
          return;
        }

        if (socket.bufferedAmount > 48_000) {
          stop("Voice network backlog. Reconnect to continue.", capture);
          return;
        }
        socket.send(buffer);
        frames++;
        silent = loud ? 0 : silent + 1;
        if (silent >= 30 || frames >= 600) {
          phase = "waiting";
          voiced = 0;
          socket.send("commit");
          setStatus("Transcribing");
        }
      };
    } catch (error) {
      let message = "Unable to start microphone capture.";
      if (error instanceof DOMException && error.name === "NotAllowedError") {
        message = "Microphone permission denied.";
      } else if (error instanceof Error && error.message.startsWith("Microphone access requires")) {
        message = error.message;
      }
      stop(message, capture);
    }
  }

  return (
    <section aria-label="Voice feasibility test">
      <p>Use fictional details only. Audio is sent for live transcription.</p>
      <button type="button" onClick={() => enabled ? stop() : void start()}>
        {enabled ? "Stop voice" : "Start voice"}
      </button>
      <p role="status">{status}</p>
      <div className="waveform" role="img" aria-label="Microphone waveform">
        {wave.map((value, index) => <span key={index} style={{ height: `${4 + 36 * value}px` }} />)}
      </div>
      {interruption !== null && <p>Playback cancel call after detection: {interruption} ms</p>}
      <p aria-label="Live caption" aria-live="polite">{caption}</p>
      <ol aria-label="Conversation">
        {history.map(({ role, content }, index) => (
          <li key={index}><strong>{role === "user" ? "You" : "SupportPilot"}</strong> {content}</li>
        ))}
      </ol>
    </section>
  );
}
