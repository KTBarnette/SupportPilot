"use client";

import { useState } from "react";

type Step = {
  type: string; elapsed_ms: number; duration_ms?: number; stage?: string; source?: string;
  profile?: string; context_messages?: number; tool?: string; attempt?: number; reason?: string;
  input_tokens?: number; output_tokens?: number; audio_seconds?: number;
  estimated_usd?: string; model?: string; usage_source?: string;
};
type Turn = { turn_id: string; modality: "chat" | "voice"; steps: Step[] };

function label(value: string) {
  return value.replaceAll("_", " ");
}

export default function Observability() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    if (busy) return;
    setBusy(true);
    setStatus("Loading diagnostics");
    try {
      const response = await fetch("/api/observability", { signal: AbortSignal.timeout(5000), cache: "no-store" });
      if (!response.ok) throw new Error("Diagnostics unavailable");
      const value: { turns: Turn[] } = await response.json();
      setTurns(value.turns);
      setStatus(value.turns.length ? "" : "No recent turns");
    } catch {
      setTurns([]);
      setStatus("Diagnostics unavailable. Refresh to try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details onToggle={(event) => { if (event.currentTarget.open) void load(); }}>
      <summary>Turn diagnostics</summary>
      <button type="button" onClick={() => void load()} disabled={busy}>Refresh diagnostics</button>
      {status && <p aria-live="polite">{status}</p>}
      {turns.map(({ turn_id, modality, steps }) => {
        const usage = steps.filter((step) => step.type === "provider_usage" && step.model !== undefined);
        return (
          <section key={turn_id} aria-label={`Trace for ${modality} turn ${turn_id.slice(0, 8)}`}>
            <p>{modality === "voice" ? "Voice" : "Chat"} turn · {turn_id.slice(0, 8)}</p>
            {usage.length ? usage.map((call, index) => {
              const counts = [
                call.input_tokens === undefined ? null : `${call.input_tokens} input`,
                call.output_tokens === undefined ? null : `${call.output_tokens} output`,
              ].filter(Boolean).join(" and ");
              const reported = [
                counts && `${counts} tokens (provider reported)`,
                call.audio_seconds === undefined ? null : `${call.audio_seconds} seconds of audio (provider reported)`,
              ].filter(Boolean).join(". ") || "Provider usage unavailable";
              const cost = call.estimated_usd === undefined
                ? "Estimated cost unavailable."
                : `Estimated ${call.usage_source ?? "text generation"} cost $${call.estimated_usd}.`;
              return <p key={index}>{`Call ${index + 1} · ${call.model}: ${reported}. ${cost}`}</p>;
            }) : <p>Provider token counts and generation cost unavailable.</p>}
            <ol>
              {steps.map((step, index) => (
                <li key={index}>
                  {step.elapsed_ms} ms · {label(step.type)}
                  {step.profile && ` · ${label(step.profile)} · ${step.context_messages} context messages`}
                  {step.tool && ` · ${label(step.tool)}${step.attempt ? ` · attempt ${step.attempt}` : ""}`}
                  {step.reason && ` · ${label(step.reason)}`}
                  {step.duration_ms !== undefined && ` · ${label(step.stage ?? "agent")} ${step.duration_ms} ms measured (${label(step.source ?? "unavailable")})`}
                </li>
              ))}
            </ol>
          </section>
        );
      })}
    </details>
  );
}
