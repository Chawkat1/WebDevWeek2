import { useCallback, useEffect, useState } from "react";

import { type ChatSummary } from "@/features/chat/api/chatApi";
import { deleteChat as deleteChatRequest, listChats } from "@/features/conversation-history/api/historyApi";

function newDraftKey(): string {
  return `draft-${crypto.randomUUID()}`;
}

export function useChatHistory() {
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  // Deliberately separate from activeChatId: this is what ChatPage is keyed by (see App.tsx),
  // and it must change ONLY on an explicit navigation (picking a different chat, or starting a
  // fresh draft) -- not when a draft session lazily becomes persisted (registerCreatedChat),
  // which must NOT remount ChatPage/useChat mid-send or the in-progress stream would be lost.
  const [sessionKey, setSessionKey] = useState<string>(newDraftKey);
  const [error, setError] = useState<string | null>(null);

  const startNewChat = useCallback(() => {
    // No API call here on purpose -- a chat is only ever created in the database once the user
    // actually sends a first message (see useChat.ts's sendMessage). This used to eagerly call
    // createChat(), which (combined with this same effect running twice under StrictMode in dev)
    // was the actual root cause of phantom empty chats accumulating in the sidebar.
    setActiveChatId(null);
    setSessionKey(newDraftKey());
  }, []);

  const selectChat = useCallback((chatId: string) => {
    setActiveChatId(chatId);
    setSessionKey(chatId);
  }, []);

  /** Called by ChatPage once a draft session's first message lazily creates a real chat. */
  const registerCreatedChat = useCallback((chat: ChatSummary) => {
    setChats((prev) => [chat, ...prev]);
    setActiveChatId(chat.id);
  }, []);

  const deleteChat = useCallback(async (chatId: string) => {
    const remaining = chats.filter((c) => c.id !== chatId);
    setChats(remaining);

    if (chatId === activeChatId) {
      if (remaining.length > 0) {
        selectChat(remaining[0].id);
      } else {
        startNewChat();
      }
    }

    try {
      await deleteChatRequest(chatId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete this chat.");
    }
  }, [chats, activeChatId, selectChat, startNewChat]);

  const refreshChats = useCallback(async () => {
    try {
      const existing = await listChats();
      setChats(existing);
    } catch {
      // Non-fatal -- the sidebar just keeps showing what it had.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    listChats()
      .then((existing) => {
        if (!cancelled) setChats(existing);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not reach the server.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return {
    chats,
    activeChatId,
    sessionKey,
    error,
    startNewChat,
    selectChat,
    refreshChats,
    deleteChat,
    registerCreatedChat,
  };
}
