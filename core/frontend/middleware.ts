/**
 * Auth guard — redirects unauthenticated requests to /login.
 *
 * Next.js 15 uses the `middleware` file convention (Next 16 later renamed
 * this to `proxy.ts` with a `proxy` export; pinning to the 15.x line means
 * using the original `middleware.ts` / `middleware` export). The API surface
 * is identical either way — only the file/export name differs.
 *
 * The Edge runtime can't call the DB, so this only checks for the presence
 * of the `sane_session` cookie. Full session validity is re-checked by the
 * backend on the first authenticated API call after hydration.
 *
 * Because cookie presence says nothing about validity, this guard never
 * sends a visitor away from /login: a stale cookie would otherwise bounce
 * /login -> /dashboard -> (401) -> /login forever. The login page asks the
 * backend itself and forwards an already-signed-in user to /dashboard.
 *
 * It also sets the security headers on every page (saneSecurity from
 * @tortu-ai/sane-ui/security): a fresh nonce per request, the
 * Content-Security-Policy built around it, and the fixed headers. Next reads
 * the nonce from the request's policy and stamps it on its own scripts;
 * app/layout.tsx reads it from `x-nonce` for next-themes' script. Static
 * files skip middleware and get the fixed headers from next.config.ts.
 */

import { NextResponse, type NextRequest } from "next/server";
import { saneSecurity } from "@tortu-ai/sane-ui/security";

import { consoleSecurityOptions } from "@/lib/security/headers";

const SESSION_COOKIE = "sane_session";

// Routes reachable while logged out. The magic-link flow lands an
// unauthenticated visitor on /auth/verify (from the emailed link) and
// /auth/check-email (after requesting a link), so both must stay public
// alongside /login — otherwise the P2 magic-link story is unreachable in
// the browser (the person clicking the link is logged out by definition).
const PUBLIC_PATHS = ["/login", "/auth/check-email", "/auth/verify"];

function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some(
    (base) => pathname === base || pathname.startsWith(`${base}/`),
  );
}

export function middleware(request: NextRequest) {
  const security = saneSecurity(request.headers, consoleSecurityOptions());
  const hasSession = Boolean(request.cookies.get(SESSION_COOKIE)?.value);

  const url = request.nextUrl.clone();

  // Unauthenticated + trying to hit a protected (non-public) route → /login.
  if (!hasSession && !isPublicPath(url.pathname)) {
    url.pathname = "/login";
    return security.apply(NextResponse.redirect(url));
  }

  return security.apply(NextResponse.next({ request: { headers: security.requestHeaders } }));
}

/**
 * Match everything except:
 *   - API routes (proxied to backend directly)
 *   - Next.js internals (_next/static, _next/image)
 *   - favicon + public files
 *   - the register endpoint (if we ever ship one — currently register happens
 *     inside /login's dual-mode form)
 */
export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)).*)"],
};
