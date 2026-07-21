import { API_BASE_URL, apiFetch } from "@/lib/api-client";

export type ModelId = "qwen" | "gemini";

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

export type StreamEvent =
  | { type: "token"; data: string }
  | { type: "sources"; data: Source[] }
  | { type: "done" }
  | { type: "error"; data: string };

/**
 * Hand-rolled SSE-over-fetch parser: EventSource doesn't support POST
 * bodies, so /api/chat/stream is consumed by reading the fetch response
 * body stream directly and parsing sse-starlette's event framing
 * (event:/data: lines separated by blank lines, ": ping - ..." keep-alive
 * comments ignored).
 */
export async function* streamChatMessage(
  chatId: string,
  message: string,
  model: ModelId = "qwen",
  topK?: number,
): AsyncGenerator<StreamEvent> {
  const response = await fetch(`${API_BASE_URL}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, message, model, ...(topK ? { top_k: topK } : {}) }),
  });

  if (!response.ok || !response.body) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    // sse-starlette sends CRLF line endings; normalize before splitting on the blank-line event boundary.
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
      else if (eventType === "sources") yield { type: "sources", data: JSON.parse(data) as Source[] };
      else if (eventType === "done") yield { type: "done" };
      else if (eventType === "error") yield { type: "error", data };
    }
  }
}
