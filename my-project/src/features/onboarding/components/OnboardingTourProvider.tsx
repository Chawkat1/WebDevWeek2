import { useCallback, useState, type ReactNode } from "react";

import {
  DEFAULT_TOUR_STATE,
  OnboardingTourContext,
  STORAGE_KEY,
  type TourState,
  type TourStep,
} from "@/features/onboarding/hooks/useOnboardingTour";

function loadTourState(): TourState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_TOUR_STATE;
    return { ...DEFAULT_TOUR_STATE, ...(JSON.parse(raw) as Partial<TourState>) };
  } catch {
    return DEFAULT_TOUR_STATE;
  }
}

/** One shared source of truth for which onboarding steps have been seen, so the sidebar/composer
 * spotlight (shown once at page load) and the citation/feedback spotlights (shown later, the
 * first time each actually appears on screen -- see ContentTourSpotlights) never race each other
 * writing to the same localStorage key. */
export function OnboardingTourProvider({ children }: { children: ReactNode }) {
  const [tourState, setTourState] = useState<TourState>(loadTourState);

  const completeStep = useCallback((step: TourStep) => {
    setTourState((prev) => {
      if (prev[step]) return prev;
      const next = { ...prev, [step]: true };
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Private-browsing / storage-disabled: the tour just replays next load, harmless.
      }
      return next;
    });
  }, []);

  return (
    <OnboardingTourContext.Provider value={{ tourState, completeStep }}>
      {children}
    </OnboardingTourContext.Provider>
  );
}
