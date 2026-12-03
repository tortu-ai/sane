/**
 * The web app manifest for Sane's opt-in PWA shell. An app serves it from
 * `app/manifest.ts`:
 *
 *   import { saneManifest } from "@tortu-ai/sane-ui/pwa/manifest";
 *   export default function manifest() {
 *     return saneManifest({ name: "Bugout", shortName: "Bugout" });
 *   }
 *
 * Next.js serves it at /manifest.webmanifest and links it from every page.
 */
import type { MetadataRoute } from "next";

export interface SaneManifestOptions {
  /** Full app name, shown on install. */
  name: string;
  /** Name under the home-screen icon. Defaults to `name`. */
  shortName?: string;
  description?: string;
  /** Page the installed app opens. Default "/". */
  startUrl?: string;
  /** Default "standalone". */
  display?: MetadataRoute.Manifest["display"];
  /** Splash and window background. Default "#ffffff" (the light --background). */
  backgroundColor?: string;
  /** Browser UI color. Default "#ffffff". */
  themeColor?: string;
  /** App icons. Default: the app's /favicon.ico. Add 192px and 512px PNGs to be installable everywhere. */
  icons?: MetadataRoute.Manifest["icons"];
}

/** Builds the manifest with Sane's defaults. */
export function saneManifest(options: SaneManifestOptions): MetadataRoute.Manifest {
  return {
    name: options.name,
    short_name: options.shortName ?? options.name,
    description: options.description,
    start_url: options.startUrl ?? "/",
    scope: "/",
    display: options.display ?? "standalone",
    background_color: options.backgroundColor ?? "#ffffff",
    theme_color: options.themeColor ?? "#ffffff",
    icons: options.icons ?? [{ src: "/favicon.ico", sizes: "any", type: "image/x-icon" }],
  };
}
