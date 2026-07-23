import { useCallback, useEffect, useState } from "react";

import { type ChatSummary } from "@/features/chat/api/chatApi";
import { deleteChat as deleteChatRequest, listChats } from "@/features/conversation-history/api/historyApi";

const ACTIVE_CHAT_STORAGE_KEY = "activeChatId";

function newDraftKey(): string {
  return `draft-${crypto.randomUUID()}`;
}

// localStorage, not a URL route -- this app has zero routing infrastructure today (no
// react-router, no history-API usage anywhere), so a URL-based approach (/chat/:id) would be a
// materially bigger, riskier change for comparatively little benefit here (no deep-linking/
// sharing requirement was asked for, just "don't lose my place on reload"). A plain try/catch
// around every access: localStorage can throw (private browsing, quota, disabled storage) and
// losing "restore on reload" is an acceptable degradation, not worth crashing the app over.
function readStoredChatId(): string | null {
  try {
    return localStorage.getItem(ACTIVE_CHAT_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredChatId(chatId: string | null): void {
  try {
    if (chatId === null) localStorage.removeItem(ACTIVE_CHAT_STORAGE_KEY);
    else localStorage.setItem(ACTIVE_CHAT_STORAGE_KEY, chatId);
  } catch {
    // See readStoredChatId's comment.
  }
}

export function useChatHistory(authReady: boolean) {
  const [chats, setChats] = useState<ChatSummary[]>([]);
  // Seeded from localStorage optimistically -- not yet known to be valid (could be deleted, or
  // belong to a different account entirely if this browser was previously used by someone
  // else). The mount effect below validates it against the real fetched chat list the moment
  // that resolves, and clears it if it doesn't match -- so the worst case is one render showing
  // a chat that a moment later reverts to the empty/draft state, never a lasting wrong display.
  const storedChatId = readStoredChatId();
  const [activeChatId, setActiveChatId] = useState<string | null>(storedChatId);
  // Deliberately separate from activeChatId: this is what ChatPage is keyed by (see App.tsx),
  // and it must change ONLY on an explicit navigation (picking a different chat, or starting a
  // fresh draft) -- not when a draft session lazily becomes persisted (registerCreatedChat),
  // which must NOT remount ChatPage/useChat mid-send or the in-progress stream would be lost.
  const [sessionKey, setSessionKey] = useState<string>(() => storedChatId ?? newDraftKey());
  const [error, setError] = useState<string | null>(null);

  const startNewChat = useCallback(() => {
    // No API call here on purpose -- a chat is only ever created in the database once the user
    // actually sends a first message (see useChat.ts's sendMessage). This used to eagerly call
    // createChat(), which (combined with this same effect running twice under StrictMode in dev)
    // was the actual root cause of phantom empty chats accumulating in the sidebar.
    setActiveChatId(null);
    setSessionKey(newDraftKey());
    writeStoredChatId(null);
  }, []);

  const selectChat = useCallback((chatId: string) => {
    setActiveChatId(chatId);
    setSessionKey(chatId);
    writeStoredChatId(chatId);
  }, []);

  /** Called by ChatPage once a draft session's first message lazily creates a real chat. */
  const registerCreatedChat = useCallback((chat: ChatSummary) => {
    setChats((prev) => [chat, ...prev]);
    setActiveChatId(chat.id);
    writeStoredChatId(chat.id);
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
    // Gated on authReady: restoring a session from the refresh cookie (useAuth's sessionReady)
    // is an async round-trip, and this effect otherwise fires on mount regardless of whether
    // that's finished -- listChats() would go out with no access token yet, get a real 401
    // (not a transient/retryable one), and since this effect's deps used to be `[]` it would
    // never fire again even after the user was genuinely logged in moments later. Depending on
    // authReady means: skip the doomed fetch while it's false, then run for real the instant it
    // flips true.
    if (!authReady) return;
    let cancelled = false;
    // Read fresh here (not the outer `storedChatId`) so this effect's own dependency array can
    // stay exactly [authReady] without an exhaustive-deps complaint about a stale-closure value.
    const currentStoredChatId = readStoredChatId();
    listChats()
      .then((existing) => {
        if (cancelled) return;
        setChats(existing);
        // Validate the optimistically-restored chat id against the real list -- a stale
        // reference (deleted since, or left over from a different account on a shared browser)
        // falls back to a fresh draft instead of pointing at a chat that will never resolve.
        if (currentStoredChatId && !existing.some((c) => c.id === currentStoredChatId)) {
          writeStoredChatId(null);
          setActiveChatId(null);
          setSessionKey(newDraftKey());
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not reach the server.");
      });
    return () => {
      cancelled = true;
    };
  }, [authReady]);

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
