import { useCallback, useEffect, useRef, useState } from "react";

import {
  createChat,
  editMessage as editMessageRequest,
  postMessage,
  regenerateMessage as regenerateMessageRequest,
  stopGeneration as stopGenerationRequest,
  streamMessage,
  submitFeedback as submitFeedbackRequest,
  type AnswerMode,
  type ChatSummary,
  type Feedback,
  type FeedbackRating,
  type ModelId,
  type ReasoningMode,
  type Source,
  type StreamEvent,
  type Version,
} from "@/features/chat/api/chatApi";
import { getChat } from "@/features/conversation-history/api/historyApi";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  answerMode?: AnswerMode;
  feedback?: Feedback | null;
  // Superseded (replaced-by-regeneration) versions only, oldest first -- never includes this
  // message's own current content/sources above. See MessageBubble.tsx for the cycling UI.
  versions?: Version[];
}

export type ChatStatus = "initializing" | "idle" | "thinking" | "streaming" | "error";

const MAX_REASONING_PREVIEW = 240;

// The backend already streams continuously (confirmed: sub-30ms gaps between SSE events even
// during long reasoning phases), but token chunks themselves are irregular in size -- a word,
// half a word, sometimes several words if the network delivers a small burst. Revealing each
// chunk the instant it arrives still looks lumpy. REVEAL_INTERVAL_MS paces the *display* of
// already-received text at a steady rhythm, independent of how bursty the underlying chunks are.
const REVEAL_INTERVAL_MS = 30;
// A word (plus its trailing space/punctuation) per tick, not a fixed character count -- reveals
// as whole words so it reads as natural flow instead of a letter-by-letter typewriter. Falls back
// to a small fixed slice for a pathologically long unbroken run (e.g. a URL) so reveal never stalls.
const FALLBACK_SLICE_CHARS = 6;

