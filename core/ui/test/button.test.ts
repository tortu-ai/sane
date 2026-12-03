import { describe, expect, it } from "vitest";
import { buttonVariants } from "../src/components/ui/button-variants.js";
import type { VariantProps } from "class-variance-authority";

type ButtonProps = VariantProps<typeof buttonVariants>;

/**
 * Component-conformance test for sane-core's Button primitive.
 *
 * sane-core's Button is a shadcn/@base-ui primitive: six variants, eight
 * sizes, driven by the OKLCH shadcn tokens (--primary, --destructive, …),
 * not the opt-in brand theme tokens. This file asserts that shipped
 * contract: it fails at CI time if a variant/size is renamed, dropped, or
 * restyled away from its shadcn token, or if the default pairing flips.
 *
 * Enumeration is behavioral (each documented variant/size must resolve to its
 * signature class) rather than reflective, because cva's `.config` metadata is
 * not part of its public runtime API and is absent in the pinned cva 0.7.x.
 * When a future cva does expose `.config`,
 * the guarded blocks below additionally assert "exactly these keys, no extras".
 */

// Each variant → a class fragment unique to that variant's shadcn recipe.
const VARIANT_SIGNATURE: Record<NonNullable<ButtonProps["variant"]>, string> = {
  default: "bg-primary",
  secondary: "bg-secondary",
  outline: "bg-background",
  ghost: "hover:bg-muted",
  destructive: "text-destructive",
  link: "underline-offset-4",
};

// Each size → a class fragment unique to that size (height for text sizes,
// square size-* for icon sizes).
const SIZE_SIGNATURE: Record<NonNullable<ButtonProps["size"]>, string> = {
  default: "h-8",
  xs: "h-6",
  sm: "h-7",
  lg: "h-9",
  icon: "size-8",
  "icon-xs": "size-6",
  "icon-sm": "size-7",
  "icon-lg": "size-9",
};

function cvaConfig() {
  return (buttonVariants as unknown as {
    config?: { variants?: Record<string, Record<string, string>> };
  }).config;
}

describe("Button primitive — sane-core shadcn conformance", () => {
  it("resolves all six shadcn variants to their documented signatures", () => {
    const variants = Object.keys(VARIANT_SIGNATURE) as Array<NonNullable<ButtonProps["variant"]>>;
    expect(variants).toHaveLength(6);
    for (const variant of variants) {
      expect(buttonVariants({ variant })).toContain(VARIANT_SIGNATURE[variant]);
    }
    // Opportunistic stronger guard: if cva ever exposes its config, assert no
    // extra/renamed variant keys have crept in.
    const config = cvaConfig();
    if (config?.variants?.variant) {
      expect(Object.keys(config.variants.variant).sort()).toEqual(variants.slice().sort());
    }
  });

  it("resolves all eight shadcn sizes to their documented signatures", () => {
    const sizes = Object.keys(SIZE_SIGNATURE) as Array<NonNullable<ButtonProps["size"]>>;
    expect(sizes).toHaveLength(8);
    for (const size of sizes) {
      expect(buttonVariants({ size })).toContain(SIZE_SIGNATURE[size]);
    }
    const config = cvaConfig();
    if (config?.variants?.size) {
      expect(Object.keys(config.variants.size).sort()).toEqual(sizes.slice().sort());
    }
  });

  it("size classes carry the shipped heights (default 32 / sm 28 / lg 36px)", () => {
    expect(buttonVariants({ variant: "default", size: "default" })).toContain("h-8");
    expect(buttonVariants({ variant: "default", size: "sm" })).toContain("h-7");
    expect(buttonVariants({ variant: "default", size: "lg" })).toContain("h-9");
  });

  it("icon sizes are square (size-*) rather than height-only", () => {
    expect(buttonVariants({ variant: "default", size: "icon" })).toContain("size-8");
    expect(buttonVariants({ variant: "default", size: "icon-sm" })).toContain("size-7");
    expect(buttonVariants({ variant: "default", size: "icon-lg" })).toContain("size-9");
  });

  it("every variant is anchored to a shadcn semantic token", () => {
    expect(buttonVariants({ variant: "default" })).toContain("bg-primary");
    expect(buttonVariants({ variant: "default" })).toContain("text-primary-foreground");
    expect(buttonVariants({ variant: "secondary" })).toContain("bg-secondary");
    expect(buttonVariants({ variant: "destructive" })).toContain("text-destructive");
    expect(buttonVariants({ variant: "outline" })).toContain("bg-background");
    expect(buttonVariants({ variant: "link" })).toContain("text-primary");
    // ghost is fill-less: it must NOT paint a solid brand/primary background.
    expect(buttonVariants({ variant: "ghost" })).not.toContain("bg-primary");
  });

  it("every variant shares the base focus-ring + disabled affordances", () => {
    for (const variant of Object.keys(VARIANT_SIGNATURE) as Array<
      NonNullable<ButtonProps["variant"]>
    >) {
      const classes = buttonVariants({ variant });
      expect(classes).toContain("focus-visible:ring-ring/50");
      expect(classes).toContain("disabled:opacity-50");
    }
  });

  it("the default variant/size are the shadcn defaults", () => {
    // With no args, cva applies defaultVariants — assert those resolve to the
    // `default`/`default` pairing sane-core ships (guards an accidental flip).
    expect(buttonVariants()).toBe(buttonVariants({ variant: "default", size: "default" }));
  });
});
