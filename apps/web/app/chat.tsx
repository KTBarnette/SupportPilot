"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Voice, { type VoiceHandle } from "./voice";

type Citation = { kind: "policy" | "agreement"; id: string; title: string; revision: string; section: string };
type Message = { role: "user" | "assistant"; content: string; citations?: Citation[] };
type Active = { id: string; modality: "chat" | "voice"; draft: string };
type Snapshot = { history: Message[]; active: Active | null; cursor: number; chat_enabled: boolean; voice_enabled?: boolean };
type TurnEvent = {
  sequence: number;
  turn_id: string;
  modality: Active["modality"];
  type: "started" | "message" | "delta" | "completed" | "failed" | "cancelled"
    | "retrieval_started" | "evidence_checked" | "policy_result";
  payload: { role?: Message["role"]; content?: string; citations?: Citation[]; text?: string; message?: string };
};

export default function Chat() {
  const [history, setHistory] = useState<Message[]>([]);
  const [active, setActive] = useState<Active | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [available, setAvailable] = useState(false);
  const [turnStatus, setTurnStatus] = useState("");
  const [connection, setConnection] = useState("Connecting");
  const [connectionEpoch, setConnectionEpoch] = useState(0);
  const cursor = useRef(0);
  const messages = useRef<HTMLOListElement>(null);
  const voice = useRef<VoiceHandle>(null);
  const bootstrap = useRef<Promise<Snapshot | null> | null>(null);
  const pending = useRef<{ id: string; text: string } | null>(null);

  const refresh = useCallback(async () => {
    if (bootstrap.current) return bootstrap.current;
    const load = async () => {
      const response = await fetch("/api/sessions", { method: "POST", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error("Conversation unavailable. Reconnect to try again.");
      const snapshot: Snapshot = await response.json();
      if ((snapshot.cursor ?? 0) < cursor.current) return snapshot;
      cursor.current = snapshot.cursor ?? 0;
      setHistory(snapshot.history);
      setActive(snapshot.active ?? null);
      setAvailable(snapshot.chat_enabled === true);
      return snapshot;
    };
    const task = load().catch(() => {
      setConnection("Conversation unavailable. Reconnect to try again.");
      return null;
    }).finally(() => {
      bootstrap.current = null;
    });
    bootstrap.current = task;
    return task;
  }, []);

  useEffect(() => {
    let stream: EventSource | undefined;
    let disposed = false;
    function receive({ data }: MessageEvent<string>) {
      const event: TurnEvent = JSON.parse(data);
      if (event.sequence <= cursor.current) return;
      cursor.current = event.sequence;
      const { type, turn_id: id, modality, payload } = event;
      if (type === "message" && payload.role && typeof payload.content === "string") {
        const message = { role: payload.role, content: payload.content, citations: payload.citations };
        setHistory((current) => [...current, message].slice(-60));
      } else if (type === "started") {
        setActive({ id, modality, draft: "" });
        setTurnStatus(modality === "chat" ? "Preparing a reply" : "");
      } else if (type === "delta") {
        setActive((current) => current?.id === id
          ? { ...current, draft: current.draft + (payload.text ?? "") }
          : current);
        setTurnStatus("Receiving reply");
      } else if (type === "retrieval_started" || type === "evidence_checked") {
        if (modality === "chat") setTurnStatus(type === "retrieval_started" ? "Finding applicable policy" : "Checking policy evidence");
      } else if (type === "completed" || type === "failed" || type === "cancelled") {
        setActive((current) => current?.id === id ? null : current);
        if (modality === "chat") setTurnStatus(payload.message ?? "");
      }
    }
    function connect() {
      if (disposed) return;
      const source = new EventSource(`/api/events?after=${cursor.current}`);
      stream = source;
      const current = () => !disposed && stream === source && source.readyState !== EventSource.CLOSED;
      source.onopen = () => { if (current()) setConnection("Connected"); };
      source.onerror = () => {
        if (!disposed && stream === source) {
          setConnection(source.readyState === EventSource.CLOSED ? "Reply stream disconnected" : "Reconnecting to the reply stream");
        }
      };
      source.onmessage = (message) => { if (current()) receive(message); };
      function reconnect(message: string) {
        if (!current()) return;
        source.close();
        cursor.current = 0;
        setConnection(message);
        void refresh().then((snapshot) => { if (snapshot) connect(); });
      }
      source.addEventListener("reset", () => reconnect("Restoring conversation"));
      source.addEventListener("session-ended", () => reconnect("Session expired. Reconnecting"));
    }
    void refresh().then((snapshot) => { if (snapshot) connect(); });
    return () => { disposed = true; stream?.close(); };
  }, [connectionEpoch, refresh]);

  useEffect(() => {
    if (messages.current) messages.current.scrollTop = messages.current.scrollHeight;
  }, [history, active?.draft]);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = text.trim();
    if (!message || sending) return;
    const request = pending.current?.text === message ? pending.current : { id: crypto.randomUUID(), text: message };
    pending.current = request;
    setSending(true);
    setTurnStatus("Sending message");
    try {
      const response = await fetch("/api/turns", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
        signal: AbortSignal.timeout(6000),
      });
      if (!response.ok) {
        const error = await response.json();
        if (response.status === 401) {
          cursor.current = 0;
          setConnectionEpoch((current) => current + 1);
        }
        setTurnStatus(typeof error.detail === "string" ? error.detail : "Message could not be sent.");
        return;
      }
      pending.current = null;
      voice.current?.stop();
      setText("");
    } catch {
      setTurnStatus("The connection dropped while sending. Send again to recover the same turn.");
    } finally {
      setSending(false);
    }
  }

  async function cancel() {
    if (!active) return;
    try {
      const response = await fetch(`/api/turns/${active.id}/cancel`, { method: "POST" });
      if (!response.ok) setTurnStatus("Unable to cancel. Reconnect and try again.");
    } catch {
      setTurnStatus("Unable to cancel. Reconnect and try again.");
    }
  }

  return (
    <main className="support">
      <header>
        <h1>SupportPilot</h1>
        <p>Customer support</p>
      </header>
      <section className="chat" aria-label="Support chat">
        <ol ref={messages} className="messages" aria-label="Conversation" aria-live="polite">
          {history.map(({ role, content, citations }, index) => (
            <li key={index} data-role={role}>
              <strong>{role === "user" ? "You" : "SupportPilot"}</strong>
              <div>{content}</div>
              {citations && citations.length > 0 && (
                <ul className="citations" aria-label="Sources">
                  {citations.map((citation) => (
                    <li key={citation.id}>{citation.title} · {citation.revision} · {citation.section}</li>
                  ))}
                </ul>
              )}
            </li>
          ))}
          {active?.modality === "chat" && active.draft && (
            <li data-role="assistant" aria-label="Streaming reply"><strong>SupportPilot</strong><div>{active.draft}</div></li>
          )}
        </ol>
        <div className="chat-status" aria-live="polite">
          <span>{connection}</span>
          {turnStatus && <span>{turnStatus}</span>}
          {connection !== "Connected" && (
            <button type="button" onClick={() => setConnectionEpoch((current) => current + 1)}>Reconnect</button>
          )}
        </div>
        <form onSubmit={send}>
          <label htmlFor="message">Message</label>
          <textarea id="message" rows={2} maxLength={800} value={text}
            onChange={(event) => setText(event.target.value)} placeholder="Ask a support question" />
          <div className="chat-actions">
            <button type="submit" disabled={!available || !text.trim() || sending}>
              {sending ? "Sending…" : "Send"}
            </button>
            {active?.modality === "chat" && <button type="button" onClick={() => void cancel()}>Stop reply</button>}
            {!available && connection === "Connected" && <span>Live chat is disabled.</span>}
          </div>
        </form>
      </section>
      <Voice ref={voice} refresh={refresh} />
    </main>
  );
}
