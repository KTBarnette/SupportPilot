"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Voice, { type VoiceHandle } from "./voice";
import Observability from "./observability";
import { Icon } from "./icons";
import { Sources, type Citation } from "./evidence";
import { traceEvent, traceSignals, type PublicTraceEvent, type TraceContext } from "./trace";

type Message = { role: "user" | "assistant"; content: string; citations?: Citation[] };
type Active = { id: string; modality: "chat" | "voice"; draft: string };
type Quote = { target_tier: "Enterprise"; fee_usd_cents: number; currency: "USD"; citations: Citation[] };
type Confirmation = { confirmation_id: string; expires_at: string; snapshot: Quote };
type Receipt = Quote & { receipt_id: string; recorded_at: string };
type Retry = { turn_id: string; available_at: string };
type Snapshot = { history: Message[]; active: Active | null; cursor: number; chat_enabled: boolean; voice_enabled?: boolean; tools_enabled?: boolean; confirmation?: Confirmation | null; receipts?: Receipt[]; voice_metrics?: Record<string, number>; activity?: { type: string; tool: string | null } | null; retry?: Retry | null };
type TurnEvent = PublicTraceEvent & {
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
const conversationUnavailable = "Conversation unavailable. If your sign-in expired, reload the page.";
const accessUnavailable = "Access is temporarily unavailable. Reload the page to refresh your sign-in.";
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const suggestions = [
  { icon: "file", label: "Invoice corrections", prompt: "How many days do I have to request an invoice correction?" },
  { icon: "layers", label: "Enterprise upgrade", prompt: "Can I move to Enterprise, and what fee applies?" },
  { icon: "shield", label: "Suspicious access", prompt: "What should I do if I notice suspicious access?" },
];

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
  const [traceContext, setTraceContext] = useState<Record<string, TraceContext>>({});
  const [traceRevision, setTraceRevision] = useState(0);
  const [voiceEvents, setVoiceEvents] = useState<string[]>([]);
  const [policyOutcome, setPolicyOutcome] = useState("");
  const [budgetBlocked, setBudgetBlocked] = useState(false);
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
  const messageInput = useRef<HTMLTextAreaElement>(null);
  const diagnosticsPanel = useRef<HTMLDetailsElement>(null);
  const voice = useRef<VoiceHandle>(null);
  const bootstrap = useRef<Promise<Snapshot | null> | null>(null);
  const pending = useRef<{ id: string; text: string } | null>(null);

  const resetDiagnostics = useCallback(() => {
    setDiagnosticScope((scope) => scope + 1);
    setTraceContext({});
    setVoiceEvents([]);
    setPolicyOutcome("");
    setBudgetBlocked(false);
  }, []);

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
        resetDiagnostics();
        setConnection("Reviewer access required");
        voice.current?.stop();
        return null;
      }
      if (!response.ok) throw new Error(conversationUnavailable);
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
      setConnection(conversationUnavailable);
      return null;
    }).finally(() => {
      bootstrap.current = null;
    });
    bootstrap.current = task;
    return task;
  }, [resetDiagnostics]);

  useEffect(() => {
    let stream: EventSource | undefined;
    let disposed = false;
    function receive({ data }: MessageEvent<string>) {
      const event: TurnEvent = JSON.parse(data);
      if (event.sequence <= cursor.current) return;
      cursor.current = event.sequence;
      const { type, turn_id: id, modality, payload } = event;
      if (traceSignals.has(type)) {
        setTraceContext((previous) => {
          const existing = previous[id] ?? {};
          const next = traceEvent(existing, event);
          if (next === existing) return previous;
          return Object.fromEntries([...Object.entries(previous).filter(([key]) => key !== id), [id, next]].slice(-8));
        });
      }
      if (["completed", "failed", "cancelled", "action_recorded", "confirmation_cancelled"].includes(type)) {
        setTraceRevision((revision) => revision + 1);
      }
      if (type === "workspace_changed") {
        setHistory([]);
        setActive(null);
        setConfirmation(null);
        setReceipts([]);
        resetDiagnostics();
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
        setPolicyOutcome("");
      } else if (type === "delta") {
        setActive((current) => current?.id === id
          ? { ...current, draft: current.draft + (payload.text ?? "") }
          : current);
        setTurnStatus("Receiving reply");
      } else if (type === "retrieval_started" || type === "evidence_checked") {
        const status = activityLabel(type);
        if (modality === "chat") setTurnStatus(status);
        else setVoiceActivity(status);
      } else if (type === "policy_result") {
        setPolicyOutcome(payload.route === "handoff" ? "Escalation recommended" : "");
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
        resetDiagnostics();
        reconnect("Restoring conversation");
      });
      source.addEventListener("session-ended", () => {
        if (!current()) return;
        resetDiagnostics();
        reconnect("Session expired. Reconnecting");
      });
    }
    void refresh().then((snapshot) => { if (snapshot) connect(); });
    return () => { disposed = true; stream?.close(); };
  }, [connectionEpoch, refresh, resetDiagnostics]);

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
        setAccessError(response.status === 401 ? "The reviewer code was not accepted." : accessUnavailable);
        return;
      }
      cursor.current = 0;
      setConnectionEpoch((value) => value + 1);
    } catch {
      setAccessError(accessUnavailable);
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
    setBudgetBlocked(false);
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
        setBudgetBlocked(response.status === 429 && error.detail === "Experiment budget exhausted.");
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
      // Admission refresh can advance the SSE cursor past a workspace change.
      if (response.ok || response.status === 403) resetDiagnostics();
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
        const result: { receipt?: Receipt } = await response.json();
        const receipt = result.receipt;
        setTraceContext((current) => Object.fromEntries(Object.entries(current).map(([key, context]) => [
          key, context.confirmationId === id
            ? { ...context, confirmation: receipt ? "Confirmed" : "Cancelled", receiptId: receipt?.receipt_id }
            : context,
        ])));
        setTraceRevision((revision) => revision + 1);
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

  const connected = connection === "Connected";
  return (
    <div className="app-shell">
      <aside className="navigation" aria-label="SupportPilot workspace">
        <a className="brand" href="#conversation">
          <span className="brand-mark"><Icon name="pilot" size={23} /></span>
          <span>SupportPilot<small>Support workspace</small></span>
        </a>
        <nav aria-label="Workspace sections">
          <a className="nav-current" href="#conversation"><Icon name="chat" /> Conversation</a>
          <a href="#voice"><Icon name="mic" /> Voice support</a>
          {toolsEnabled && <a href="#workspace"><Icon name="layers" /> Upgrade requests</a>}
          {!accessRequired && <a href="#engineering" onClick={() => { if (diagnosticsPanel.current) diagnosticsPanel.current.open = true; }}><Icon name="activity" /> Engineering</a>}
        </nav>
        <div className="nav-foot"><Icon name="shield" size={19} /><span>Assessment workspace<small>Synthetic data only</small></span></div>
      </aside>
      <div className="app-body">
        <header className="topbar">
          <div className="topbar-title"><span className="utility-icon"><Icon name="chat" /></span><div><h1>Conversation</h1><p>SupportPilot assistant</p></div></div>
          <span className="connection-pill"><span className="status-dot" data-active={connected} />{connection}</span>
        </header>
        <div className="app-content" data-locked={accessRequired}>
          <main className="work-column" id="conversation">
            {accessRequired && (
              <section className="surface access-card" aria-label="Reviewer access">
                <span className="utility-icon"><Icon name="shield" /></span>
                <h2>Reviewer access</h2>
                <p>Enter the access code provided for this assessment.</p>
                <form onSubmit={unlock}>
                  <label htmlFor="reviewer-code">Reviewer access code</label>
                  <input id="reviewer-code" name="reviewer_code" type="password" autoComplete="off" required maxLength={128} />
                  <button className="primary" type="submit" disabled={sending}>Unlock demo</button>
                </form>
                {accessError && <p role="alert" className="notice" data-tone="amber">{accessError}</p>}
                {accessError === accessUnavailable && <button type="button" onClick={() => window.location.reload()}>Reload page</button>}
              </section>
            )}
            <section className="surface chat" aria-label="Support chat">
              <header className="section-head">
                <span className="agent-mark"><Icon name="pilot" /></span>
                <div><h2>SupportPilot</h2><p>Policy answers and account support</p></div>
                {active?.modality === "chat" && <span className="pill" data-tone="violet">Reply in progress</span>}
              </header>
              {!history.length && !active && !accessRequired && (
                <div className="welcome">
                  <div className="welcome-inner">
                    <span className="welcome-mark"><Icon name="pilot" size={25} /></span>
                    <h2>How can I help?</h2>
                    <p>Get an answer grounded in policy, review your options, or ask about an Enterprise upgrade.</p>
                  </div>
                  <div className="suggestions" aria-label="Suggested prompts">
                    {suggestions.map(({ icon, label, prompt }) => (
                      <button key={label} type="button" disabled={!available} onClick={() => { setText(prompt); messageInput.current?.focus(); }}>
                        <Icon name={icon} size={17} /><span>{label}</span><Icon name="arrow" size={14} />
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <ol ref={messages} className="messages" data-empty={!history.length && !active?.draft} aria-label="Conversation" aria-live="polite">
                {history.map(({ role, content, citations }, index) => (
                  <li key={index} className="message" data-role={role}>
                    <span className="message-avatar">{role === "user" ? "Y" : <Icon name="pilot" size={16} />}</span>
                    <div className="message-body">
                      <strong>{role === "user" ? "You" : "SupportPilot"}</strong>
                      <div className="message-text">{content}</div>
                      {citations && citations.length > 0 && <div className="message-sources"><span className="source-label"><Icon name="book" size={14} /> Sources</span><Sources citations={citations} /></div>}
                    </div>
                  </li>
                ))}
                {active?.modality === "chat" && active.draft && (
                  <li className="message streaming" data-role="assistant" aria-label="Streaming reply">
                    <span className="message-avatar"><Icon name="pilot" size={16} /></span>
                    <div className="message-body"><strong>SupportPilot</strong><div className="message-text">{active.draft}<span className="stream-caret" aria-hidden="true" /></div></div>
                  </li>
                )}
              </ol>
              {(!connected || turnStatus || policyOutcome || confirmation) && (
                <div className="chat-status" aria-live="polite">
                  {policyOutcome && <span className="pill" data-tone="amber"><Icon name="alert" size={14} />{policyOutcome}</span>}
                  {turnStatus && <span>{turnStatus}</span>}
                  {confirmation && <a className="quote-link" href="#pending-quote">Review pending quote <Icon name="arrow" size={14} /></a>}
                  {!connected && <><span>{connection}</span><button type="button" onClick={() => setConnectionEpoch((current) => current + 1)}>Reconnect</button></>}
                  {!connected && !accessRequired && connection === conversationUnavailable && (
                    <button type="button" onClick={() => window.location.reload()}>Reload page</button>
                  )}
                </div>
              )}
              <form className="composer" onSubmit={send}>
                <label htmlFor="message" className="sr-only">Message</label>
                <div className="composer-input">
                  <textarea ref={messageInput} id="message" rows={2} maxLength={800} value={text}
                    onChange={(event) => setText(event.target.value)} placeholder="Ask a support question" />
                  <div className="chat-actions">
                    {retry && <button type="button" disabled={!retryReady || sending} onClick={() => void retryReply()}>Retry reply</button>}
                    {active?.modality === "chat" && <button type="button" onClick={() => void cancel()}><Icon name="stop" size={15} /> Stop reply</button>}
                    <button className="primary" type="submit" disabled={!available || !text.trim() || sending}>
                      {sending ? "Sending…" : "Send"} <Icon name="send" size={16} />
                    </button>
                  </div>
                </div>
                {!available && connected && <p className="helper">Live chat is disabled.</p>}
              </form>
            </section>
            <Voice key={diagnosticScope} ref={voice} refresh={refresh} activity={voiceActivity} onDiagnostics={setVoiceEvents}>
              <details className="inspect-block">
                <summary>Latest voice timing <Icon name="chevron" size={14} /></summary>
                <dl className="key-values">{Object.entries(voiceMetricLabels).map(([name, label]) => (
                  <div key={name}><dt>{label}</dt><dd>{name in voiceMetrics ? `${voiceMetrics[name]} ms measured` : "Unavailable"}</dd></div>
                ))}</dl>
              </details>
            </Voice>
            {toolsEnabled && (
              <section id="workspace" className="surface workspace" aria-label="Synthetic upgrade requests">
                <header className="section-head"><span className="utility-icon"><Icon name="layers" /></span><div><h2>Upgrade requests</h2><p>Verify a synthetic workspace to review a quote.</p></div></header>
                <form className="workspace-form" onSubmit={verifyWorkspace}>
                  <div><label htmlFor="account-alias">Synthetic workspace alias</label>
                    <input id="account-alias" name="account_alias" autoComplete="off" required maxLength={40} /></div>
                  <div><label htmlFor="demo-code">Demo verification code</label>
                    <input id="demo-code" name="demo_code" type="password" autoComplete="off" required maxLength={24} /></div>
                  <button type="submit" disabled={actionBusy}>Verify workspace</button>
                </form>
                {toolStatus && <p className="notice" data-tone="violet" role="status"><Icon name="activity" size={16} />{toolStatus}</p>}
                {confirmation && (
                  <section id="pending-quote" className="quote-card" aria-label="Pending upgrade quote">
                    <div className="quote-head">
                      <span className="utility-icon"><Icon name="shield" /></span>
                      <div><span className="pill" data-tone="amber">Confirmation required</span>
                        <p>Enterprise upgrade estimate <strong>{usd.format(confirmation.snapshot.fee_usd_cents / 100)}</strong></p></div>
                    </div>
                    <p className="quote-detail"><Icon name="clock" size={15} />Expires at {new Date(confirmation.expires_at).toLocaleTimeString()}. This records a simulated request.</p>
                    <Sources citations={confirmation.snapshot.citations} label="Quote sources" />
                    <div className="quote-actions">
                      <button className="primary" type="button" disabled={actionBusy} onClick={() => void decide("accept")}>Confirm simulated request</button>
                      <button type="button" disabled={actionBusy} onClick={() => void decide("cancel")}>Cancel quote</button>
                    </div>
                  </section>
                )}
                {receipts.length > 0 && <ul className="receipts" aria-label="Upgrade receipts">{receipts.map((receipt) => (
                  <li key={receipt.receipt_id} className="receipt">
                    <span className="receipt-icon"><Icon name="check" /></span>
                    <div><strong>Simulated request recorded</strong><small>Enterprise · {new Date(receipt.recorded_at).toLocaleString()}</small><code>{receipt.receipt_id}</code></div>
                    <strong>{usd.format(receipt.fee_usd_cents / 100)}</strong>
                  </li>
                ))}</ul>}
                {actionStatus && <p className="notice" data-tone="violet" role="status">{actionStatus}</p>}
              </section>
            )}
          </main>
          {!accessRequired && <Observability key={diagnosticScope} context={traceContext} active={active !== null}
            revision={traceRevision} connected={connected} voiceEvents={voiceEvents} panelRef={diagnosticsPanel} budgetBlocked={budgetBlocked} />}
        </div>
      </div>
    </div>
  );
}
