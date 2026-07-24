import { useEffect, useState } from "react";

/** Tracks the live position of whatever matches `selector`, re-measuring on resize/scroll and on
 * any DOM mutation -- covers both a target present at mount (sidebar, composer) and one that only
 * appears later as a streamed answer renders in (a citation marker, the feedback buttons). A
 * target that's off-screen or collapsed (e.g. the sidebar on mobile, translated out of view
 * rather than unmounted) is treated the same as "not found" -- returns null rather than a
 * highlight box pointing at nothing visible. `selector: null` means "don't track anything" (no
 * observer set up at all) -- returned directly as null rather than stored in state, so disabling
 * tracking never needs a synchronous setState in the effect body itself. */
export function useTourTarget(selector: string | null): DOMRect | null {
  const [rect, setRect] = useState<DOMRect | null>(null);

  useEffect(() => {
    if (!selector) return;
    const measure = () => {
      const el = document.querySelector(selector);
      if (!el) {
        setRect(null);
        return;
      }
      const next = el.getBoundingClientRect();
      const visible = next.width > 0 && next.height > 0 && next.right > 0 && next.bottom > 0;
      setRect(visible ? next : null);
    };
    measure();
    const observer = new MutationObserver(measure);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [selector]);

  return selector ? rect : null;
}
