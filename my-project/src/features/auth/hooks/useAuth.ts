import { useCallback, useEffect, useState } from "react";

import {
  devLogin as devLoginRequest,
  getCurrentUser,
  logout as logoutRequest,
  redirectToGoogleLogin,
  sessionReady,
  type AuthUser,
} from "@/lib/auth-client";

/**
 * Thin React wrapper around auth-client.ts's module-level session state -- that module has no
 * idea React exists (deliberately: it's also used by plain fetch wrappers in api-client.ts/
 * chatApi.ts that aren't components), so this hook is what makes login/logout state trigger a
 * re-render anywhere it's used, via `sessionReady` (the awaitable form of the page-load session
 * check) plus local state updated after login/logout calls.
 */
export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void sessionReady.then((restoredUser) => {
      if (cancelled) return;
      setUser(restoredUser ?? getCurrentUser());
      setReady(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const loginWithGoogle = useCallback(() => {
    redirectToGoogleLogin();
  }, []);

  const devLogin = useCallback(async (email: string, displayName: string) => {
    const loggedInUser = await devLoginRequest(email, displayName);
    setUser(loggedInUser);
    return loggedInUser;
  }, []);

  const logout = useCallback(async () => {
    await logoutRequest();
    setUser(null);
  }, []);

  return { user, ready, loginWithGoogle, devLogin, logout };
}
