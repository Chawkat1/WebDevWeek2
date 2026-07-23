import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";
import { FeedbackModal } from "@/features/chat/components/FeedbackModal";
import type { Feedback, FeedbackRating } from "@/features/chat/api/chatApi";

export function FeedbackButtons({
  feedback,
  onSubmit,
}: {
  feedback?: Feedback | null;
  onSubmit: (rating: FeedbackRating, reason?: string, comment?: string) => void;
}) {
  const [modalOpen, setModalOpen] = useState(false);
  // Confirmation state, per the spec: briefly flashes "Thanks!" next to whichever button was
  // just pressed, on top of the (persistent) highlighted rating state -- same fade-after pattern
  // CopyButton already uses elsewhere in this file's sibling component, for consistency.
  const [justSubmitted, setJustSubmitted] = useState(false);

  const confirm = () => {
    setJustSubmitted(true);
    setTimeout(() => setJustSubmitted(false), 1500);
  };

  const handleUp = () => {
    onSubmit("up");
    confirm();
  };

  const handleDownConfirm = (reason: string, comment?: string) => {
    setModalOpen(false);
    onSubmit("down", reason, comment);
    confirm();
  };

  const isUp = feedback?.rating === "up";
  const isDown = feedback?.rating === "down";

  return (
    <div data-feedback-marker className="inline-flex items-center gap-0.5">
      <button
        type="button"
        aria-label="Good response"
        aria-pressed={isUp}
        onClick={handleUp}
        className={cn(
          "inline-flex items-center gap-1 rounded-md p-1 text-xs transition-colors",
          isUp ? "text-primary" : "text-muted-foreground hover:bg-surface-hover hover:text-foreground",
        )}
      >
        <ThumbsUp className={cn("h-3.5 w-3.5", isUp && "fill-current")} />
      </button>
      <button
        type="button"
        aria-label="Bad response"
        aria-pressed={isDown}
        onClick={() => setModalOpen(true)}
        className={cn(
          "inline-flex items-center gap-1 rounded-md p-1 text-xs transition-colors",
          isDown ? "text-destructive" : "text-muted-foreground hover:bg-surface-hover hover:text-foreground",
        )}
      >
        <ThumbsDown className={cn("h-3.5 w-3.5", isDown && "fill-current")} />
      </button>
      {justSubmitted && (
        <span className="animate-in fade-in text-xs text-muted-foreground duration-200">Thanks!</span>
      )}
      {modalOpen && (
        <FeedbackModal onSubmit={handleDownConfirm} onCancel={() => setModalOpen(false)} />
      )}
    </div>
  );
}
