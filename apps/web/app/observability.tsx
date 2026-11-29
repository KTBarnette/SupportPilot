"use client";

import { useCallback, useEffect, useRef, useState, type Ref } from "react";
import { Icon } from "./icons";
import { Sources } from "./evidence";
import type { TraceContext } from "./trace";

type Step = {
  type: string; elapsed_ms: number; duration_ms?: number; stage?: string; source?: string;
  profile?: string; context_messages?: number; tool?: string; attempt?: number; reason?: string;
  input_tokens?: number; output_tokens?: number; audio_seconds?: number;
  estimated_usd?: string; model?: string; usage_source?: string;
};
type Turn = { turn_id: string; modality: "chat" | "voice"; steps: Step[] };
type Props = {
  context: Record<string, TraceContext>; active: boolean; revision: number;
  voiceEvents: string[]; connected: boolean;
  panelRef: Ref<HTMLDetailsElement>; budgetBlocked: boolean;
};

const labels: Record<string, string> = {
  started: "Turn started", prompt_profile: "Context assembled", planner_started: "Planner started",
  planner_choice: "Tool selected", planner_failed: "Planner stopped", agent_duration: "Agent timing",
  provider_usage: "Provider usage", voice_metric: "Voice timing", retrieval_started: "Retrieval started",
  evidence_checked: "Policy evidence checked", tool_started: "Tool started", tool_retrying: "Tool retry",
  tool_result: "Tool completed", tool_failed: "Tool failed", confirmation_required: "Human confirmation required",
  action_recorded: "Simulated request recorded", completed: "Turn completed", failed: "Turn failed", cancelled: "Turn cancelled",
};
const terminal = new Set(["completed", "failed", "cancelled"]);
const label = (value: string) => value.replaceAll("_", " ");
const formatMs = (value: number) => value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value} ms`;

function Trace({ turn, context }: { turn: Turn; context?: TraceContext }) {
  const { modality, steps, turn_id } = turn;
  const end = steps.find((step) => terminal.has(step.type));
  const usage = steps.filter((step) => step.type === "provider_usage" && step.model);
  const action = steps.some((step) => step.type === "action_recorded") ? "Confirmed"
    : context?.confirmation ?? (steps.some((step) => step.type === "confirmation_required") ? "Confirmation requested" : undefined);
  const models = [...new Set(usage.map((step) => step.model))];
  const first = context?.firstFrameMs;
  const timeline = context?.outcome && context.outcomeMs !== undefined
    ? [...steps, { type: "policy_result", elapsed_ms: context.outcomeMs, reason: context.reason }]
        .sort((a, b) => a.elapsed_ms - b.elapsed_ms || Number(terminal.has(a.type)) - Number(terminal.has(b.type)))
    : steps;
  const report = (key: "input_tokens" | "output_tokens") => {
    const values = usage.flatMap((step) => step[key] === undefined ? [] : [step[key]]);
    return values.length ? values.reduce((sum, value) => sum + value, 0).toLocaleString() : "—";
  };
  const estimates = usage.flatMap((step) => step.estimated_usd === undefined ? [] : [Number(step.estimated_usd)]);
  return (
    <section className="trace" aria-label={`Trace for ${modality} turn ${turn_id.slice(0, 8)}`}>
      <div className="trace-title">
        <span><Icon name={modality === "voice" ? "mic" : "chat"} size={15} /> {modality === "voice" ? "Voice turn" : "Chat turn"}</span>
        <span className="pill" data-tone={end?.type === "completed" ? "green" : end ? "amber" : "violet"}>{end ? label(end.type) : "In progress"}</span>
      </div>
      <dl className="trace-metrics">
        <div><dt>Turn latency</dt><dd>{end ? formatMs(end.elapsed_ms) : "—"}</dd></div>
        <div><dt>First text frame</dt><dd>{first === undefined ? "—" : formatMs(first)}</dd></div>
        <div><dt>Input tokens</dt><dd>{report("input_tokens")}</dd></div>
        <div><dt>Output tokens</dt><dd>{report("output_tokens")}</dd></div>
        <div className="metric-wide"><dt>Estimated cost · reported calls</dt><dd>{estimates.length ? `$${estimates.reduce((sum, value) => sum + value, 0).toFixed(9)}` : "Unavailable"}</dd></div>
      </dl>
      <details className="inspect-block">
        <summary>Identifiers &amp; usage <Icon name="chevron" size={14} /></summary>
        <dl className="key-values">
          <div><dt>Turn / SSE correlation ID</dt><dd><code>{turn_id}</code></dd></div>
          <div><dt>Reported models</dt><dd>{models.length ? models.join(", ") : "Unavailable"}</dd></div>
        </dl>
        {usage.length ? usage.map((call, index) => {
          const counts = [call.input_tokens === undefined ? null : `${call.input_tokens} input`,
            call.output_tokens === undefined ? null : `${call.output_tokens} output`].filter(Boolean).join(" and ");
          const reported = [counts && `${counts} tokens (provider reported)`,
            call.audio_seconds === undefined ? null : `${call.audio_seconds} seconds of audio (provider reported)`].filter(Boolean).join(". ");
          return <p className="usage-call" key={index}>
            <strong>Call {index + 1} · {call.model}</strong>
            <span>{reported || "Provider usage unavailable"}</span>
            <span>{call.estimated_usd === undefined ? "Estimated cost unavailable." : `Estimated ${call.usage_source ?? "text generation"} cost $${call.estimated_usd}.`}</span>
          </p>;
        }) : <p className="inspect-note">Provider token counts and generation cost unavailable.</p>}
        <p className="inspect-note">First text frame uses the server journal timestamp. Provider first-token timing and separate request IDs are unavailable.</p>
      </details>
      {(context?.outcome || context?.citations?.length || steps.some((step) => ["retrieval_started", "evidence_checked"].includes(step.type))) && (
        <details className="inspect-block">
          <summary>Grounding evidence <Icon name="chevron" size={14} /></summary>
          {context?.outcome && <p className="inspect-note">{context.outcome}{context.reason ? ` · ${label(context.reason)}` : ""}</p>}
          {context?.citations && <Sources citations={context.citations} label="Trace sources" />}
          <p className="inspect-note">{context?.citations?.length ? "Sources authorized for this turn." : "Published sources appear here when observed on the current stream."} Retrieval scores are unavailable in this trace.</p>
        </details>
      )}
      {(action || Boolean(context?.tools?.length) || end?.reason === "quota") && (
        <details className="inspect-block">
          <summary>Tools &amp; safeguards <Icon name="chevron" size={14} /></summary>
          {action && <p className="inspect-note"><strong>Confirmation gate</strong> · {action}</p>}
          {context?.receiptId && <p className="inspect-note">Receipt <code>{context.receiptId}</code></p>}
          {end?.reason === "quota" && <p className="inspect-note">Turn stopped by a quota or budget control.</p>}
          {context?.tools?.map((tool) => (
            <div className="usage-call" key={`${tool.id}-${tool.attempt}`}>
              <strong>{label(tool.name)} · {label(tool.status)}</strong>
              <span>Attempt {tool.attempt} · Call ID <code>{tool.id}</code></span>
            </div>
          ))}
          <p className="inspect-note">Only public call metadata is available. Tool arguments and result contents are withheld.</p>
        </details>
      )}
      <h3 className="timeline-heading">Execution timeline</h3>
      <ol className="timeline">
        {timeline.map((step, index) => (
          <li key={index} data-kind={step.type}>
            <span className="timeline-dot" />
            <div><strong>{step.type === "policy_result" ? context?.outcome : labels[step.type] ?? label(step.type)}</strong>
              {step.profile && <small>{label(step.profile)} · {step.context_messages} context messages</small>}
              {step.tool && <small>{label(step.tool)}{step.attempt ? ` · attempt ${step.attempt}` : ""}</small>}
              {step.reason && <small>{label(step.reason)}</small>}
              {step.duration_ms !== undefined && <small>{label(step.stage ?? "agent")} · {step.duration_ms} ms measured ({label(step.source ?? "unavailable")})</small>}
            </div>
            <time>{formatMs(step.elapsed_ms)}</time>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function Observability({ context, active, revision, voiceEvents, connected, panelRef, budgetBlocked }: Props) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState("");
  const request = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    try {
      const response = await fetch("/api/observability", {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]), cache: "no-store",
      });
      if (!response.ok) throw new Error("Diagnostics unavailable");
      const value: { turns: Turn[] } = await response.json();
      if (controller.signal.aborted) return;
      setTurns(value.turns);
      setStatus(value.turns.length ? "" : "No recent turns");
    } catch {
      if (!controller.signal.aborted) {
        setTurns([]);
        setStatus("Diagnostics unavailable. Refresh to try again.");
      }
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    const start = window.setTimeout(() => void load(), 80);
    const interval = active ? window.setInterval(() => void load(), 1000) : undefined;
    return () => {
      window.clearTimeout(start);
      window.clearInterval(interval);
      request.current?.abort();
      request.current = null;
    };
  }, [active, load, open, revision]);

  const turn = turns.find((item) => item.turn_id === selected) ?? turns[0];
  return (
    <aside id="engineering" className="engineering" aria-label="Engineering observability">
      <header className="engineering-header">
        <span className="utility-icon"><Icon name="activity" /></span>
        <div><h2>Engineering</h2><p>Session-scoped execution traces</p></div>
      </header>
      <div className="engineering-scroll">
        <details ref={panelRef} className="engineering-toggle" onToggle={(event) => setOpen(event.currentTarget.open)}>
          <summary><span>Turn diagnostics</span><Icon name="chevron" size={16} /></summary>
          <div className="trace-toolbar">
            {turns.length > 0 && <select aria-label="Select traced turn" value={turn?.turn_id ?? ""} onChange={(event) => setSelected(event.target.value)}>
              {turns.map((item, index) => <option key={item.turn_id} value={item.turn_id}>{index === 0 ? "Latest" : item.modality === "chat" ? "Chat" : "Voice"} · {item.turn_id.slice(0, 8)}</option>)}
            </select>}
            <button type="button" className="icon-button" title="Refresh diagnostics" aria-label="Refresh diagnostics" onClick={() => void load()}><Icon name="refresh" size={16} /></button>
          </div>
          {status && <p className="inspect-note" aria-live="polite">{status}</p>}
          {budgetBlocked && <p className="inspect-note" role="status">Budget enforcement rejected the latest request.</p>}
          {!turn && <div className="trace-empty"><Icon name="activity" size={22} /><p>{status ? "Execution steps appear after a conversation turn." : "Loading diagnostics…"}</p></div>}
          {turn && <Trace key={turn.turn_id} turn={turn} context={context[turn.turn_id]} />}
          {voiceEvents.length > 0 && <details className="inspect-block browser-events">
            <summary>Browser voice events <Icon name="chevron" size={14} /></summary>
            <ol>{voiceEvents.map((event, index) => <li key={index}>{event}</li>)}</ol>
          </details>}
        </details>
      </div>
      <footer className="engineering-footer"><span className="status-dot" data-active={connected} />{connected ? "Event stream connected" : "Waiting for the event stream"}</footer>
    </aside>
  );
}
