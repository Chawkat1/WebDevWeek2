import { createContext, useContext } from "react";

export type TourStep = "sidebar" | "composer" | "citation" | "feedback";

export const STORAGE_KEY = "onboardingTour";

export type TourState = Record<TourStep, boolean>;

export const DEFAULT_TOUR_STATE: TourState = {
  sidebar: false,
  composer: false,
  citation: false,
  feedback: false,
};

export const OnboardingTourContext = createContext<{
  tourState: TourState;
  completeStep: (step: TourStep) => void;
} | null>(null);

export function useOnboardingTour() {
  const ctx = useContext(OnboardingTourContext);
  if (!ctx) throw new Error("useOnboardingTour must be used within an OnboardingTourProvider");
  return ctx;
}
