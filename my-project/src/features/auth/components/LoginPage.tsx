import { useState } from "react";

// Matches the Google-only login/signup design (Claude Design export, "RAG Chatbot Login/Signup")
// pixel-for-pixel: card 420px/rounded-22px/padding 40x36, logo badge 34px/rounded-9px, heading
// 26px/600, subtitle 15px muted, button rounded-10px/600/15px. Built against this app's own
// design tokens (bg-surface-card, bg-primary, text-foreground, text-muted-foreground, border-
// border) rather than the design's hardcoded hex values -- confirmed those tokens already render
// to the same colors (the design was built to match this project's tokens in the first place),
// so using them keeps this themeable/consistent with the rest of the app instead of forking a
// second, hardcoded palette that could drift from it later.
function GoogleBadge({ spinning }: { spinning?: boolean }) {
  if (spinning) {
    return (
      <span className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-primary-foreground/30 border-t-primary-foreground" />
    );
  }
  return (
    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-black/15 text-xs font-bold text-primary-foreground">
      G
    </span>
  );
}

export function LoginPage({ onGoogleLogin }: { onGoogleLogin: () => void }) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [redirecting, setRedirecting] = useState(false);

  const handleClick = () => {
    setRedirecting(true);
    onGoogleLogin();
  };

  const isSignIn = mode === "signin";

  return (
    <div className="flex h-svh w-full items-center justify-center bg-background px-4">
      <div className="w-full max-w-[420px] rounded-[22px] border border-border bg-surface-card px-9 py-10 shadow-[0_30px_70px_-25px_rgba(0,0,0,0.75)]">
        <div className="mb-8 flex items-center gap-2.5">
          <div className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-[9px] bg-primary text-[15px] font-bold text-primary-foreground">
            C
          </div>
          <span className="text-base font-semibold text-foreground">CIS ChatBot</span>
        </div>

        <h1 className="mb-1.5 text-[26px] font-semibold text-foreground">
          {isSignIn ? "Sign in" : "Create your account"}
        </h1>
        <p className="mb-8 text-[15px] text-muted-foreground">
          {isSignIn ? "Continue to your workspace" : "Start chatting with your workspace"}
        </p>

        <button
          type="button"
          onClick={handleClick}
          disabled={redirecting}
          className="flex w-full items-center justify-center gap-2 rounded-[10px] bg-primary py-2.5 text-[15px] font-semibold text-primary-foreground transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-70"
        >
          <GoogleBadge spinning={redirecting} />
          {redirecting ? "Redirecting..." : "Continue with Google"}
        </button>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          {isSignIn ? "Don't have an account? " : "Already have an account? "}
          <button
            type="button"
            onClick={() => setMode(isSignIn ? "signup" : "signin")}
            className="text-primary hover:underline"
          >
            {isSignIn ? "Sign up" : "Sign in"}
          </button>
        </p>
      </div>
    </div>
  );
}
