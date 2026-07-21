import { useEffect, useRef } from "react";

import type { ModelId } from "@/features/chat/api/chatApi";
import { MessageBubble } from "@/features/chat/components/MessageBubble";
import { ThinkingIndicator } from "@/features/chat/components/ThinkingIndicator";
import type { ChatStatus, Message } from "@/features/chat/hooks/useChat";

export function MessageList({
  messages,
  status,
  model,
}: {
  messages: Message[];
  status: ChatStatus;
  model: ModelId;
}) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight });
  }, [messages, status]);

  const lastMessage = messages[messages.length - 1];
  const showThinking = status === "thinking" && lastMessage?.role === "assistant" && lastMessage.content === "";

  return (
    <div ref={containerRef} className="flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6">
        {messages.map((message) =>
          showThinking && message.id === lastMessage.id ? (
            <ThinkingIndicator key={message.id} model={model} />
          ) : (
            <MessageBubble key={message.id} message={message} />
          ),
        )}
      </div>
    </div>
  );
}
