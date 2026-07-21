import { type FormEvent, type KeyboardEvent, useState } from "react";

import { type ModelId } from "@/features/chat/api/chatApi";
import { Composer } from "@/features/chat/components/Composer";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { MessageList } from "@/features/chat/components/MessageList";
import { useChat } from "@/features/chat/hooks/useChat";

export function ChatPage({ chatId }: { chatId: string }) {
  const { messages, status, error, sendMessage, ready } = useChat(chatId);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<ModelId>("qwen");

  const busy = status === "thinking" || status === "streaming";
  const canSend = ready && input.trim().length > 0 && !busy;

  const submit = () => {
    if (!canSend) return;
    const text = input.trim();
    setInput("");
    void sendMessage(text, model);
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
            onSubmit={handleSubmit}
            onKeyDown={handleKeyDown}
            ready={ready}
            canSend={canSend}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <MessageList messages={messages} status={status} model={model} />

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
          onSubmit={handleSubmit}
          onKeyDown={handleKeyDown}
          ready={ready}
          canSend={canSend}
        />
      </div>
    </div>
  );
}
