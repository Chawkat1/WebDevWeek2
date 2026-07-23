import { useEffect, useRef } from "react";

import type { FeedbackRating, ModelId, ReasoningMode } from "@/features/chat/api/chatApi";
import { MessageBubble } from "@/features/chat/components/MessageBubble";
import type { ChatStatus, Message } from "@/features/chat/hooks/useChat";
import { ContentTourSpotlights } from "@/features/onboarding/components/ContentTourSpotlights";

const NEAR_BOTTOM_THRESHOLD_PX = 100;

export function MessageList({
  messages,
  status,
  model,
  reasoningMode,
  reasoningPreview,
  onEditMessage,
  onRegenerate,
  onFeedback,
}: {
  messages: Message[];
  status: ChatStatus;
  model: ModelId;
  reasoningMode: ReasoningMode;
  reasoningPreview?: string;
  onEditMessage: (messageId: string, content: string) => void;
  onRegenerate: (messageId: string) => void;
  onFeedback: (messageId: string, rating: FeedbackRating, reason?: string, comment?: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isNearBottomRef = useRef(true);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const handleScroll = () => {
      const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
      isNearBottomRef.current = distanceFromBottom < NEAR_BOTTOM_THRESHOLD_PX;
    };
    el.addEventListener("scroll", handleScroll, { passive: true });
    return () => el.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    // Don't yank the user back down if they've deliberately scrolled up to read earlier text.
    if (!isNearBottomRef.current) return;
    el.scrollTo({ top: el.scrollHeight });
  }, [messages, status]);

  const busy = status === "thinking" || status === "streaming";
  const lastMessage = messages[messages.length - 1];
  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id;

  return (
    <div ref={containerRef} className="flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
        {messages.map((message) => {
          const isThinking = status === "thinking" && message.id === lastMessage?.id;
          return (
            <MessageBubble
              key={message.id}
              message={message}
              disabled={busy}
              onEdit={message.role === "user" ? (content) => onEditMessage(message.id, content) : undefined}
              onRegenerate={message.id === lastAssistantId ? () => onRegenerate(message.id) : undefined}
              onFeedback={
                message.role === "assistant"
                  ? (rating, reason, comment) => onFeedback(message.id, rating, reason, comment)
                  : undefined
              }
              isLastAssistant={message.id === lastAssistantId}
              thinking={isThinking}
              reasoningPreview={reasoningPreview}
              reasoningMode={reasoningMode}
              model={model}
            />
          );
        })}
      </div>
      <ContentTourSpotlights />
    </div>
  );
}
