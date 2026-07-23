import { type CSSProperties } from "react";

import { useTourTarget } from "@/features/onboarding/hooks/useTourTarget";

const SPOTLIGHT_PADDING = 6;

function placementStyle(rect: DOMRect, placement: "top" | "bottom" | "left" | "right"): CSSProperties {
  const base: CSSProperties = { position: "fixed", zIndex: 71, maxWidth: 280 };
  switch (placement) {
    case "bottom":
      return { ...base, top: rect.bottom + SPOTLIGHT_PADDING + 10, left: Math.min(Math.max(12, rect.left), window.innerWidth - 292) };
    case "top":
      return { ...base, bottom: window.innerHeight - rect.top + SPOTLIGHT_PADDING + 10, left: Math.min(Math.max(12, rect.left), window.innerWidth - 292) };
    case "left":
      return { ...base, top: Math.max(12, rect.top), right: window.innerWidth - rect.left + SPOTLIGHT_PADDING + 10 };
    case "right":
      return { ...base, top: Math.max(12, rect.top), left: rect.right + SPOTLIGHT_PADDING + 10 };
  }
}

/** Renders nothing until `selector` resolves to a visible element -- callers can mount this
 * unconditionally (see TourManager/ContentTourSpotlights) and it just waits. Clicking anywhere,
 * including the highlighted element itself, dismisses the step (the highlight box has
 * pointer-events: none, so the click always lands on the full-screen catcher beneath it) -- a
 * second, real click is what actually operates whatever was highlighted, which is the standard
 * "acknowledge the tip, then use the feature" tour pattern. */
export function TourSpotlight({
  selector,
  title,
  description,
  placement = "bottom",
  onDismiss,
}: {
  selector: string;
  title: string;
  description: string;
  placement?: "top" | "bottom" | "left" | "right";
  onDismiss: () => void;
}) {
  const rect = useTourTarget(selector);
  if (!rect) return null;

  const highlightStyle: CSSProperties = {
    position: "fixed",
    top: rect.top - SPOTLIGHT_PADDING,
    left: rect.left - SPOTLIGHT_PADDING,
    width: rect.width + SPOTLIGHT_PADDING * 2,
    height: rect.height + SPOTLIGHT_PADDING * 2,
    borderRadius: 12,
    boxShadow: "0 0 0 9999px rgba(0,0,0,0.65)",
    pointerEvents: "none",
    zIndex: 70,
  };

  return (
    <>
      <div className="fixed inset-0 z-[69]" onClick={onDismiss} aria-hidden="true" />
      <div style={highlightStyle} className="animate-in fade-in duration-200" />
      <div
        style={placementStyle(rect, placement)}
        className="animate-in fade-in zoom-in-95 rounded-lg border border-border/60 bg-surface-card p-3 shadow-xl duration-200"
      >
        <div className="mb-1 text-sm font-medium text-foreground">{title}</div>
        <p className="mb-2 text-xs text-muted-foreground">{description}</p>
        <div className="flex justify-end">
          <button
            type="button"
            onClick={onDismiss}
            className="rounded-md bg-primary px-2.5 py-1 text-xs font-medium text-primary-foreground hover:bg-primary/90"
          >
            Got it
          </button>
        </div>
      </div>
    </>
  );
}
