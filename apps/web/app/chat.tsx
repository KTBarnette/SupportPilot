"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Voice, { type VoiceHandle } from "./voice";
import Observability from "./observability";

type Citation = { kind: "policy" | "agreement"; id: string; title: string; revision: string; section: string };
type Message = { role: "user" | "assistant"; content: string; citations?: Citation[] };
type Active = { id: string; modality: "chat" | "voice"; draft: string };
type Quote = { target_tier: "Enterprise"; fee_usd_cents: number; currency: "USD"; citations: Citation[] };
type Confirmation = { confirmation_id: string; expires_at: string; snapshot: Quote };
type Receipt = Quote & { receipt_id: string; recorded_at: string };
type Retry = { turn_id: string; available_at: string };
type Snapshot = { history: Message[]; active: Active | null; cursor: number; chat_enabled: boolean; voice_enabled?: boolean; tools_enabled?: boolean; confirmation?: Confirmation | null; receipts?: Receipt[]; voice_metrics?: Record<string, number>; activity?: { type: string; tool: string | null } | null; retry?: Retry | null };
type TurnEvent = {
  sequence: number;
  turn_id: string;
  modality: Active["modality"];
  timestamp?: string;
  type: "started" | "message" | "delta" | "completed" | "failed" | "cancelled"
    | "retrieval_started" | "evidence_checked" | "policy_result" | "planner_started" | "planner_failed" | "tool_started" | "tool_retrying"
    | "tool_result" | "tool_failed" | "confirmation_required" | "confirmation_cancelled" | "action_recorded" | "voice_metric" | "workspace_changed";
  payload: { role?: Message["role"]; content?: string; citations?: Citation[]; text?: string; message?: string; tool?: string; confirmation_id?: string; expires_at?: string; snapshot?: Quote; receipt?: Receipt; stage?: string; elapsed_ms?: number; source?: string; retryable?: boolean; retry_seconds?: number };
};

