import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

const REASON_CHIPS = [
  "Incorrect information",
  "Not relevant to my question",
  "Incomplete answer",
  "Hard to understand",
  "Other",
];

export function FeedbackModal({
  onSubmit,
  onCancel,
}: {
  onSubmit: (reason: string, comment?: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState<string | null>(null);
  const [comment, setComment] = useState("");

  const handleSubmit = () => {
    if (!reason) return;
    onSubmit(reason, comment.trim() || undefined);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onCancel}
    >
      <div
        className="w-full max-w-sm rounded-xl border border-border/60 bg-surface-card p-4 shadow-xs"
        onClick={(event) => event.stopPropagation()}
      >
        <h2 className="mb-1 text-sm font-semibold text-foreground">What went wrong?</h2>
        <p className="mb-3 text-xs text-muted-foreground">
          Pick a reason so we can improve future answers.
        </p>

        <div className="mb-3 flex flex-wrap gap-1.5">
          {REASON_CHIPS.map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => setReason(chip)}
              className={
                reason === chip
                  ? "rounded-full bg-primary px-3 py-1 text-xs font-medium text-primary-foreground"
                  : "rounded-full border border-border/60 bg-surface-raised px-3 py-1 text-xs text-muted-foreground transition-colors hover:bg-surface-hover hover:text-foreground"
              }
            >
              {chip}
            </button>
          ))}
        </div>

        <Textarea
          value={comment}
          onChange={(event) => setComment(event.target.value)}
          placeholder="Anything else? (optional)"
          rows={3}
          className="mb-3 resize-none text-sm"
        />

        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="default" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="button" size="default" disabled={!reason} onClick={handleSubmit}>
            Submit
          </Button>
        </div>
      </div>
    </div>
  );
}
