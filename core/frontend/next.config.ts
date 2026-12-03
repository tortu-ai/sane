import type { NextConfig } from "next";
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

export default withNextIntl(nextConfig);
