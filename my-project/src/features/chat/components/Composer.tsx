import { type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { ArrowUp, Brain, Square, Zap } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { type ModelId, type ReasoningMode } from "@/features/chat/api/chatApi";

const MODEL_OPTIONS: { id: ModelId; label: string }[] = [
  { id: "qwen", label: "Qwen3" },
  { id: "gemini", label: "Gemini Flash" },
];

// User-facing labels only -- the wire values ("concise"/"detailed") are unchanged, they just used
// to surface as "Concise"/"Detailed" in the UI, which read as copy-editing jargon rather than a
// plain choice. "Fast" reads visually lighter (no active-state tint) since it's the quicker,
// lower-effort mode; "Thinking" gets a teal tint matching the thinking capsule's own accent color,
// so picking it visually previews the capsule you're about to see.
const REASONING_MODE_OPTIONS: { id: ReasoningMode; label: string; icon: ReactNode; activeClass: string }[] = [
  { id: "concise", label: "Fast", icon: <Zap className="h-3 w-3" />, activeClass: "bg-surface-card text-foreground" },
  { id: "detailed", label: "Thinking", icon: <Brain className="h-3 w-3" />, activeClass: "bg-primary/15 text-primary" },
];

function SegmentedControl<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { id: T; label: string; icon?: ReactNode; activeClass?: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="inline-flex gap-1 rounded-lg border border-border/60 bg-muted/50 p-1">
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          onClick={() => onChange(option.id)}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium text-muted-foreground transition-all duration-150 hover:text-foreground active:scale-95",
            value === option.id ? cn(option.activeClass ?? "bg-surface-card text-foreground", "shadow-xs") : "hover:bg-surface-hover/60",
          )}
        >
          {option.icon}
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Composer({
  variant,
  input,
  onInputChange,
  model,
  onModelChange,
  reasoningMode,
  onReasoningModeChange,
  onSubmit,
  onKeyDown,
  ready,
  canSend,
  busy,
  onStop,
}: {
  variant: "hero" | "bar";
  input: string;
  onInputChange: (value: string) => void;
  model: ModelId;
  onModelChange: (model: ModelId) => void;
  reasoningMode: ReasoningMode;
  onReasoningModeChange: (mode: ReasoningMode) => void;
  onSubmit: (event: FormEvent) => void;
  onKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
  ready: boolean;
  canSend: boolean;
  busy: boolean;
  onStop: () => void;
}) {
  const isHero = variant === "hero";

  return (
    <div className={isHero ? "w-full" : ""}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <SegmentedControl value={model} options={MODEL_OPTIONS} onChange={onModelChange} />
        {model === "qwen" && (
          <SegmentedControl value={reasoningMode} options={REASONING_MODE_OPTIONS} onChange={onReasoningModeChange} />
        )}
      </div>
      <form
        data-tour="composer"
        onSubmit={onSubmit}
        className={cn(
          "flex items-end gap-2 rounded-xl border border-border/60 bg-surface-card p-2",
          isHero && "p-3 shadow-xs",
        )}
      >
        <Textarea
          value={input}
          onChange={(event) => onInputChange(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={ready ? "Ask a question..." : "Connecting..."}
          rows={1}
          disabled={!ready}
          className={cn(
            "max-h-40 min-h-10 flex-1 resize-none border-none bg-transparent px-2 py-1.5 shadow-none focus-visible:ring-0",
            isHero && "min-h-14 text-base",
          )}
        />
        {busy ? (
          <Button type="button" size="icon" variant="secondary" aria-label="Stop generating" onClick={onStop}>
            <Square className="h-3.5 w-3.5 fill-current" />
          </Button>
        ) : (
          <Button type="submit" size="icon" disabled={!canSend} aria-label="Send message">
            <ArrowUp className="h-4 w-4" />
          </Button>
        )}
      </form>
    </div>
  );
}
