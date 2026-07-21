import { useCallback, useEffect, useState } from "react";

import { streamChatMessage, type ModelId, type Source } from "@/features/chat/api/chatApi";
import { getChat } from "@/features/conversation-history/api/historyApi";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
}

export type ChatStatus = "initializing" | "idle" | "thinking" | "streaming" | "error";

export function useChat(chatId: string) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [status, setStatus] = useState<ChatStatus>("initializing");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getChat(chatId)
      .then((chat) => {
        if (cancelled) return;
        setMessages(chat.messages.map((m) => ({ id: m.id, role: m.role, content: m.content })));
        setStatus("idle");
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not load this chat.");
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [chatId]);

  const sendMessage = useCallback(async (text: string, model: ModelId) => {
    if (status === "thinking" || status === "streaming") return;

    setError(null);
    const userMessage: Message = { id: crypto.randomUUID(), role: "user", content: text };
    const assistantId = crypto.randomUUID();
    setMessages((prev) => [...prev, userMessage, { id: assistantId, role: "assistant", content: "" }]);
    setStatus("thinking");

    try {
      for await (const event of streamChatMessage(chatId, text, model)) {
        if (event.type === "token") {
          setStatus("streaming");
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + event.data } : m)),
          );
        } else if (event.type === "sources") {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, sources: event.data } : m)),
          );
        } else if (event.type === "error") {
          throw new Error(event.data || "Something went wrong while generating a response.");
        } else if (event.type === "done") {
          break;
        }
      }
      setStatus("idle");
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  }, [chatId, status]);

  return {
    messages,
    status,
    error,
    sendMessage,
    ready: status !== "initializing",
  };
}