const toolLabels: Record<string, string> = {
  verify_identity: "Workspace identity", get_subscription: "Subscription", get_contract: "Agreement", retrieve_policy: "Policy evidence", prepare_upgrade: "Upgrade quote",
};
const progressLabels: Record<string, string> = {
  tool_started: "running", tool_retrying: "retrying", tool_result: "complete", tool_failed: "unavailable",
};
function activityLabel(type: string, tool?: string | null) {
  if (type === "retrieval_started") return "Finding applicable policy";
  if (type === "evidence_checked") return "Checking policy evidence";
  if (type === "planner_started") return "Selecting next tool";
  if (type === "planner_failed") return "Tool planner stopped";
  return `${toolLabels[tool ?? ""] ?? "Support tool"} ${progressLabels[type] ?? ""}`.trim();
}
const voiceMetricLabels: Record<string, string> = {
  transcription: "Commit to final transcript", agent: "Agent response", synthesis: "Local synthesis", render_stop: "Speech onset to render stop",
};
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export default function Chat() {
  const [history, setHistory] = useState<Message[]>([]);
  const [active, setActive] = useState<Active | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [retry, setRetry] = useState<Retry | null>(null);
  const [retryReady, setRetryReady] = useState(false);
  const retryRequest = useRef<{ turn: string; id: string } | null>(null);
  const [available, setAvailable] = useState(false);
  const [turnStatus, setTurnStatus] = useState("");
  const [connection, setConnection] = useState("Connecting");
  const [accessRequired, setAccessRequired] = useState(false);
  const [accessError, setAccessError] = useState("");
  const [connectionEpoch, setConnectionEpoch] = useState(0);
  const [diagnosticScope, setDiagnosticScope] = useState(0);
  const [toolsEnabled, setToolsEnabled] = useState(false);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [toolStatus, setToolStatus] = useState("");
  const [voiceActivity, setVoiceActivity] = useState("");
  const [voiceMetrics, setVoiceMetrics] = useState<Record<string, number>>({});
  const [actionStatus, setActionStatus] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const cursor = useRef(0);
  const messages = useRef<HTMLOListElement>(null);
  const voice = useRef<VoiceHandle>(null);
  const bootstrap = useRef<Promise<Snapshot | null> | null>(null);
  const pending = useRef<{ id: string; text: string } | null>(null);

  const refresh = useCallback(async () => {
    if (bootstrap.current) return bootstrap.current;
    const load = async () => {
      const response = await fetch("/api/sessions", { method: "POST", signal: AbortSignal.timeout(5000) });
      if (response.status === 401) {
        setAccessRequired(true);
        setAvailable(false);
        setToolsEnabled(false);
        setHistory([]);
        setConfirmation(null);
        setReceipts([]);
        setActive(null);
        setRetry(null);
        setVoiceMetrics({});
        setConnection("Reviewer access required");
        voice.current?.stop();
        return null;
      }
      if (!response.ok) throw new Error("Conversation unavailable. Reconnect to try again.");
      setAccessRequired(false);
      const snapshot: Snapshot = await response.json();
      if ((snapshot.cursor ?? 0) < cursor.current) return snapshot;
      cursor.current = snapshot.cursor ?? 0;
      setHistory(snapshot.history);
      setActive(snapshot.active ?? null);
      setAvailable(snapshot.chat_enabled === true);
      setToolsEnabled(snapshot.tools_enabled === true);
      setConfirmation(snapshot.confirmation ?? null);
      setReceipts(snapshot.receipts ?? []);
      setVoiceMetrics(snapshot.voice_metrics ?? {});
      setRetryReady(false);
      setRetry(snapshot.retry ?? null);
      const activity = snapshot.activity ? activityLabel(snapshot.activity.type, snapshot.activity.tool) : "";
      setVoiceActivity(snapshot.active?.modality === "voice" ? activity : "");
      setToolStatus(snapshot.activity?.type.startsWith("tool_") || snapshot.activity?.type.startsWith("planner_") ? activity : "");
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
      if (type === "workspace_changed") {
        setHistory([]);
        setActive(null);
        setConfirmation(null);
        setReceipts([]);
        setDiagnosticScope((previous) => previous + 1);
        voice.current?.stop();
        void refresh();
      } else if (type === "message" && payload.role && typeof payload.content === "string") {
        const message = { role: payload.role, content: payload.content, citations: payload.citations };
        setHistory((current) => [...current, message].slice(-60));
      } else if (type === "started") {
        setActive({ id, modality, draft: "" });
        setRetry(null);
        setToolStatus("");
        setVoiceActivity("");
        setTurnStatus(modality === "chat" ? "Preparing a reply" : "");
      } else if (type === "delta") {
        setActive((current) => current?.id === id
          ? { ...current, draft: current.draft + (payload.text ?? "") }
          : current);
        setTurnStatus("Receiving reply");
      } else if (type === "retrieval_started" || type === "evidence_checked") {
        const status = activityLabel(type);
        if (modality === "chat") setTurnStatus(status);
        else setVoiceActivity(status);
      } else if (type === "planner_started" || type === "planner_failed" ||
                 type === "tool_started" || type === "tool_retrying" || type === "tool_result" || type === "tool_failed") {
        const status = activityLabel(type, payload.tool);
        setToolStatus(status);
        if (modality === "voice") setVoiceActivity(status);
      } else if (type === "confirmation_required" && payload.confirmation_id && payload.expires_at && payload.snapshot) {
        setConfirmation({ confirmation_id: payload.confirmation_id, expires_at: payload.expires_at, snapshot: payload.snapshot });
      } else if (type === "confirmation_cancelled") {
        setConfirmation((current) => current?.confirmation_id === payload.confirmation_id ? null : current);
      } else if (type === "action_recorded" && payload.receipt) {
        const receipt = payload.receipt;
        setReceipts((current) => current.some((entry) => entry.receipt_id === receipt.receipt_id) ? current : [...current, receipt]);
        void refresh();
      } else if (type === "voice_metric" && payload.stage && typeof payload.elapsed_ms === "number") {
        const { stage, elapsed_ms } = payload;
        if (stage in voiceMetricLabels) setVoiceMetrics((current) => ({ ...current, [stage]: elapsed_ms }));
      } else if (type === "completed" || type === "failed" || type === "cancelled") {
        setActive((current) => current?.id === id ? null : current);
        if (modality === "chat") {
          setTurnStatus(payload.message ?? "");
          if (type === "failed" && payload.retryable) {
            setRetryReady(false);
            // The backend independently verifies eligibility, cooldown and retry depth.
            const base = Date.parse(event.timestamp ?? "");
            setRetry({
              turn_id: id,
              available_at: new Date((Number.isFinite(base) ? base : Date.now()) + (payload.retry_seconds ?? 0) * 1000).toISOString(),
            });
          }
        } else setVoiceActivity("");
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
      source.addEventListener("reset", () => {
        setDiagnosticScope((previous) => previous + 1);
        reconnect("Restoring conversation");
      });
      source.addEventListener("session-ended", () => {
        if (!current()) return;
        setDiagnosticScope((previous) => previous + 1);
        reconnect("Session expired. Reconnecting");
      });
    }
    void refresh().then((snapshot) => { if (snapshot) connect(); });
    return () => { disposed = true; stream?.close(); };
  }, [connectionEpoch, refresh]);

  useEffect(() => {
    if (messages.current) messages.current.scrollTop = messages.current.scrollHeight;
  }, [history, active?.draft]);

  useEffect(() => {
    if (!retry) return;
    const wait = Math.max(0, Date.parse(retry.available_at) - Date.now());
    const timer = window.setTimeout(() => setRetryReady(true), wait);
    return () => window.clearTimeout(timer);
  }, [retry]);

  async function unlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    const form = event.currentTarget;
    const reviewer_code = new FormData(form).get("reviewer_code");
    form.reset();
    setAccessError("");
    setSending(true);
    try {
      const response = await fetch("/api/sessions", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reviewer_code }), signal: AbortSignal.timeout(6000),
      });
      if (!response.ok) {
        setAccessError(response.status === 401 ? "The reviewer code was not accepted." : "Access is temporarily unavailable.");
        return;
      }
      cursor.current = 0;
      setConnectionEpoch((value) => value + 1);
    } catch {
      setAccessError("Access is temporarily unavailable.");
    } finally {
      setSending(false);
    }
  }

  async function retryReply() {
    if (!retry || !retryReady || sending) return;
    const offer = retry;
    const previous = retryRequest.current;
    const id = previous?.turn === offer.turn_id ? previous.id : crypto.randomUUID();
    retryRequest.current = { turn: offer.turn_id, id };
    setSending(true);
    try {
      const response = await fetch("/api/turns", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, retry_of: offer.turn_id }), signal: AbortSignal.timeout(6000),
      });
      if (response.ok) {
        setRetry(null);
        retryRequest.current = null;
        voice.current?.stop();
      } else if (response.status === 429 && response.headers.has("Retry-After")) {
        setRetryReady(false);
        setRetry({ ...offer, available_at: new Date(Date.now() + Number(response.headers.get("Retry-After")) * 1000).toISOString() });
        setTurnStatus("The reply is cooling down. Retry when it becomes available.");
      } else {
        const error = await response.json();
        setRetry(null);
        setTurnStatus(typeof error.detail === "string" ? error.detail : "Could not retry the reply.");
      }
    } catch {
      setTurnStatus("The connection dropped. Retry again to recover the same attempt.");
    } finally {
      setSending(false);
    }
  }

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

  async function verifyWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (actionBusy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const code = data.get("demo_code");
    form.reset();
    setActionBusy(true);
    setActionStatus("Verifying workspace");
    try {
      const response = await fetch("/api/identity/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account_alias: data.get("account_alias"), demo_code: code }),
        signal: AbortSignal.timeout(5000),
      });
      setActionStatus(response.ok ? "Workspace verified. Ask for the Enterprise upgrade again."
        : response.status === 429 ? "Verification attempt limit reached. Try again later."
          : "Verification failed. Check the synthetic alias and code.");
      await refresh();
    } catch {
      setActionStatus("Verification temporarily unavailable. Try again.");
    } finally {
      setActionBusy(false);
    }
  }

  async function decide(decision: "accept" | "cancel") {
    if (!confirmation || actionBusy) return;
    const id = confirmation.confirmation_id;
    setActionBusy(true);
    try {
      const response = await fetch(`/api/confirmations/${id}/${decision}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision }), signal: AbortSignal.timeout(5000),
      });
      if (response.ok) {
        const result = await response.json();
        setActionStatus(result.receipt ? "Simulated request recorded. No charge or subscription change." : "Quote cancelled.");
        setConfirmation((current) => current?.confirmation_id === id ? null : current);
      } else if (response.status === 409 || response.status === 404) {
        const result = await response.json();
        setActionStatus(result.error === "request_already_pending" ? "A simulated request is already pending for this workspace."
          : "This quote is no longer available. Ask for a fresh quote.");
        setConfirmation((current) => current?.confirmation_id === id ? null : current);
      } else {
        setActionStatus("Confirmation temporarily unavailable. Retry this same quote.");
      }
      await refresh();
    } catch {
      setActionStatus("The connection dropped. Retry this same quote to recover the outcome.");
    } finally {
      setActionBusy(false);
    }
  }

  return (
    <main className="support">
      <header>
        <h1>SupportPilot</h1>
        <p>Customer support</p>
      </header>
      {accessRequired && (
        <section aria-label="Reviewer access">
          <form onSubmit={unlock}>
            <label htmlFor="reviewer-code">Reviewer access code</label>
            <input id="reviewer-code" name="reviewer_code" type="password" autoComplete="off"
              required maxLength={128} />
            <button type="submit" disabled={sending}>Unlock demo</button>
          </form>
          {accessError && <p role="alert">{accessError}</p>}
        </section>
      )}
      {toolsEnabled && (
        <section className="chat" aria-label="Synthetic upgrade requests">
          <form onSubmit={verifyWorkspace}>
            <label htmlFor="account-alias">Synthetic workspace alias</label>
            <input id="account-alias" name="account_alias" autoComplete="off" required maxLength={40} />
            <label htmlFor="demo-code">Demo verification code</label>
            <input id="demo-code" name="demo_code" type="password" autoComplete="off" required maxLength={24} />
            <button disabled={actionBusy}>Verify workspace</button>
          </form>
          <p role="status">{toolStatus}</p>
          {confirmation && (
            <section aria-label="Pending upgrade quote">
              <p>Enterprise upgrade estimate {usd.format(confirmation.snapshot.fee_usd_cents / 100)}</p>
              <p>Expires at {new Date(confirmation.expires_at).toLocaleTimeString()}. This records a simulated request.</p>
              <ul aria-label="Quote sources">{confirmation.snapshot.citations.map((citation) =>
                <li key={citation.id}>{citation.title} · {citation.revision}</li>)}</ul>
              <button type="button" disabled={actionBusy} onClick={() => void decide("accept")}>Confirm simulated request</button>
              <button type="button" disabled={actionBusy} onClick={() => void decide("cancel")}>Cancel quote</button>
            </section>
          )}
          {receipts.length > 0 && <ul aria-label="Upgrade receipts">{receipts.map((receipt) =>
            <li key={receipt.receipt_id}>Simulated request {receipt.receipt_id} · {usd.format(receipt.fee_usd_cents / 100)}</li>)}</ul>}
          <p role="status">{actionStatus}</p>
        </section>
      )}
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
            {retry && <button type="button" disabled={!retryReady || sending} onClick={() => void retryReply()}>Retry reply</button>}
            {active?.modality === "chat" && <button type="button" onClick={() => void cancel()}>Stop reply</button>}
            {!available && connection === "Connected" && <span>Live chat is disabled.</span>}
          </div>
        </form>
      </section>
      <Voice ref={voice} refresh={refresh} activity={voiceActivity} />
      <details>
        <summary>Latest voice timing</summary>
        <dl>{Object.entries(voiceMetricLabels).map(([name, label]) => (
          <div key={name}><dt>{label}</dt><dd>{name in voiceMetrics ? `${voiceMetrics[name]} ms measured` : "Unavailable"}</dd></div>
        ))}</dl>
      </details>
      <Observability key={diagnosticScope} />
    </main>
  );
}
