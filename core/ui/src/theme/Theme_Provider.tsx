"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";
import type { ComponentProps } from "react";

/**
 * Client-component boundary around next-themes' ThemeProvider.
 *
 * next-themes' ThemeProvider uses client-only APIs (context, localStorage,
 * matchMedia) and must not be rendered directly inside a server component
 * such as the root layout — doing so breaks static prerendering entirely
 * (every route, since the root layout wraps all of them). Wrapping it here,
 * behind an explicit "use client" boundary, is the standard next-themes
 * pattern: https://github.com/pacocoursey/next-themes#with-nextjs-app-router
 */
export function ThemeProvider({
  children,
  ...props
}: ComponentProps<typeof NextThemesProvider>) {
  return <NextThemesProvider {...props}>{children}</NextThemesProvider>;
}
