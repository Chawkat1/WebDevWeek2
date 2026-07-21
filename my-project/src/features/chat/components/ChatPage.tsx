import { type FormEvent, type KeyboardEvent, useState } from "react";
import { ArrowUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { type ModelId } from "@/features/chat/api/chatApi";
import { ErrorBanner } from "@/features/chat/components/ErrorBanner";
import { MessageList } from "@/features/chat/components/MessageList";
import { useChat } from "@/features/chat/hooks/useChat";

const MODEL_OPTIONS: { id: ModelId; label: string }[] = [
  { id: "qwen", label: "Qwen3" },
  { id: "gemini", label: "Gemini 2.5 Flash" },
];

function ModelPicker({ value, onChange }: { value: ModelId; onChange: (model: ModelId) => void }) {
  return (
    <div className="mb-2 inline-flex gap-1 rounded-lg border border-border bg-muted/50 p-1">
      {MODEL_OPTIONS.map((option) => (
        <button
          key={option.id}
          type="button"
          onClick={() => onChange(option.id)}
          className={cn(
            "rounded-md px-2.5 py-1 text-xs font-medium text-muted-foreground transition-colors",
            value === option.id && "bg-background text-foreground shadow-sm",
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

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

  return (
    <div className="flex h-full flex-col">
      {messages.length === 0 ? (
        <div className="flex flex-1 items-center justify-center px-4">
          <h1 className="text-2xl font-medium text-foreground">What would you like to know?</h1>
        </div>
      ) : (
        <MessageList messages={messages} status={status} model={model} />
      )}

      <div className="mx-auto w-full max-w-3xl px-4 pb-6">
        {status === "error" && messages.length > 0 && (
          <div className="mb-3">
            <ErrorBanner message={error ?? "Something went wrong."} />
          </div>
        )}
        <ModelPicker value={model} onChange={setModel} />
        <form
          onSubmit={handleSubmit}
          className="flex items-end gap-2 rounded-2xl border border-border bg-background p-2 shadow-sm"
        >
          <Textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={ready ? "Ask a question..." : "Connecting..."}
            rows={1}
            disabled={!ready}
            className="max-h-40 min-h-10 flex-1 resize-none border-none bg-transparent px-2 py-1.5 shadow-none focus-visible:ring-0"
          />
          <Button type="submit" size="icon" disabled={!canSend} aria-label="Send message">
            <ArrowUp className="h-4 w-4" />
          </Button>
        </form>
      </div>
    </div>
  );
}
