import type { ModelId } from "@/features/chat/api/chatApi";

const MODEL_LABELS: Record<ModelId, string> = {
  qwen: "Thinking with Qwen3...",
  gemini: "Thinking with Gemini 2.5 Flash...",
};

export function ThinkingIndicator({ model }: { model: ModelId }) {
  return (
    <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground" aria-label="Thinking">
      <span className="flex items-center gap-1.5">
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.3s]" />
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.15s]" />
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground" />
      </span>
      {MODEL_LABELS[model]}
    </div>
  );
}
