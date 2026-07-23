import { API_BASE_URL, apiFetch } from "@/lib/api-client";
import { attachAuthHeader } from "@/lib/auth-client";

export type ModelId = "qwen" | "gemini";
export type ReasoningMode = "concise" | "detailed";

export interface ChatSummary {
  id: string;
  title: string | null;
  created_at: string;
}

export function createChat(): Promise<ChatSummary> {
  return apiFetch<ChatSummary>("/chats", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export interface Source {
  chunk_id: number;
  section: string;
  page: number | null;
  block_type: string;
  snippet: string;
}

export type AnswerMode = "rag" | "fallback";

/** A superseded (replaced-by-regeneration) answer version -- a frozen snapshot, never the
 * currently-displayed content (that's always the message's own top-level content/sources). */
export interface Version {
  content: string;
  status: string;
  sources: Source[] | null;
  created_at: string;
}

export type FeedbackRating = "up" | "down";

export interface Feedback {
  rating: FeedbackRating;
  reason: string | null;
  comment: string | null;
}

/** `reason` is required by the backend for a "down" rating (422 otherwise), always optional
 * for "up" -- enforced there, not here, so there's exactly one place that decision lives. */
export function submitFeedback(
  messageId: string,
  rating: FeedbackRating,
  reason?: string,
  comment?: string,
): Promise<Feedback> {
  return apiFetch<Feedback>(`/messages/${messageId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ rating, reason, comment }),
  });
}

export type StreamEvent =
  | { type: "token"; data: string }
  | { type: "reasoning"; data: string }
  | { type: "sources"; data: Source[] }
  | { type: "mode"; data: AnswerMode }
  | { type: "done" }
  | { type: "error"; data: string };

/**
 * postMessage() only triggers generation -- it persists the user message and
 * an empty "generating" assistant placeholder, fires the backend's detached
 * generation task, and returns immediately with that placeholder's id. It
 * does not stream anything itself; streamMessage() below is the (separate,
 * resubscribable) subscriber to the actual tokens.
 */
export async function postMessage(
  chatId: string,
  message: string,
  model: ModelId = "qwen",
  reasoningMode: ReasoningMode = "concise",
  topK?: number,
): Promise<{ chat_id: string; message_id: string }> {
  return apiFetch<{ chat_id: string; message_id: string }>(`/chat`, {
    method: "POST",
    body: JSON.stringify({
      chat_id: chatId,
      message,
      model,
      reasoning_mode: reasoningMode,
      ...(topK ? { top_k: topK } : {}),
    }),
  });
}

/** Re-runs generation for an existing assistant message under the same id. */
export async function regenerateMessage(
  messageId: string,
  model: ModelId = "qwen",
  reasoningMode: ReasoningMode = "concise",
  topK?: number,
): Promise<{ message_id: string }> {
  return apiFetch<{ message_id: string }>(`/messages/${messageId}/regenerate`, {
    method: "POST",
    body: JSON.stringify({ model, reasoning_mode: reasoningMode, ...(topK ? { top_k: topK } : {}) }),
  });
}

/** Edits a user message, discards everything after it, starts a fresh answer under a new id. */
export async function editMessage(
  messageId: string,
  content: string,
  model: ModelId = "qwen",
  reasoningMode: ReasoningMode = "concise",
  topK?: number,
): Promise<{ chat_id: string; message_id: string }> {
  return apiFetch<{ chat_id: string; message_id: string }>(`/messages/${messageId}`, {
    method: "PUT",
    body: JSON.stringify({ content, model, reasoning_mode: reasoningMode, ...(topK ? { top_k: topK } : {}) }),
  });
}

export function stopGeneration(messageId: string): Promise<void> {
  return apiFetch<void>(`/messages/${messageId}/stop`, { method: "POST" });
}

/**
 * Hand-rolled SSE-over-fetch parser: EventSource doesn't support setting
 * arbitrary options here in all browsers consistently for our use, so both
 * the live stream and a later reconnect go through the same fetch-based
 * reader (sse-starlette's event framing: event:/data: lines separated by
 * blank lines, ": ping - ..." keep-alive comments ignored, CRLF line
 * endings normalized before splitting on the blank-line event boundary).
 */
async function* subscribeToStream(url: string): AsyncGenerator<StreamEvent> {
  // A plain `Authorization` header, not native EventSource -- see the module docstring above on
  // why this already uses a hand-rolled fetch reader; that choice is what makes attaching a
  // Bearer token here trivial (EventSource has no way to set custom headers at all).
  const response = await fetch(url, { headers: attachAuthHeader() });

  if (!response.ok || !response.body) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    const rawEvents = buffer.split("\n\n");
    buffer = rawEvents.pop() ?? "";

    for (const raw of rawEvents) {
      if (!raw.trim() || raw.startsWith(":")) continue;

      const eventTypeMatch = raw.match(/^event:\s*(.+)$/m);
      const eventType = eventTypeMatch?.[1]?.trim() ?? "message";
      const data = raw
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).replace(/^ /, ""))
        .join("\n");

      if (eventType === "token") yield { type: "token", data };
      else if (eventType === "reasoning") yield { type: "reasoning", data };
      else if (eventType === "sources") yield { type: "sources", data: JSON.parse(data) as Source[] };
      else if (eventType === "mode") yield { type: "mode", data: data as AnswerMode };
      else if (eventType === "done") yield { type: "done" };
      else if (eventType === "error") yield { type: "error", data };
    }
  }
}

/** Subscribes to (or resumes) a generation already triggered by postMessage(). */
export function streamMessage(messageId: string): AsyncGenerator<StreamEvent> {
  return subscribeToStream(`${API_BASE_URL}/messages/${messageId}/stream`);
}
