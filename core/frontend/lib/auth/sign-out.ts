// SPDX-License-Identifier: Apache-2.0
/**
 * Sign-out flow used by the shell's "Sign out" control.
 *
 * Calls the backend logout (which deletes the server-side session and clears
 * the httpOnly cookie), then returns to /login. The user lands on /login even
 * if the logout request fails: the auth store has already dropped the cached
 * user, and middleware no longer bounces /login on a leftover cookie.
 */
export async function signOut(
  logout: () => Promise<void>,
  replace: (href: string) => void,
): Promise<void> {
  try {
    await logout();
  } catch {
    // Fall through to /login regardless.
  } finally {
    replace("/login");
  }
}
