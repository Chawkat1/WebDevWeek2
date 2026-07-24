import type { ModelId, ReasoningMode } from "@/features/chat/api/chatApi";

const MODEL_LABELS: Record<ModelId, string> = {
  qwen: "Qwen3",
  gemini: "Gemini Flash",
};

/**
 * The compact "thinking capsule" -- a bounded, elevated card (not a full-width text row like the
 * final answer) so the in-progress state reads as visibly distinct from a real message, the way
 * Perplexity's own thinking step does. Rendered by MessageBubble as one of two cross-faded layers
 * sharing the same avatar/row, so swapping to the real answer is a morph, not a hard cut -- see
 * MessageBubble.tsx for that.
 */
export function ThinkingIndicator({
  model,
  reasoningMode,
  preview,
}: {
  model: ModelId;
  reasoningMode: ReasoningMode;
  preview?: string;
}) {
  const verb = model === "qwen" && reasoningMode === "detailed" ? "Thinking" : "Generating";

  return (
    <div
      aria-label="Thinking"
      className="inline-flex max-w-md flex-col gap-1 rounded-2xl border border-border/60 bg-surface-card px-3.5 py-2.5 shadow-xs"
    >
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.3s]" />
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.15s]" />
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary" />
        </span>
        <span className="font-medium text-foreground/90">
          {verb} with {MODEL_LABELS[model]}...
        </span>
      </div>
      {preview && (
        <div className="animate-in fade-in truncate text-xs text-muted-foreground/70 duration-300">{preview}</div>
      )}
    </div>
  );
}
