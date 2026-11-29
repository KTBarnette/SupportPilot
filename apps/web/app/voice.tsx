"use client";

import { useEffect, useImperativeHandle, useRef, useState, type ReactNode, type Ref } from "react";

import { Icon } from "./icons";

type Message = { role: "user" | "assistant"; content: string };
type WorkletEvent =
  | { type: "mic"; buffer: ArrayBuffer; level: number; rawLevel: number; overlap: boolean; matched: boolean; contextTime: number }
  | { type: "playback_started" | "playback_ended"; generation: number }
  | { type: "playback_stopped"; generation: number; contextTime: number };
const MIC_CONSTRAINTS = {
  channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: false,
};
type VoiceEvent =
  | { type: "ready"; history: Message[] }
  | { type: "partial" | "final"; generation: number; text: string }
  | { type: "answer_request" | "playback_error" | "playback_cancelled"; generation: number }
  | { type: "answer"; generation: number; text: string; shortened?: boolean }
  | { type: "playback"; generation: number; wav: string }
  | { type: "turn_error"; generation: number; message: string; reason: string }
  | { type: "error"; message: string };

type Capture = {
  events: AbortController;
  context?: AudioContext;
  stream?: MediaStream;
  socket?: WebSocket;
  node?: AudioWorkletNode;
  playbackTimer?: number;
  captureTimer?: number;
};

function release(capture: Capture) {
  capture.events.abort();
  window.clearTimeout(capture.captureTimer);
  window.clearTimeout(capture.playbackTimer);
  capture.socket?.close();
  capture.node?.disconnect();
  capture.stream?.getTracks().forEach((track) => track.stop());
  if (capture.context) void capture.context.close().catch(() => {});
}

export type VoiceHandle = { stop: () => void };

