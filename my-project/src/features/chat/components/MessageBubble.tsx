import { Check, ChevronLeft, ChevronRight, Copy, RotateCcw } from "lucide-react";
import { type KeyboardEvent, type MouseEvent, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { AssistantAvatar } from "@/features/chat/components/AssistantAvatar";
import { FeedbackButtons } from "@/features/chat/components/FeedbackButtons";
import { SourcePanel } from "@/features/chat/components/SourcePanel";
import { ThinkingIndicator } from "@/features/chat/components/ThinkingIndicator";
import type { FeedbackRating, ModelId, ReasoningMode, Source } from "@/features/chat/api/chatApi";
import type { Message } from "@/features/chat/hooks/useChat";

const CITATION_HREF_PREFIX = "#cite-";

/**
 * The model cites using the RAG corpus's raw chunk ids (e.g. "[441]", or "[491, 227]" for a
 * multi-chunk claim -- see backend/rag/bridge.py's CHAT_SYSTEM_PROMPT), while SourcePanel numbers
 * the same sources sequentially (1-5) in the order they were retrieved. Those two numbers were
 * never connected before this -- this re-maps each raw chunk id found in the text to its
 * SourcePanel position and turns it into a markdown link ("[1](#cite-1)") that the `a` override
 * below renders as a clickable citation chip instead of a normal link. A bracket whose numbers
 * don't match any current source (shouldn't normally happen, but not guaranteed never to) is
 * left as plain text rather than silently dropped -- the citation is still visible, just inert.
 */
function remapCitations(content: string, sources: Source[] | undefined): string {
  if (!sources?.length) return content;
  const chunkIdToIndex = new Map<number, number>();
  sources.forEach((source, i) => chunkIdToIndex.set(source.chunk_id, i + 1));

  return content.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (original, group: string) => {
    const mapped = group
      .split(",")
      .map((id) => chunkIdToIndex.get(Number(id.trim())))
      .filter((n): n is number => n !== undefined);
    if (mapped.length === 0) return original;
    return mapped.map((n) => `[${n}](${CITATION_HREF_PREFIX}${n})`).join("");
  });
}

/** Scrolls to and briefly flashes the matching SourcePanel card. Scoped via data-message-root
 * (see MessageBubble's return below) rather than a global id, so this works independently per
 * message even though citation numbers 1-5 repeat across every message in the chat. SourcePanel
 * is a collapsed-by-default <details> accordion, so a closed panel hides the card entirely
 * (scrollIntoView on a display:none descendant is a no-op) -- force it open first, synchronously,
 * before measuring/scrolling. */
function handleCitationClick(event: MouseEvent<HTMLButtonElement>, index: string) {
  const root = event.currentTarget.closest("[data-message-root]");
  const card = root?.querySelector<HTMLElement>(`[data-source-index="${index}"]`);
  if (!card) return;
  const panel = card.closest<HTMLDetailsElement>("details[data-sources-panel]");
  if (panel) panel.open = true;
  card.scrollIntoView({ behavior: "smooth", block: "center" });
  card.classList.add("ring-2", "ring-primary", "bg-primary/10");
  window.setTimeout(() => {
    card.classList.remove("ring-2", "ring-primary", "bg-primary/10");
  }, 1500);
}

