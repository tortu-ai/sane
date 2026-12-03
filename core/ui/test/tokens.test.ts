import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";

/**
 * Token-fidelity test for the opt-in brand theme catalog (styles/themes.css).
 *
 * Implemented as a static source-of-truth parse rather than a real-browser
 * getComputedStyle check: jsdom does not implement a CSS cascade/
 * selector-matching engine faithful enough to resolve
 * [data-theme][data-mode] custom-property inheritance (including the
 * color-mix() derived tokens), and a full Playwright browser harness for
 * this alone is out of proportion. This test instead asserts every one of
 * the 8 [data-theme][data-mode] blocks in styles/themes.css contains the
 * exact hex from the RATIFIED palette below for every structural token that
 * has an explicit per-theme value — catching a typo'd/rounded/transposed
 * hex at CI time without a browser dependency. A true
 * getComputedStyle/Playwright pass remains a stronger follow-on.
 */

const THEMES_CSS = readFileSync(
  path.join(__dirname, "..", "styles", "themes.css"),
  "utf-8",
);

type ThemeMode = "light" | "dark";

interface RatifiedPalette {
  canvas: string;
  surface: string;
  surfaceTint: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  brand: string;
  brandDark: string;
  accent: string;
  brandAlt: string;
  onBrand: string;
}

// The ratified per-theme palette — the single source of truth this test
// checks styles/themes.css against.
const RATIFIED: Record<string, Record<ThemeMode, RatifiedPalette>> = {
  bank: {
    light: {
      canvas: "#f7f3e8",
      surface: "#ffffff",
      surfaceTint: "#efe9d8",
      textPrimary: "#0f1f17",
      textSecondary: "#3e4a3d",
      textMuted: "#5a5548",
      brand: "#2d5a3d",
      brandDark: "#1a3d28",
      accent: "#b08d45",
      brandAlt: "#7c2d5a",
      onBrand: "#ffffff",
    },
    dark: {
      canvas: "#0d1712",
      surface: "#17241c",
      surfaceTint: "#22332a",
      textPrimary: "#f0ead8",
      textSecondary: "#c4cbb8",
      textMuted: "#a0aa98",
      brand: "#5a9670",
      brandDark: "#3d6e4e",
      accent: "#d4b569",
      brandAlt: "#c888b0",
      onBrand: "#ffffff",
    },
  },
  ascend: {
    light: {
      canvas: "#f5efe0",
      surface: "#ffffff",
      surfaceTint: "#fbf5e5",
      textPrimary: "#1f1a2a",
      textSecondary: "#4a4030",
      textMuted: "#5f553b",
      brand: "#b87317",
      brandDark: "#8a5210",
      accent: "#6a4ee3",
      brandAlt: "#1a6e6a",
      onBrand: "#ffffff",
    },
    dark: {
      canvas: "#0a0e1f",
      surface: "#14192e",
      surfaceTint: "#1f2542",
      textPrimary: "#f0eddf",
      textSecondary: "#c4c8d5",
      textMuted: "#a0a5b8",
      brand: "#ffc24d",
      brandDark: "#e89a2e",
      accent: "#8b6eff",
      brandAlt: "#4fe8c8",
      onBrand: "#0a0e1f",
    },
  },
  nomad: {
    light: {
      canvas: "#f0e4d0",
      surface: "#fbf5ea",
      surfaceTint: "#f8eedb",
      textPrimary: "#1a130a",
      textSecondary: "#3e3220",
      textMuted: "#5c4a32",
      brand: "#b8532d",
      brandDark: "#8a3818",
      accent: "#0f5f5c",
      brandAlt: "#7c4e9e",
      onBrand: "#fbf5ea",
    },
    dark: {
      canvas: "#1f1310",
      surface: "#2e1f1a",
      surfaceTint: "#3d2e28",
      textPrimary: "#f0e4d0",
      textSecondary: "#d8c8b8",
      textMuted: "#c4b0a0",
      brand: "#e27443",
      brandDark: "#b8532d",
      accent: "#3aa6a2",
      brandAlt: "#b8a0de",
      onBrand: "#1f1310",
    },
  },
  anchor: {
    light: {
      canvas: "#f0ebe0",
      surface: "#ffffff",
      surfaceTint: "#f5f1e6",
      textPrimary: "#0a0908",
      textSecondary: "#2e2820",
      textMuted: "#4a4235",
      brand: "#3d3d3a",
      brandDark: "#1a1815",
      accent: "#c97c1e",
      brandAlt: "#0f4a5c",
      onBrand: "#f5f1e6",
    },
    dark: {
      canvas: "#0f0e0c",
      surface: "#1f1d1a",
      surfaceTint: "#2e2a24",
      textPrimary: "#f0ead8",
      textSecondary: "#d0c4a8",
      textMuted: "#b0a48a",
      brand: "#b8b0a0",
      brandDark: "#8a8272",
      accent: "#e5b569",
      brandAlt: "#5ac0d8",
      onBrand: "#1f1d1a",
    },
  },
};

/** Extracts the CSS block body for a given selector (first match). */
function extractBlock(css: string, selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const re = new RegExp(`${escaped}\\s*\\{([^}]*)\\}`, "s");
  const match = css.match(re);
  if (!match) throw new Error(`Selector not found in themes.css: ${selector}`);
  return match[1];
}

function tokenValue(block: string, token: string): string {
  const re = new RegExp(`--${token}:\\s*([^;]+);`);
  const match = block.match(re);
  if (!match) throw new Error(`Token --${token} not found in block`);
  return match[1].trim().toLowerCase();
}

const THEME_IDS = Object.keys(RATIFIED) as Array<keyof typeof RATIFIED>;
const MODES: ThemeMode[] = ["light", "dark"];

describe("styles/themes.css — SC-001 structural token hex fidelity", () => {
  for (const themeId of THEME_IDS) {
    for (const mode of MODES) {
      it(`${themeId} ${mode} matches the ratified palette exactly`, () => {
        const selector =
          mode === "light" ? `[data-theme="${themeId}"]` : `[data-theme="${themeId}"][data-mode="dark"]`;
        const block = extractBlock(THEMES_CSS, selector);
        const expected = RATIFIED[themeId][mode];

        expect(tokenValue(block, "canvas")).toBe(expected.canvas);
        expect(tokenValue(block, "surface")).toBe(expected.surface);
        expect(tokenValue(block, "surface-tint")).toBe(expected.surfaceTint);
        expect(tokenValue(block, "text-primary")).toBe(expected.textPrimary);
        expect(tokenValue(block, "text-secondary")).toBe(expected.textSecondary);
        expect(tokenValue(block, "text-muted")).toBe(expected.textMuted);
        expect(tokenValue(block, "brand")).toBe(expected.brand);
        expect(tokenValue(block, "brand-dark")).toBe(expected.brandDark);
        expect(tokenValue(block, "accent")).toBe(expected.accent);
        expect(tokenValue(block, "brand-alt")).toBe(expected.brandAlt);
        expect(tokenValue(block, "on-brand")).toBe(expected.onBrand);
      });
    }
  }
});
