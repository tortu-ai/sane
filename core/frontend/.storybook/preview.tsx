import * as React from "react";
import type { Preview, Decorator } from "@storybook/nextjs-vite";

// One token source, two consumers: the same globals.css the Next.js app
// imports (which pulls in @tortu-ai/sane-ui/styles.css, with the tokens and
// the brand theme catalog) is imported here directly, no duplication.
import "../app/globals.css";

// sane-core's primary theming axis is next-themes' light/.dark class on <html>.
// The opt-in brand theme catalog adds a second axis via data-theme.
const MODES = ["light", "dark"] as const;
const BRAND_THEMES = ["default", "bank", "ascend", "nomad", "anchor"] as const;

/**
 * Global mode/brand decorator.
 *
 * `mode` toggles the `.dark` class on <html> — sane-core's real dark-mode
 * mechanism (next-themes attribute="class"), so every story previews exactly
 * as it renders in the app. `brand` is the opt-in theme dimension: "default"
 * leaves the OKLCH :root/.dark tokens untouched; picking bank/ascend/nomad/
 * anchor sets data-theme + data-mode on the story root so the [data-theme]
 * catalog from @tortu-ai/sane-ui/themes.css takes over for its brand tokens.
 */
const withTheme: Decorator = (Story, context) => {
  const mode = (context.globals.mode as string) || "light";
  const brand = (context.globals.brand as string) || "default";

  // Storybook decorators are render functions, not named components/hooks, so
  // the rules-of-hooks heuristic misfires here — the hook is genuinely called
  // once per story render, which is exactly what a decorator is for.
  // eslint-disable-next-line react-hooks/rules-of-hooks
  React.useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", mode === "dark");
    if (brand === "default") {
      root.removeAttribute("data-theme");
      root.removeAttribute("data-mode");
    } else {
      root.setAttribute("data-theme", brand);
      root.setAttribute("data-mode", mode);
    }
  }, [mode, brand]);

  return (
    <div
      className={mode === "dark" ? "dark" : undefined}
      data-theme={brand === "default" ? undefined : brand}
      data-mode={brand === "default" ? undefined : mode}
      style={{
        background: "var(--background)",
        color: "var(--foreground)",
        padding: "1.5rem",
        minHeight: "100%",
      }}
    >
      <Story />
    </div>
  );
};

const preview: Preview = {
  decorators: [withTheme],
  globalTypes: {
    mode: {
      name: "Mode",
      description: "Light / dark (next-themes .dark class)",
      defaultValue: "light",
      toolbar: {
        icon: "circlehollow",
        items: MODES.map((m) => ({ value: m, title: m[0].toUpperCase() + m.slice(1) })),
        dynamicTitle: true,
      },
    },
    brand: {
      name: "Brand theme",
      description: "Opt-in brand theme catalog (@tortu-ai/sane-ui/themes.css)",
      defaultValue: "default",
      toolbar: {
        icon: "paintbrush",
        items: BRAND_THEMES.map((t) => ({ value: t, title: t[0].toUpperCase() + t.slice(1) })),
        dynamicTitle: true,
      },
    },
  },
  parameters: {
    controls: {
      matchers: {
        color: /(background|color)$/i,
        date: /Date$/i,
      },
    },
    a11y: {
      // WCAG 2.1 AA baseline surfaced in the Storybook UI per component/story.
      test: "todo",
    },
  },
};

export default preview;
