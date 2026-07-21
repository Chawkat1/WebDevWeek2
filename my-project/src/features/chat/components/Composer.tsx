import { type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { type ModelId } from "@/features/chat/api/chatApi";

const MODEL_OPTIONS: { id: ModelId; label: string }[] = [
  { id: "qwen", label: "Qwen3" },
  { id: "gemini", label: "Gemini 2.5 Flash" },
];

function ModelPicker({ value, onChange }: { value: ModelId; onChange: (model: ModelId) => void }) {
  return (
    <div className="mb-2 inline-flex gap-1 rounded-lg border border-border/60 bg-muted/50 p-1">
      {MODEL_OPTIONS.map((option) => (
        <button
          key={option.id}
          type="button"
          onClick={() => onChange(option.id)}
          className={cn(
            "rounded-md px-2.5 py-1 text-xs font-medium text-muted-foreground transition-colors",
            value === option.id && "bg-background text-foreground shadow-xs",
          )}
        >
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
  onSubmit,
  onKeyDown,
  ready,
  canSend,
}: {
  variant: "hero" | "bar";
  input: string;
  onInputChange: (value: string) => void;
  model: ModelId;
  onModelChange: (model: ModelId) => void;
  onSubmit: (event: FormEvent) => void;
  onKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
  ready: boolean;
  canSend: boolean;
}) {
  const isHero = variant === "hero";

  return (
    <div className={isHero ? "w-full" : ""}>
      <ModelPicker value={model} onChange={onModelChange} />
      <form
        onSubmit={onSubmit}
        className={cn(
          "flex items-end gap-2 rounded-xl border border-border/60 bg-background p-2",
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
        <Button type="submit" size="icon" disabled={!canSend} aria-label="Send message">
          <ArrowUp className="h-4 w-4" />
        </Button>
      </form>
    </div>
  );
}
