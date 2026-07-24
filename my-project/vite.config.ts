import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import basicSsl from "@vitejs/plugin-basic-ssl";

// https, not http -- required for SameSite=Lax refresh-token cookies from the .NET auth service
// (https://localhost:7099) to round-trip at all. Browsers compare *scheme* as part of same-site
// determination ("schemeful same-site"): http://localhost:5173 and https://localhost:7099 have
// the same hostname but different schemes, so a cross-scheme fetch is treated as cross-*site*,
// and SameSite=Lax cookies are withheld on cross-site fetch/XHR regardless of method (confirmed
// live: the refresh cookie was set correctly but never sent back on POST /api/auth/refresh until
// this was fixed). Matching schemes restores same-site status without loosening the cookie
// policy itself (SameSite stays Lax, exactly as specified) -- see the root README's
// "Known local-dev friction points" section.
export default defineConfig({
  // basicSsl() configures server.https itself (with its self-signed cert) -- an explicit
  // `https: true` here is redundant and, on current Vite types, a type error (server.https
  // wants `false | ServerOptions`, not a bare boolean).
  plugins: [react(), tailwindcss(), basicSsl()],
  server: {
    // Both backends' CORS allow-lists (and .NET's cookie-issuing redirect) hardcode
    // https://localhost:5173 -- without this, Vite silently falls back to the next free port
    // (5174, 5175, ...) if something else is already on 5173, and every cross-origin request to
    // either backend then fails with a generic "Failed to fetch" that gives no hint the actual
    // problem is just a port mismatch (this happened for real, mid-session). strictPort turns
    // that into an immediate, unambiguous startup error instead.
    strictPort: true,
  },
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
});