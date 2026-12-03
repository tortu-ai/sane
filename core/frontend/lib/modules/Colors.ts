/**
 * Module color token generation.
 *
 * Each module defines a single OKLCH hue value. This module generates the
 * full token set (accent, neon, wash variants, card variant) from that hue.
 */

export interface ModuleColorTokens {
  accent: string;
  neon: string;
  washDark: string;
  washLight: string;
  cardDark: string;
}

/**
 * Generate a full color token set from an OKLCH hue value.
 * These values match the mockup v0.6 color system.
 */
export function generateModuleColors(hue: number): ModuleColorTokens {
  return {
    accent: `oklch(0.65 0.16 ${hue})`,
    neon: `oklch(0.85 0.2 ${hue})`,
    washDark: `oklch(0.2 0.06 ${hue})`,
    washLight: `oklch(0.92 0.06 ${hue})`,
    cardDark: `oklch(0.16 0.04 ${hue})`,
  };
}

/** Well-known module hues. */
export const MODULE_HUES: Record<string, number> = {
  quarry: 95,
  content: 250,
  ledger: 145,
} as const;

/** Pre-computed color tokens for all known modules. */
export const MODULE_COLORS: Record<string, ModuleColorTokens> = Object.fromEntries(
  Object.entries(MODULE_HUES).map(([id, hue]) => [id, generateModuleColors(hue)])
);
