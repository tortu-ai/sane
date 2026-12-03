import { redirect } from "next/navigation";

/**
 * Root / — always redirects into the authenticated shell.
 *
 * `middleware.ts` intercepts first: unauthenticated traffic goes to /login,
 * authenticated traffic continues here and we forward to /dashboard.
 */
export default function Home() {
  redirect("/dashboard");
}
