import type { Citation } from "./evidence";

export type PublicTraceEvent = {
  sequence: number;
  turn_id: string;
  timestamp?: string;
  type: string;
  payload: {
    role?: string; citations?: Citation[]; route?: string; reason?: string;
    tool?: string; call_id?: string; attempt?: number; status?: string;
    error?: { code?: string; retryable?: boolean };
    snapshot?: { citations: Citation[] }; receipt?: { receipt_id: string }; confirmation_id?: string;
  };
};

export type TraceContext = {
  startedAt?: number;
  firstFrameMs?: number;
  citations?: Citation[];
  outcome?: string;
  outcomeMs?: number;
  receiptId?: string;
  confirmationId?: string;
  reason?: string;
  confirmation?: "Waiting for confirmation" | "Confirmed" | "Cancelled";
  tools?: { id: string; name: string; attempt: number; status: string }[];
};

export const traceSignals = new Set([
  "started", "delta", "message", "policy_result", "tool_started", "tool_retrying",
  "tool_result", "tool_failed", "confirmation_required", "confirmation_cancelled", "action_recorded",
]);

const tools = new Set(["verify_identity", "get_subscription", "get_contract", "retrieve_policy", "prepare_upgrade"]);
const outcomes: Record<string, string> = { answer: "Policy answer", handoff: "Escalation recommended", clarify: "Clarification requested" };
const isId = (value: string) => /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(value);
const safeCode = (value: unknown): value is string => typeof value === "string" && /^[a-z_]{1,44}$/.test(value);

export function traceEvent(current: TraceContext, { type, timestamp, payload }: PublicTraceEvent): TraceContext {
  const time = Date.parse(timestamp ?? "");
  if (type === "started" && Number.isFinite(time)) return { ...current, startedAt: time };
  if (type === "delta" && current.startedAt !== undefined && time >= current.startedAt && current.firstFrameMs === undefined) {
    return { ...current, firstFrameMs: time - current.startedAt };
  }
  if (type === "message" && payload.role === "assistant" && payload.citations?.length) {
    return { ...current, citations: payload.citations };
  }
  if (type === "policy_result" && payload.route && Object.hasOwn(outcomes, payload.route)) {
    return { ...current, outcome: outcomes[payload.route],
      outcomeMs: current.startedAt !== undefined && time >= current.startedAt ? time - current.startedAt : undefined,
      reason: safeCode(payload.reason) ? payload.reason : undefined };
  }
  if (type === "confirmation_required") return { ...current, confirmation: "Waiting for confirmation",
    citations: payload.snapshot?.citations ?? current.citations, confirmationId: payload.confirmation_id };
  if (type === "action_recorded") return { ...current, confirmation: "Confirmed",
    receiptId: payload.receipt && isId(payload.receipt.receipt_id) ? payload.receipt.receipt_id : undefined };
  if (type === "confirmation_cancelled") return { ...current, confirmation: "Cancelled" };

  const { tool, call_id, attempt } = payload;
  if (type.startsWith("tool_") && tool && tools.has(tool) && call_id && isId(call_id) && (attempt === 1 || attempt === 2)) {
    const prior = current.tools ?? [];
    const status = type === "tool_result" && payload.status === "ok" ? "Completed"
      : type === "tool_failed" ? (safeCode(payload.error?.code) ? payload.error.code : "Failed")
        : type === "tool_retrying" ? "Retrying" : "Running";
    return { ...current, tools: [...prior.filter((item) => item.id !== call_id || item.attempt !== attempt), { id: call_id, name: tool, attempt, status }].slice(-16) };
  }
  return current;
}