export default function Voice({ refresh, ref, activity, onDiagnostics, children }: {
  refresh: () => Promise<{ voice_enabled?: boolean } | null>; ref: Ref<VoiceHandle>; activity?: string;
  onDiagnostics: (events: string[]) => void; children: ReactNode;
}) {
  const active = useRef<Capture | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [status, setStatus] = useState("Voice off");
  const [caption, setCaption] = useState("");
  const [answerNote, setAnswerNote] = useState("");
  const [wave, setWave] = useState<number[]>(Array(24).fill(0));
  const [diagnostics, setDiagnostics] = useState<string[]>([]);
  const [microphone, setMicrophone] = useState("");
  const [interruption, setInterruption] = useState("");

  useEffect(() => { onDiagnostics(diagnostics); }, [diagnostics, onDiagnostics]);

  function stop(message = "Voice off", capture = active.current) {
    if (!capture || active.current !== capture) return;
    active.current = null;
    release(capture);
    setEnabled(false);
    setCaption("");
    setWave(Array(24).fill(0));
    setStatus(message);
  }

  useImperativeHandle(ref, () => ({ stop: () => stop() }));

  useEffect(() => () => {
    const capture = active.current;
    active.current = null;
    if (capture) release(capture);
  }, []);

  async function start() {
    const capture: Capture = { events: new AbortController() };
    const listener = { signal: capture.events.signal };
    function recover(reason: string) {
      stop(`${reason} Select Start voice to reconnect. Your conversation is kept.`, capture);
    }
    active.current = capture;
    setEnabled(true);
    setStatus("Connecting");
    setInterruption("");
    setDiagnostics([]);
    setAnswerNote("");
    setMicrophone("");
    const startedAt = performance.now();
    function trace(event: string) {
      const timestamp = Math.round(performance.now() - startedAt);
      setDiagnostics((entries) => [...entries.slice(-63), `${timestamp} ms · ${event}`]);
    }

    try {
      const snapshot = await refresh();
      if (active.current !== capture) return;
      if (!snapshot || snapshot.voice_enabled === false) {
        stop(snapshot ? "Live voice is disabled." : "Conversation unavailable. Reconnect to try again.", capture);
        return;
      }
      const media = navigator.mediaDevices;
      if (!media?.getUserMedia || !window.AudioContext) {
        throw new Error("Microphone access requires a supported browser on localhost.");
      }

      capture.context = new AudioContext({ sampleRate: 24000 });
      const stream = await media.getUserMedia({ audio: MIC_CONSTRAINTS });
      if (active.current !== capture) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      capture.stream = stream;
      const input = stream.getAudioTracks()[0];
      const inputLost = () => recover("Microphone disconnected.");
      if (!input || input.readyState === "ended") {
        inputLost();
        return;
      }
      const { channelCount, sampleRate, echoCancellation, noiseSuppression, autoGainControl } = input.getSettings();
      setMicrophone(JSON.stringify({ channelCount, sampleRate, echoCancellation, noiseSuppression, autoGainControl }));
      input.addEventListener("ended", inputLost, listener);
      stream.addEventListener("removetrack", inputLost, listener);
      const context = capture.context;
      await context.resume();
      await context.audioWorklet.addModule("/voice-processor.js");
      if (active.current !== capture) return;
      const node = new AudioWorkletNode(context, "supportpilot-voice", {
        channelCount: 1, channelCountMode: "explicit", outputChannelCount: [1],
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
      let acceptedAnswer = 0;
      let acceptedPlayback = 0;
      let retiredPlayback = 0;
      let playing = 0;
      let cancelRequested: { generation: number; contextTime: number } | undefined;
      let loggedEcho = false;
      const preRoll: ArrayBuffer[] = [];

      function checkCapture() {
        if (!ready || active.current !== capture) return;
        window.clearTimeout(capture.captureTimer);
        if (input.muted || context.state !== "running") {
          capture.captureTimer = window.setTimeout(() => {
            if (input.muted || context.state !== "running") {
              recover("Microphone audio was interrupted.");
            }
          }, 1500);
        }
      }

      function watchPlayback(delay: number) {
        window.clearTimeout(capture.playbackTimer);
        capture.playbackTimer = window.setTimeout(() => recover("Audio playback stopped responding."), delay);
      }

      async function play(turn: number, wav: string) {
        try {
          const binary = window.atob(wav);
          const bytes = new Uint8Array(binary.length);
          for (let i = 0; i < bytes.length; i++) bytes[i] = binary.charCodeAt(i);
          const audio = await context.decodeAudioData(bytes.buffer);
          if (active.current !== capture || generation !== turn || turn <= retiredPlayback) return;
          const samples = audio.getChannelData(0).slice();
          playing = turn;
          loggedEcho = false;
          watchPlayback(Math.ceil(audio.duration * 1000) + 5000);
          node.port.postMessage({ type: "play", generation: turn, samples: samples.buffer }, [samples.buffer]);
        } catch {
          if (active.current === capture && generation === turn && turn > retiredPlayback) {
            window.clearTimeout(capture.playbackTimer);
            trace(`Turn ${turn}: playback decode failed`);
            setStatus("Playback unavailable. You can keep speaking.");
          }
        }
      }

      socket.onmessage = ({ data }) => {
        if (active.current !== capture) return;
        const event: VoiceEvent = JSON.parse(data);
        if (event.type === "error") {
          stop(event.message, capture);
          return;
        }
        if (event.type === "ready") {
          void refresh();
          context.createMediaStreamSource(stream).connect(node);
          node.connect(context.destination);
          ready = true;
          media.addEventListener("devicechange", () => recover("Audio devices changed."), listener);
          input.addEventListener("mute", checkCapture, listener);
          input.addEventListener("unmute", checkCapture, listener);
          context.addEventListener("statechange", checkCapture, listener);
          checkCapture();
          trace("Voice connection ready");
          setStatus("Listening");
          return;
        }
        if (event.generation !== generation) return;
        if (event.type === "answer_request") {
          trace(`Turn ${generation}: model request attempted`);
        } else if (event.type === "partial") {
          setCaption((previous) => (previous + event.text).slice(-800));
        } else if (event.type === "final") {
          phase = "idle";
          setCaption("");
          if (event.text) void refresh();
          trace(`Turn ${generation}: ${event.text ? "final transcript received" : "empty transcript"}`);
          setStatus(event.text ? "Thinking" : "No speech transcribed. Listening.");
        } else if (event.type === "answer" && generation > acceptedAnswer) {
          acceptedAnswer = generation;
          void refresh();
          trace(`Turn ${generation}: ${event.shortened ? "answer shortened at output limit" : "answer received"}`);
          if (event.shortened) setAnswerNote("The reply reached its output limit. Showing the complete sentence.");
          setStatus("Preparing playback");
          watchPlayback(8000);
        } else if (event.type === "playback_cancelled") {
          retiredPlayback = generation;
          window.clearTimeout(capture.playbackTimer);
          if (playing === generation) {
            node.port.postMessage({ type: "stop", generation });
            playing = 0;
          }
          trace(`Turn ${generation}: playback superseded by another turn`);
          setStatus("Playback stopped for a newer turn. Listening.");
          setInterruption("Playback interrupted by a newer turn.");
        } else if (event.type === "playback" && generation > Math.max(acceptedPlayback, retiredPlayback)) {
          acceptedPlayback = event.generation;
          void play(event.generation, event.wav);
        } else if (event.type === "playback_error" && generation > Math.max(acceptedPlayback, retiredPlayback)) {
          window.clearTimeout(capture.playbackTimer);
          trace(`Turn ${generation}: playback synthesis failed`);
          setStatus("Playback unavailable. You can keep speaking.");
        } else if (event.type === "turn_error") {
          trace(`Turn ${generation}: answer failed (${event.reason})`);
          setStatus(event.message);
        }
      };
      socket.onclose = () => {
        if (active.current !== capture) return;
        trace("Voice connection closed");
        stop("Voice disconnected. Start voice to reconnect.", capture);
      };
      socket.onerror = () => {
        if (active.current !== capture) return;
        trace("Voice connection unavailable");
        stop("Voice connection unavailable.", capture);
      };

      node.addEventListener("processorerror", () => recover("Audio processing failed."), listener);
      node.port.onmessage = ({ data }: MessageEvent<WorkletEvent>) => {
        if (!ready || active.current !== capture || socket.readyState !== WebSocket.OPEN) return;
        if (data.type === "playback_stopped") {
          if (cancelRequested?.generation === data.generation) {
            const elapsed = Math.round((data.contextTime - cancelRequested.contextTime) * 1000);
            trace(`Turn ${data.generation}: render silence confirmed ${elapsed} ms after the detected audio frame`);
            if (elapsed >= 0 && elapsed <= 5000) {
              socket.send(JSON.stringify({ type: "render_stop", generation: data.generation, elapsed_ms: elapsed }));
            }
            cancelRequested = undefined;
          }
          return;
        }
        if (data.type !== "mic") {
          if (data.generation !== playing) return;
          if (data.type === "playback_started") {
            trace(`Turn ${playing}: playback rendering started`);
            setStatus("Speaking");
          } else {
            trace(`Turn ${playing}: playback rendering ended`);
            playing = 0;
            window.clearTimeout(capture.playbackTimer);
            setStatus("Listening");
          }
          return;
        }
        const { buffer, level, rawLevel, overlap, matched } = data;
        if (matched && !loggedEcho && rawLevel >= .018 && level < .025) {
          trace(`Turn ${generation}: playback echo rejected (mic ${rawLevel.toFixed(3)}, residual ${level.toFixed(3)})`);
          loggedEcho = true;
        }
        if (++waveTick % 3 === 0) {
          setWave((previous) => [...previous.slice(1), Math.min(1, rawLevel * 5)]);
        }
        if (phase === "waiting") return;
        const loud = level >= (phase === "idle" && overlap ? 0.025 : 0.018);
        if (phase === "idle") {
          preRoll.push(buffer);
          if (preRoll.length > 8) preRoll.shift();
          voiced = loud ? voiced + 1 : 0;
          const needed = overlap ? 6 : 3;
          if (voiced < needed) return;
          trace(`Turn ${generation + 1}: speech onset accepted after ${needed * 20} ms (mic ${rawLevel.toFixed(3)}, residual ${level.toFixed(3)})`);
          window.clearTimeout(capture.playbackTimer);
          if (playing) {
            cancelRequested = { generation: playing, contextTime: data.contextTime };
            node.port.postMessage({ type: "stop", generation: playing });
            trace(`Turn ${playing}: playback stop requested`);
            setInterruption("Interrupted by speech.");
            playing = 0;
          }
          generation++;
          phase = "recording";
          silent = 0;
          frames = preRoll.length;
          setCaption("");
          setAnswerNote("");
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
          trace(`Turn ${generation}: audio committed`);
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

  const voiceTone = status === "Speaking" ? "speaking" : status === "Listening" || status === "Recording" ? "listening"
    : enabled ? "processing" : "idle";

  return (
    <section id="voice" className="surface voice-card" aria-label="Voice support" data-voice={voiceTone}>
      <header className="section-head">
        <span className="utility-icon"><Icon name="mic" /></span>
        <div><h2>Voice support</h2><p>Speak a question and follow the transcript.</p></div>
        <button className={enabled ? "voice-stop" : "voice-start"} type="button" onClick={() => enabled ? stop() : void start()}>
          <Icon name={enabled ? "stop" : "mic"} size={15} />{enabled ? "Stop voice" : "Start voice"}
        </button>
      </header>
      <div className="voice-console">
        <div className="voice-console-head">
          <p role="status"><span className="status-dot" data-active={enabled} />{status}</p>
          {enabled && <span className="voice-channel">Microphone input</span>}
        </div>
        <div className="waveform" role="img" aria-label="Microphone waveform">
          {wave.map((value, index) => <span key={index} style={{ height: `${4 + 36 * value}px` }} />)}
        </div>
        <div className="voice-caption"><span>Live transcript</span><p aria-label="Live caption" aria-live="polite">{caption}</p></div>
        {activity && enabled && <p className="voice-notice" aria-live="polite">{activity}</p>}
        {interruption && enabled && <p className="voice-notice" aria-live="polite"><Icon name="activity" size={15} />{interruption}</p>}
        {answerNote && <p className="voice-notice" aria-live="polite">{answerNote}</p>}
      </div>
      <p className="voice-safety">Use fictional details. Voice may send audio for transcription. Replies use synthesized audio.</p>
      <div className="voice-details">
        <details className="inspect-block">
          <summary>Voice diagnostics <Icon name="chevron" size={14} /></summary>
          <p>Playback uses a synthesized voice.</p>
          <p>Requested microphone settings <code>{JSON.stringify(MIC_CONSTRAINTS)}</code></p>
          <p>Negotiated microphone settings <code>{microphone || "unavailable"}</code></p>
          <p>Render events measure the browser audio graph. Audible output and stop timing require physical observation.</p>
          <ol aria-label="Voice events">{diagnostics.map((entry, index) => <li key={index}>{entry}</li>)}</ol>
        </details>
        {children}
      </div>
    </section>
  );
}
