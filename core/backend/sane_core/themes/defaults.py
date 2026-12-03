"""Default theme token sets — neutral (light) + dark.

Token values mirror the LCH + shadcn defaults in frontend/app/globals.css
so a fresh operator with no custom themes sees exactly what the static
stylesheet would render.
"""

from __future__ import annotations

NEUTRAL_TOKENS: dict[str, str] = {
    # shadcn core (OKLCH)
    "--background": "oklch(1 0 0)",
    "--foreground": "oklch(0.145 0 0)",
    "--card": "oklch(1 0 0)",
    "--card-foreground": "oklch(0.145 0 0)",
    "--popover": "oklch(1 0 0)",
    "--popover-foreground": "oklch(0.145 0 0)",
    "--primary": "oklch(0.205 0 0)",
    "--primary-foreground": "oklch(0.985 0 0)",
    "--secondary": "oklch(0.97 0 0)",
    "--secondary-foreground": "oklch(0.205 0 0)",
    "--muted": "oklch(0.97 0 0)",
    "--muted-foreground": "oklch(0.556 0 0)",
    "--accent": "oklch(0.97 0 0)",
    "--accent-foreground": "oklch(0.205 0 0)",
    "--destructive": "oklch(0.577 0.245 27.325)",
    "--border": "oklch(0.922 0 0)",
    "--input": "oklch(0.922 0 0)",
    "--ring": "oklch(0.708 0 0)",
    "--radius": "0.625rem",
    # LCH surface hierarchy
    "--surface-0": "oklch(0.99 0.005 260)",
    "--surface-1": "oklch(0.96 0.005 260)",
    "--surface-2": "oklch(0.93 0.01 260)",
    "--surface-3": "oklch(0.90 0.015 260)",
    # LCH semantic (light)
    "--success": "oklch(0.55 0.19 145)",
    "--warning": "oklch(0.65 0.18 85)",
    "--error": "oklch(0.55 0.22 25)",
    "--info": "oklch(0.55 0.15 250)",
    # Viz palette (light)
    "--viz-1": "oklch(0.60 0.20 30)",
    "--viz-2": "oklch(0.60 0.20 75)",
    "--viz-3": "oklch(0.60 0.20 145)",
    "--viz-4": "oklch(0.60 0.20 195)",
    "--viz-5": "oklch(0.60 0.20 250)",
    "--viz-6": "oklch(0.60 0.20 290)",
    "--viz-7": "oklch(0.60 0.20 330)",
    "--viz-8": "oklch(0.60 0.20 55)",
}

DARK_TOKENS: dict[str, str] = {
    "--background": "oklch(0.145 0 0)",
    "--foreground": "oklch(0.985 0 0)",
    "--card": "oklch(0.205 0 0)",
    "--card-foreground": "oklch(0.985 0 0)",
    "--popover": "oklch(0.205 0 0)",
    "--popover-foreground": "oklch(0.985 0 0)",
    "--primary": "oklch(0.922 0 0)",
    "--primary-foreground": "oklch(0.205 0 0)",
    "--secondary": "oklch(0.269 0 0)",
    "--secondary-foreground": "oklch(0.985 0 0)",
    "--muted": "oklch(0.269 0 0)",
    "--muted-foreground": "oklch(0.708 0 0)",
    "--accent": "oklch(0.269 0 0)",
    "--accent-foreground": "oklch(0.985 0 0)",
    "--destructive": "oklch(0.704 0.191 22.216)",
    "--border": "oklch(1 0 0 / 10%)",
    "--input": "oklch(1 0 0 / 15%)",
    "--ring": "oklch(0.556 0 0)",
    "--radius": "0.625rem",
    "--surface-0": "oklch(0.15 0.01 260)",
    "--surface-1": "oklch(0.20 0.01 260)",
    "--surface-2": "oklch(0.25 0.015 260)",
    "--surface-3": "oklch(0.30 0.02 260)",
    "--success": "oklch(0.72 0.19 145)",
    "--warning": "oklch(0.80 0.18 85)",
    "--error": "oklch(0.65 0.22 25)",
    "--info": "oklch(0.70 0.15 250)",
    "--viz-1": "oklch(0.70 0.18 30)",
    "--viz-2": "oklch(0.70 0.18 75)",
    "--viz-3": "oklch(0.70 0.18 145)",
    "--viz-4": "oklch(0.70 0.18 195)",
    "--viz-5": "oklch(0.70 0.18 250)",
    "--viz-6": "oklch(0.70 0.18 290)",
    "--viz-7": "oklch(0.70 0.18 330)",
    "--viz-8": "oklch(0.70 0.18 55)",
}

DEFAULT_THEMES: list[dict] = [
    {
        "name": "neutral",
        "description": "Light neutral — system default.",
        "tokens": NEUTRAL_TOKENS,
        "is_active": True,
    },
    {
        "name": "dark",
        "description": "Dark neutral — system default.",
        "tokens": DARK_TOKENS,
        "is_active": False,
    },
]
