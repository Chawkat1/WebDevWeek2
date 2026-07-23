import { Sparkles } from "lucide-react";

// Shared by MessageBubble's assistant branch and ThinkingIndicator, so the "answer is arriving"
// and "answer has arrived" states are guaranteed to look like the same speaker, not two
// hand-matched copies that can drift apart. `active` (ThinkingIndicator only) adds a subtle
// pulsing glow behind the icon -- same footprint either way, so there's no layout jump when a
// message swaps from the thinking state to its final rendered content.
export function AssistantAvatar({ active = false }: { active?: boolean }) {
  return (
    <div className="relative flex h-8 w-8 shrink-0 items-center justify-center">
      {active && (
        <span className="absolute inset-0 animate-pulse rounded-full bg-primary/25 [animation-duration:1.5s]" />
      )}
      <div className="relative flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary">
        <Sparkles className="h-4 w-4" />
      </div>
    </div>
  );
}
