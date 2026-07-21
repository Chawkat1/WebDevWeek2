import { useCallback, useEffect, useState } from "react";

import { createChat, type ChatSummary } from "@/features/chat/api/chatApi";
import { listChats } from "@/features/conversation-history/api/historyApi";

export function useChatHistory() {
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const startNewChat = useCallback(async () => {
    try {
      const chat = await createChat();
      setChats((prev) => [chat, ...prev]);
      setActiveChatId(chat.id);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the server.");
    }
  }, []);

  const selectChat = useCallback((chatId: string) => {
    setActiveChatId(chatId);
  }, []);

  useEffect(() => {
    let cancelled = false;

    listChats()
      .then((existing) => {
        if (!cancelled) setChats(existing);
      })
      .catch(() => {
        // Non-fatal: an empty sidebar is fine, the create-chat call below still gets a working chat.
      });

    // Inlined rather than calling startNewChat() directly, so the effect's setState calls stay
    // inside a .then()/.catch() chain rather than a reference to a separately-defined callback.
    createChat()
      .then((chat) => {
        if (cancelled) return;
        setChats((prev) => [chat, ...prev]);
        setActiveChatId(chat.id);
        setError(null);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not reach the server.");
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return { chats, activeChatId, error, startNewChat, selectChat };
}