const markdownComponents: Components = {
  p: ({ ...props }) => <p className="mb-3 leading-relaxed last:mb-0" {...props} />,
  strong: ({ ...props }) => <strong className="font-semibold text-foreground" {...props} />,
  ul: ({ ...props }) => <ul className="mb-3 list-disc space-y-1 pl-5 last:mb-0" {...props} />,
  ol: ({ ...props }) => <ol className="mb-3 list-decimal space-y-1 pl-5 last:mb-0" {...props} />,
  li: ({ ...props }) => <li className="leading-relaxed" {...props} />,
  a: ({ href, children, ...props }) => {
    if (href?.startsWith(CITATION_HREF_PREFIX)) {
      const index = href.slice(CITATION_HREF_PREFIX.length);
      return (
        <button
          type="button"
          data-citation-marker
          onClick={(event) => handleCitationClick(event, index)}
          className="mx-0.5 inline-flex h-4 min-w-4 -translate-y-0.5 items-center justify-center rounded bg-primary/15 px-1 text-[10px] font-semibold leading-none text-primary hover:bg-primary/30"
        >
          {children}
        </button>
      );
    }
    return (
      <a
        href={href}
        className="underline underline-offset-2 hover:text-primary"
        target="_blank"
        rel="noreferrer"
        {...props}
      >
        {children}
      </a>
    );
  },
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
  onFeedback,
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
  onFeedback?: (rating: FeedbackRating, reason?: string, comment?: string) => void;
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
  // undefined = viewing the live/current answer (message.content/sources below); a number is an
  // index into pastVersions, viewing a frozen older answer instead. Purely local/ephemeral --
  // deliberately not persisted (see backend/repositories/models.py's MessageDoc docstring):
  // "which version you were looking at" isn't meaningful state to restore on reload, unlike the
  // versions themselves.
  const [viewingVersionIndex, setViewingVersionIndex] = useState<number | undefined>(undefined);
  const pastVersions = message.versions ?? [];

  // Snaps back to the live answer whenever a new version is archived (regeneration started) --
  // otherwise clicking Regenerate while browsing an old version would leave the UI pinned on
  // that stale version while a new one streams in behind it, unseen. Adjusted during render
  // (React's documented pattern for "reset state when a prop changes"), not in a useEffect --
  // setState-in-effect would cost an extra render/commit for what's otherwise a same-render fixup.
  const [lastVersionCount, setLastVersionCount] = useState(pastVersions.length);
  if (pastVersions.length !== lastVersionCount) {
    setLastVersionCount(pastVersions.length);
    setViewingVersionIndex(undefined);
  }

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

  // Viewing an older, frozen version swaps in its content/sources everywhere below -- Copy,
  // citation remapping, and the Sources panel all reflect whatever's actually on screen.
  // Regenerate/Feedback stay tied to the message's live state regardless (see this file's
  // comment on viewingVersionIndex): "rate this message" and "get a new answer" aren't
  // meaningfully per-version concepts here, only "what am I currently reading" is.
  const viewingPast = viewingVersionIndex !== undefined;
  const displayedContent = viewingPast ? pastVersions[viewingVersionIndex].content : message.content;
  const displayedSources = viewingPast ? (pastVersions[viewingVersionIndex].sources ?? undefined) : message.sources;
  const totalVersions = pastVersions.length + 1;
  const displayIndex = viewingVersionIndex ?? pastVersions.length;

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
          data-message-root
          className={cn(
            "col-start-1 row-start-1 text-sm text-foreground transition-opacity duration-300",
            thinking ? "pointer-events-none opacity-0" : "opacity-100",
            !displayedContent && "text-muted-foreground",
          )}
        >
          {message.answerMode === "fallback" && (
            <div className="mb-3 rounded-md border border-border/60 bg-muted/50 px-3 py-1.5 text-xs text-muted-foreground">
              Outside the CIS Controls documents — answering from general knowledge
            </div>
          )}
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
            {remapCitations(displayedContent, displayedSources)}
          </ReactMarkdown>
          {displayedSources?.length ? (
            <div className="mt-3">
              <SourcePanel sources={displayedSources} />
            </div>
          ) : null}
          {displayedContent && (
            <div className="mt-1 flex items-center gap-1">
              <CopyButton text={displayedContent} />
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
              {onFeedback && (
                <FeedbackButtons
                  feedback={message.feedback}
                  onSubmit={(rating, reason, comment) => onFeedback(rating, reason, comment)}
                />
              )}
              {pastVersions.length > 0 && (
                <div className="ml-auto inline-flex items-center gap-0.5 text-xs text-muted-foreground">
                  <button
                    type="button"
                    aria-label="Previous version"
                    disabled={displayIndex === 0}
                    onClick={() => setViewingVersionIndex(displayIndex - 1)}
                    className="rounded p-0.5 hover:bg-surface-hover hover:text-foreground disabled:pointer-events-none disabled:opacity-30"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                  </button>
                  <span className="tabular-nums">
                    {displayIndex + 1}/{totalVersions}
                  </span>
                  <button
                    type="button"
                    aria-label="Next version"
                    disabled={displayIndex >= pastVersions.length}
                    onClick={() =>
                      setViewingVersionIndex(displayIndex + 1 >= pastVersions.length ? undefined : displayIndex + 1)
                    }
                    className="rounded p-0.5 hover:bg-surface-hover hover:text-foreground disabled:pointer-events-none disabled:opacity-30"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
