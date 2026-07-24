import { TourSpotlight } from "@/features/onboarding/components/TourSpotlight";
import { useOnboardingTour } from "@/features/onboarding/hooks/useOnboardingTour";
import { useTourTarget } from "@/features/onboarding/hooks/useTourTarget";

/** Citations and feedback buttons don't exist until a real assistant answer has rendered, so
 * unlike the sidebar/composer steps these can't run at page load -- this is mounted once inside
 * MessageList and just waits (via useTourTarget's DOM-mutation watching) for its target to appear,
 * however many messages later that turns out to be. Gated on `composer` alone (not `sidebar`) --
 * see TourManager's docstring on why the sidebar step never completes on mobile. If both targets
 * are already on screen at once (the common case: a RAG answer ships citations and feedback
 * buttons together), citation is shown first and feedback follows once it's dismissed, so the two
 * spotlights never overlap. */
export function ContentTourSpotlights() {
  const { tourState, completeStep } = useOnboardingTour();
  const initialStepsDone = tourState.composer;

  const citationRect = useTourTarget(initialStepsDone && !tourState.citation ? "[data-citation-marker]" : null);
  const feedbackRect = useTourTarget(initialStepsDone && !tourState.feedback ? "[data-feedback-marker]" : null);

  if (!initialStepsDone) return null;

  if (!tourState.citation && citationRect) {
    return (
      <TourSpotlight
        selector="[data-citation-marker]"
        title="Inline citations"
        description="Numbers like [1] link straight to the matching source below — click one to jump to it."
        placement="top"
        onDismiss={() => completeStep("citation")}
      />
    );
  }

  if (!tourState.feedback && feedbackRect) {
    return (
      <TourSpotlight
        selector="[data-feedback-marker]"
        title="Rate this answer"
        description="Thumbs up or down helps flag when an answer missed the mark."
        placement="top"
        onDismiss={() => completeStep("feedback")}
      />
    );
  }

  return null;
}
