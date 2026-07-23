import { useState } from "react";

import { TourSpotlight } from "@/features/onboarding/components/TourSpotlight";
import { useOnboardingTour } from "@/features/onboarding/hooks/useOnboardingTour";

/** The sidebar is off-canvas (translated out of view) below the md breakpoint until the user
 * opens it via the hamburger menu -- spotlighting it there would highlight nothing visible and,
 * since TourSpotlight only calls onDismiss once its target is actually found, would leave the
 * whole tour stuck before ever reaching the composer step. Checked once at mount: this is a
 * one-time onboarding tour, not something that needs to react to a live resize. */
function useIsDesktop(): boolean {
  const [isDesktop] = useState(() => window.matchMedia("(min-width: 768px)").matches);
  return isDesktop;
}

/** Runs once per browser, the very first time the authenticated app shell mounts: a two-step
 * spotlight over the sidebar (desktop only, see useIsDesktop) and the chat composer. The other two
 * onboarding moments (citations, feedback) depend on real message content existing and are handled
 * separately by ContentTourSpotlights, mounted inside MessageList. */
export function TourManager() {
  const { tourState, completeStep } = useOnboardingTour();
  const isDesktop = useIsDesktop();

  if (isDesktop && !tourState.sidebar) {
    return (
      <TourSpotlight
        selector='[data-tour="sidebar"]'
        title="Your chat history"
        description="Past conversations are saved here — pick one up any time, or start a fresh one."
        placement="right"
        onDismiss={() => completeStep("sidebar")}
      />
    );
  }

  if (!tourState.composer) {
    return (
      <TourSpotlight
        selector='[data-tour="composer"]'
        title="Ask anything"
        description="Type a question about your documents here, then press Enter or hit send."
        placement="top"
        onDismiss={() => completeStep("composer")}
      />
    );
  }

  return null;
}
