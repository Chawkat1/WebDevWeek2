import { Check, Copy, RotateCcw } from "lucide-react";
import { type KeyboardEvent, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { AssistantAvatar } from "@/features/chat/components/AssistantAvatar";
import { SourcePanel } from "@/features/chat/components/SourcePanel";
import { ThinkingIndicator } from "@/features/chat/components/ThinkingIndicator";
import type { ModelId, ReasoningMode } from "@/features/chat/api/chatApi";
import type { Message } from "@/features/chat/hooks/useChat";

const markdownComponents: Components = {
  p: ({ ...props }) => <p className="mb-3 leading-relaxed last:mb-0" {...props} />,
  strong: ({ ...props }) => <strong className="font-semibold text-foreground" {...props} />,
  ul: ({ ...props }) => <ul className="mb-3 list-disc space-y-1 pl-5 last:mb-0" {...props} />,
  ol: ({ ...props }) => <ol className="mb-3 list-decimal space-y-1 pl-5 last:mb-0" {...props} />,
  li: ({ ...props }) => <li className="leading-relaxed" {...props} />,
  a: ({ ...props }) => (
    <a className="underline underline-offset-2 hover:text-primary" target="_blank" rel="noreferrer" {...props} />
  ),
  code: ({ ...props }) => (
    <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.85em]" {...props} />
  ),
  pre: ({ ...props }) => (
    <pre className="mb-3 overflow-x-auto rounded-lg bg-muted p-3 font-mono text-[0.85em] last:mb-0" {...props} />
  ),
};

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    void navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs text-muted-foreground opacity-0 transition-opacity hover:bg-surface-hover hover:text-foreground group-hover:opacity-100"
    >
      {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export function MessageBubble({
  message,
  onEdit,
  onRegenerate,
  isLastAssistant,
  disabled,
  thinking,
  reasoningPreview,
  reasoningMode = "concise",
  model = "qwen",
}: {
  message: Message;
  onEdit?: (content: string) => void;
  onRegenerate?: () => void;
  isLastAssistant?: boolean;
  disabled?: boolean;
  /** True only for the in-flight assistant turn -- crossfades the thinking capsule with the
   * real content below instead of swapping components (which would cut instead of morph). */
  thinking?: boolean;
  reasoningPreview?: string;
  reasoningMode?: ReasoningMode;
  model?: ModelId;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);

  if (message.role === "user") {
    if (isEditing) {
      const submitEdit = () => {
        const trimmed = draft.trim();
        setIsEditing(false);
        if (trimmed && trimmed !== message.content) onEdit?.(trimmed);
      };
      const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          submitEdit();
        } else if (event.key === "Escape") {
          setDraft(message.content);
          setIsEditing(false);
        }
      };
      return (
        <div className="flex justify-end">
          <div className="w-full max-w-[75%] rounded-xl border border-border/60 bg-surface-card p-2">
            <Textarea
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              autoFocus
              rows={2}
              className="border-none bg-transparent p-1 text-sm shadow-none focus-visible:ring-0"
            />
            <div className="flex justify-end gap-2 px-1 pb-1 text-xs text-muted-foreground">
              <button type="button" onClick={() => { setDraft(message.content); setIsEditing(false); }}>
                Cancel
              </button>
              <button type="button" className="font-medium text-foreground" onClick={submitEdit}>
                Save &amp; resubmit
              </button>
            </div>
          </div>
        </div>
      );
    }

    return (
      <div className="group flex animate-in fade-in slide-in-from-bottom-1 justify-end duration-200">
        <button
          type="button"
          disabled={!onEdit || disabled}
          onClick={() => {
            setDraft(message.content);
            setIsEditing(true);
          }}
          className={cn(
            "max-w-[75%] rounded-xl bg-surface-card px-4 py-2 text-left text-sm text-foreground",
            onEdit && !disabled && "cursor-text hover:ring-1 hover:ring-border",
          )}
        >
          {message.content}
        </button>
      </div>
    );
  }

  return (
    <div className="group flex animate-in fade-in slide-in-from-bottom-1 gap-3 duration-200">
      <AssistantAvatar active={thinking} />
      {/* Both layers share this grid cell (col/row-start-1 stacks them) so the row's height
          tracks whichever is taller and the crossfade is a pure opacity transition -- no
          absolute positioning, no fixed height, text reflow keeps working normally. */}
      <div className="grid min-w-0 flex-1">
        <div
          className={cn(
            "col-start-1 row-start-1 self-start transition-opacity duration-300",
            thinking ? "opacity-100" : "pointer-events-none opacity-0",
          )}
        >
          <ThinkingIndicator model={model} reasoningMode={reasoningMode} preview={reasoningPreview} />
        </div>
        <div
          className={cn(
            "col-start-1 row-start-1 text-sm text-foreground transition-opacity duration-300",
            thinking ? "pointer-events-none opacity-0" : "opacity-100",
            !message.content && "text-muted-foreground",
          )}
        >
          {message.answerMode === "fallback" && (
            <div className="mb-3 rounded-md border border-border/60 bg-muted/50 px-3 py-1.5 text-xs text-muted-foreground">
              Outside the CIS Controls documents — answering from general knowledge
            </div>
          )}
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
            {message.content}
          </ReactMarkdown>
          {message.sources?.length ? (
            <div className="mt-3">
              <div className="mb-1.5 text-xs font-medium text-muted-foreground">Sources</div>
              <SourcePanel sources={message.sources} />
            </div>
          ) : null}
          {message.content && (
            <div className="mt-1 flex items-center gap-1">
              <CopyButton text={message.content} />
              {isLastAssistant && onRegenerate && (
                <button
                  type="button"
                  disabled={disabled}
                  onClick={onRegenerate}
                  className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs text-muted-foreground opacity-0 transition-opacity hover:bg-surface-hover hover:text-foreground group-hover:opacity-100 disabled:pointer-events-none disabled:opacity-0"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Regenerate
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