function nextRevealSlice(pending: string): string {
  const match = pending.match(/^\s*\S+\s*/);
  if (match) return match[0];
  return pending.slice(0, FALLBACK_SLICE_CHARS);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function useChat(
  chatId: string | null,
  onSettled?: () => void,
  onChatCreated?: (chat: ChatSummary) => void,
) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [status, setStatus] = useState<ChatStatus>(chatId ? "initializing" : "idle");
  const [error, setError] = useState<string | null>(null);
  const [activeMessageId, setActiveMessageId] = useState<string | null>(null);
  // Live preview of the model's in-progress reasoning, shown by ThinkingIndicator while status
  // is "thinking" -- kept short (see MAX_REASONING_PREVIEW) since this is a liveness cue, not a
  // transcript. Cleared the moment the first real answer token arrives.
  const [reasoningPreview, setReasoningPreview] = useState("");

  // A draft (chatId === null) lazily becomes real on first send -- tracked in a ref, not state,
  // so sendMessage always has the current id without that update re-triggering the mount effect
  // below (which must run exactly once per ChatPage mount; see useChatHistory.ts's sessionKey
  // comment for why the draft-to-real transition must not remount this hook mid-send).
  const chatIdRef = useRef(chatId);

  // Shared by a fresh send, a resumed-on-load stream, regenerate, and edit -- all are just
  // subscribers to a generation the backend already started (see chatApi.ts's postMessage/
  // streamMessage split).
  //
  // Two concurrent loops, not one: `networkLoop` drains the SSE generator into `pending` as fast
  // as events arrive (the backend itself streams continuously -- see REVEAL_INTERVAL_MS's
  // comment); `revealLoop` independently pops one word off `pending` every tick and appends it to
  // the displayed message, so the on-screen text advances at a steady rhythm regardless of how the
  // underlying chunks were sized or spaced. `shared.done` only flips once the network side has
  // both finished AND every already-buffered word has been revealed, so status/onSettled never
  // fire while text is still visibly trickling in.
  const consumeStream = useCallback(async (assistantId: string, stream: AsyncGenerator<StreamEvent>) => {
    setActiveMessageId(assistantId);
    setReasoningPreview("");

    const shared = { pending: "", networkDone: false };

    const networkLoop = async () => {
      try {
        for await (const event of stream) {
          if (event.type === "token") {
            setStatus("streaming");
            setReasoningPreview("");
            shared.pending += event.data;
          } else if (event.type === "reasoning") {
            setReasoningPreview((prev) => (prev + event.data).slice(-MAX_REASONING_PREVIEW));
          } else if (event.type === "sources") {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, sources: event.data } : m)),
            );
          } else if (event.type === "mode") {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, answerMode: event.data } : m)),
            );
          } else if (event.type === "error") {
            throw new Error(event.data || "Something went wrong while generating a response.");
          } else if (event.type === "done") {
            break;
          }
        }
      } finally {
        shared.networkDone = true;
      }
    };

    const revealLoop = async () => {
      while (!shared.networkDone || shared.pending.length > 0) {
        if (shared.pending.length === 0) {
          await sleep(REVEAL_INTERVAL_MS);
          continue;
        }
        const slice = nextRevealSlice(shared.pending);
        shared.pending = shared.pending.slice(slice.length);
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + slice } : m)),
        );
        await sleep(REVEAL_INTERVAL_MS);
      }
    };

    try {
      await Promise.all([networkLoop(), revealLoop()]);
      setStatus("idle");
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setActiveMessageId(null);
      onSettled?.();
    }
  }, [onSettled]);

  useEffect(() => {
    if (chatId === null) {
      // Draft session -- nothing persisted yet, nothing to load.
      return;
    }
    let cancelled = false;
    getChat(chatId)
      .then((chat) => {
        if (cancelled) return;
        // sources/feedback included -- previously dropped here even when the backend did return
        // them (before this, it never did), which is why the Sources panel/inline citations and
        // the thumbs up/down state vanished on reload for a message that clearly had them
        // moments earlier.
        setMessages(
          chat.messages.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            sources: m.sources,
            feedback: m.feedback,
            versions: m.versions,
          })),
        );

        const last = chat.messages[chat.messages.length - 1];
        if (last?.status === "generating") {
          // A generation was still in flight when this chat was last viewed (page reload, or
          // switched away and back) -- resume watching it. "thinking", not "streaming": we don't
          // yet know whether it's produced any visible tokens, and MessageList's thinking-
          // indicator check requires status "thinking" (not just empty content) to show it --
          // setting "streaming" here was the actual bug: switching back before the first token
          // arrived showed a blank bubble instead of the indicator. consumeStream flips it to
          // "streaming" itself the moment a real token event arrives, same as a fresh send.
          setStatus("thinking");
          void consumeStream(last.id, streamMessage(last.id));
        } else {
          setStatus("idle");
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not load this chat.");
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
    // Intentionally mount-once (this hook's whole instance is remounted on real navigation --
    // see useChatHistory.ts's sessionKey -- so chatId is stable for this instance's lifetime
    // except for the draft->real transition below, which must NOT re-run this load).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const sendMessage = useCallback(async (text: string, model: ModelId, reasoningMode: ReasoningMode) => {
    if (status === "thinking" || status === "streaming") return;

    setError(null);
    // The assistant placeholder is appended right here, synchronously with the user message and
    // the status flip -- not after postMessage() resolves -- so the thinking capsule (which keys
    // off status==="thinking" + this being the last message) appears the instant the prompt is
    // sent, not after a network round-trip. `placeholderId` is a local-only id, swapped for the
    // real backend message_id once postMessage() resolves; consumeStream/MessageList only ever
    // see the real id.
    const placeholderId = `pending-${crypto.randomUUID()}`;
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: text },
      { id: placeholderId, role: "assistant", content: "" },
    ]);
    setStatus("thinking");

    try {
      let currentChatId = chatIdRef.current;
      if (currentChatId === null) {
        const chat = await createChat();
        currentChatId = chat.id;
        chatIdRef.current = chat.id;
        onChatCreated?.(chat);
      }
      const { message_id } = await postMessage(currentChatId, text, model, reasoningMode);
      setMessages((prev) => prev.map((m) => (m.id === placeholderId ? { ...m, id: message_id } : m)));
      await consumeStream(message_id, streamMessage(message_id));
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== placeholderId));
      setStatus("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
      onSettled?.();
    }
  }, [status, consumeStream, onSettled, onChatCreated]);

  const regenerateMessage = useCallback(async (
    messageId: string,
    model: ModelId,
    reasoningMode: ReasoningMode,
  ) => {
    if (status === "thinking" || status === "streaming") return;

    setError(null);
    // Archives the current answer into `versions` right here, locally, the instant regeneration
    // starts -- mirrors exactly what the backend's reset_message_for_regeneration does (see that
    // function's docstring), so the "N/M" version indicator updates immediately instead of only
    // after the next full reload. A previous attempt that errored out before any tokens arrived
    // has empty content -- nothing worth keeping, so it's discarded rather than archived (matches
    // the backend: only a genuinely-complete answer occupies a version slot).
    setMessages((prev) =>
      prev.map((m) => {
        if (m.id !== messageId) return m;
        if (!m.content) return { id: m.id, role: "assistant", content: "", versions: m.versions };
        const archived: Version = {
          content: m.content,
          status: "complete",
          sources: m.sources ?? null,
          created_at: new Date().toISOString(),
        };
        return {
          id: m.id,
          role: "assistant",
          content: "",
          versions: [...(m.versions ?? []), archived],
        };
      }),
    );
    setStatus("thinking");

    try {
      await regenerateMessageRequest(messageId, model, reasoningMode);
      await consumeStream(messageId, streamMessage(messageId));
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
      onSettled?.();
    }
  }, [status, consumeStream, onSettled]);

  const editMessage = useCallback(async (
    messageId: string,
    newContent: string,
    model: ModelId,
    reasoningMode: ReasoningMode,
  ) => {
    if (status === "thinking" || status === "streaming") return;

    setError(null);
    // Same synchronous-placeholder approach as sendMessage -- see its comment.
    const placeholderId = `pending-${crypto.randomUUID()}`;
    setMessages((prev) => {
      const index = prev.findIndex((m) => m.id === messageId);
      if (index === -1) return prev;
      const kept = prev.slice(0, index + 1);
      kept[index] = { ...kept[index], content: newContent };
      return [...kept, { id: placeholderId, role: "assistant", content: "" }];
    });
    setStatus("thinking");

    try {
      const { message_id } = await editMessageRequest(messageId, newContent, model, reasoningMode);
      setMessages((prev) => prev.map((m) => (m.id === placeholderId ? { ...m, id: message_id } : m)));
      await consumeStream(message_id, streamMessage(message_id));
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== placeholderId));
      setStatus("error");
      setError(err instanceof Error ? err.message : "Something went wrong.");
      onSettled?.();
    }
  }, [status, consumeStream, onSettled]);

  const stopGeneration = useCallback(() => {
    if (activeMessageId) void stopGenerationRequest(activeMessageId);
  }, [activeMessageId]);

  /** Optimistic: reflects the new rating locally immediately (so the button highlights without
   * waiting on the round-trip), then rolls back to whatever the message had before if the
   * request actually fails -- rare (network/expired session), but silently keeping a rating the
   * server never saw would be worse than a brief flicker back to unrated. */
  const submitFeedback = useCallback(async (
    messageId: string,
    rating: FeedbackRating,
    reason?: string,
    comment?: string,
  ) => {
    let previous: Feedback | null | undefined;
    setMessages((prev) =>
      prev.map((m) => {
        if (m.id !== messageId) return m;
        previous = m.feedback;
        return { ...m, feedback: { rating, reason: reason ?? null, comment: comment ?? null } };
      }),
    );
    try {
      const confirmed = await submitFeedbackRequest(messageId, rating, reason, comment);
      setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, feedback: confirmed } : m)));
    } catch (err) {
      setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, feedback: previous } : m)));
      setError(err instanceof Error ? err.message : "Could not submit feedback.");
    }
  }, []);

  return {
    messages,
    status,
    error,
    reasoningPreview,
    sendMessage,
    regenerateMessage,
    editMessage,
    stopGeneration,
    submitFeedback,
    ready: status !== "initializing",
  };
}
