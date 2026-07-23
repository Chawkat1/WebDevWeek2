import { type FormEvent, type KeyboardEvent, useEffect, useState } from "react";

import { type ChatSummary, type ModelId, type ReasoningMode } from "@/features/chat/api/chatApi";
import { Composer } from "@/features/chat/components/Composer";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { MessageList } from "@/features/chat/components/MessageList";
import { useChat } from "@/features/chat/hooks/useChat";

const REASONING_MODE_STORAGE_KEY = "reasoningMode";

function loadReasoningMode(): ReasoningMode {
  const stored = localStorage.getItem(REASONING_MODE_STORAGE_KEY);
  return stored === "detailed" ? "detailed" : "concise";
}

export function ChatPage({
  chatId,
  onMessageSettled,
  onChatCreated,
}: {
  chatId: string | null;
  onMessageSettled?: () => void;
  onChatCreated?: (chat: ChatSummary) => void;
}) {
  const {
    messages,
    status,
    error,
    reasoningPreview,
    sendMessage,
    regenerateMessage,
    editMessage,
    stopGeneration,
    submitFeedback,
    ready,
  } = useChat(chatId, onMessageSettled, onChatCreated);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<ModelId>("qwen");
  const [reasoningMode, setReasoningMode] = useState<ReasoningMode>(loadReasoningMode);

  useEffect(() => {
    localStorage.setItem(REASONING_MODE_STORAGE_KEY, reasoningMode);
  }, [reasoningMode]);

  const busy = status === "thinking" || status === "streaming";
  const canSend = ready && input.trim().length > 0 && !busy;

  const submit = () => {
    if (!canSend) return;
    const text = input.trim();
    setInput("");
    void sendMessage(text, model, reasoningMode);
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    submit();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  const handleEditMessage = (messageId: string, content: string) => {
    void editMessage(messageId, content, model, reasoningMode);
  };

  const handleRegenerate = (messageId: string) => {
    void regenerateMessage(messageId, model, reasoningMode);
  };

  if (status === "error" && messages.length === 0) {
    return (
      <div className="flex h-full items-center justify-center p-4">
        <ErrorBanner message={error ?? "Could not load this chat."} />
      </div>
    );
  }

  if (messages.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-6 px-4">
        <h1 className="font-serif text-3xl font-medium text-foreground">What would you like to know?</h1>
        <div className="w-full max-w-2xl">
          <Composer
            variant="hero"
            input={input}
            onInputChange={setInput}
            model={model}
            onModelChange={setModel}
            reasoningMode={reasoningMode}
            onReasoningModeChange={setReasoningMode}
            onSubmit={handleSubmit}
            onKeyDown={handleKeyDown}
            ready={ready}
            canSend={canSend}
            busy={busy}
            onStop={stopGeneration}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <MessageList
        messages={messages}
        status={status}
        model={model}
        reasoningMode={reasoningMode}
        reasoningPreview={reasoningPreview}
        onEditMessage={handleEditMessage}
        onRegenerate={handleRegenerate}
        onFeedback={submitFeedback}
      />

      <div className="mx-auto w-full max-w-3xl px-4 pb-6">
        {status === "error" && (
          <div className="mb-3">
            <ErrorBanner message={error ?? "Something went wrong."} />
          </div>
        )}
        <Composer
          variant="bar"
          input={input}
          onInputChange={setInput}
          model={model}
          onModelChange={setModel}
          reasoningMode={reasoningMode}
          onReasoningModeChange={setReasoningMode}
          onSubmit={handleSubmit}
          onKeyDown={handleKeyDown}
          ready={ready}
          canSend={canSend}
          busy={busy}
          onStop={stopGeneration}
        />
      </div>
    </div>
  );
}
