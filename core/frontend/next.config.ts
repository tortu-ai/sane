import path from "node:path";

import type { NextConfig } from "next";
import { withSanePwa } from "@tortu-ai/sane-ui/pwa";
import { withSaneSecurityHeaders } from "@tortu-ai/sane-ui/security";
import createNextIntlPlugin from "next-intl/plugin";

// Translations: next-intl reads the locale and messages from i18n/request.ts.
const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

const nextConfig: NextConfig = {
  /**
   * Standalone output packs only the files needed at runtime — smallest
   * possible Docker image. See Dockerfile.frontend (Commit 5).
   */
  output: "standalone",

  /**
   * The pnpm workspace root (core/, where pnpm-lock.yaml sits). Standalone
   * output mirrors the tree from here, so the server lands at
   * .next/standalone/frontend/server.js and the workspace package
   * @tortu-ai/sane-ui (core/ui) is traced in with it.
   */
  outputFileTracingRoot: path.join(__dirname, ".."),

  /**
   * Proxy /api/* to the FastAPI backend during local dev so the browser can
   * send the sane_session cookie (same-origin from its point of view).
   * In production, nginx handles this routing (deploy/docker/nginx.conf).
   */
  async rewrites() {
    const backend = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

/**
 * Translations (next-intl reads the locale and messages from i18n/request.ts),
 * the opt-in PWA shell from @tortu-ai/sane-ui (manifest + service worker
 * on Serwist), which is off unless the build runs with SANE_PWA=1, and Sane's
 * security headers (no X-Powered-By; X-Frame-Options, nosniff,
 * Referrer-Policy, Permissions-Policy and the Cross-Origin-* policies on every
 * route; the per-request Content-Security-Policy is set in middleware.ts).
 * See core/ui/README.md.
 */
export default withSaneSecurityHeaders()(
  withSanePwa({ enabled: process.env.SANE_PWA === "1" })(withNextIntl(nextConfig)),
);
