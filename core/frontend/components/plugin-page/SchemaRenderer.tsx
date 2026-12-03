"use client";

import Link from "next/link";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { buttonVariants } from "@tortu-ai/sane-ui/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { cn } from "@tortu-ai/sane-ui/utils";
import type {
  ButtonBlock,
  PageBlock,
  PageSchema,
} from "@/lib/api/page-view";
import { isExternalHref, isInternalRoute } from "@/lib/plugin-page/links";

import { ProseBlock } from "./blocks/ProseBlock";

// Maturity → visual language (ADR_S0004 §3, feature 006 T015). PLANNED renders
// muted so it is never mistaken for a live capability.
const MATURITY: Record<
  string,
  { label: string; variant: "default" | "secondary" | "outline"; className?: string }
> = {
  real: { label: "Live", variant: "default" },
  stub: { label: "Stub", variant: "secondary" },
  planned: {
    label: "Planned",
    variant: "outline",
    className: "text-muted-foreground",
  },
};

const CALLOUT_TONE: Record<string, string> = {
  info: "border-l-4 border-l-primary bg-muted/40",
  success: "border-l-4 border-l-success bg-success/5",
  warn: "border-l-4 border-l-warning bg-warning/5",
  error: "border-l-4 border-l-destructive bg-destructive/5",
};

/** Visible, non-fatal placeholder for an unknown/undeliverable block (FR-006). */
function UnknownBlock({ label }: { label: string }) {
  return (
    <div
      role="note"
      data-slot="unknown-block"
      className="rounded-md border border-dashed border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground"
    >
      Unsupported content ({label}) — this block could not be rendered.
    </div>
  );
}

function PluginButton({ button }: { button: ButtonBlock }) {
  const external = button.external || isExternalHref(button.href);
  const className = cn(buttonVariants({ variant: "outline", size: "sm" }));
  if (external) {
    return (
      <a
        href={button.href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        data-external="true"
        className={className}
      >
        {button.label}
        <span aria-label="opens in a new tab" className="ml-1 text-xs">
          ↗
        </span>
      </a>
    );
  }
  return (
    <Link href={button.href} className={className}>
      {button.label}
    </Link>
  );
}


function BlockView({ block }: { block: PageBlock }) {
  switch (block.type) {
    case "section":
      return (
        <section className="space-y-4">
          <BlockList blocks={block.blocks} />
        </section>
      );

    case "heading": {
      const level = Math.min(Math.max(block.level, 1), 6);
      const Tag = `h${level}` as "h1" | "h2" | "h3" | "h4" | "h5" | "h6";
      return (
        <Tag
          className={cn(
            "font-semibold tracking-tight",
            level <= 1 ? "text-2xl" : level === 2 ? "text-xl" : "text-lg",
          )}
        >
          {block.text}
        </Tag>
      );
    }

    case "prose":
      return <ProseBlock markdown={block.markdown} />;

    case "status_badge": {
      const m = MATURITY[block.maturity] ?? {
        label: block.maturity || "Unknown",
        variant: "outline" as const,
        className: "text-muted-foreground",
      };
      return (
        <Badge variant={m.variant} className={m.className}>
          {m.label}
        </Badge>
      );
    }

    case "button":
      return <PluginButton button={block} />;

    case "button_row":
      return (
        <div className="flex flex-wrap gap-2">
          {block.buttons.map((b, i) => (
            <PluginButton key={i} button={b} />
          ))}
        </div>
      );

    case "image":
      return (
        // Plugin-supplied arbitrary URL — next/image needs configured remote
        // patterns, so a plain <img> is correct here.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={block.src}
          alt={block.alt}
          className="max-w-full rounded-md border border-border"
        />
      );

    case "list": {
      const Tag = block.ordered ? "ol" : "ul";
      return (
        <Tag
          className={cn(
            "my-2 pl-5 text-sm",
            block.ordered ? "list-decimal" : "list-disc",
          )}
        >
          {block.items.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </Tag>
      );
    }

    case "divider":
      return <hr className="border-border" />;

    case "callout":
      return (
        <div
          className={cn(
            "space-y-2 rounded-md px-4 py-3",
            CALLOUT_TONE[block.tone] ?? CALLOUT_TONE.info,
          )}
        >
          <BlockList blocks={block.blocks} />
        </div>
      );

    case "card":
      return (
        <Card>
          {block.title ? (
            <CardHeader>
              <CardTitle>{block.title}</CardTitle>
            </CardHeader>
          ) : null}
          <CardContent className="space-y-4">
            <BlockList blocks={block.blocks} />
          </CardContent>
        </Card>
      );

    case "grid":
      return (
        <div
          className="grid gap-4"
          style={{
            gridTemplateColumns: `repeat(${Math.max(1, block.columns)}, minmax(0, 1fr))`,
          }}
        >
          <BlockList blocks={block.blocks} />
        </div>
      );

    case "embed_route": {
      // A well-formed internal substrate route renders as an in-app link
      // (v1 — no literal iframe/inline mount). A non-internal target degrades
      // like an unknown block (FR-006 / T019).
      if (!isInternalRoute(block.route)) {
        return <UnknownBlock label={`embed_route ${block.route}`} />;
      }
      return (
        <Link
          href={block.route}
          className={cn(buttonVariants({ variant: "ghost", size: "sm" }))}
        >
          Open {block.route}
        </Link>
      );
    }

    default:
      // Unknown block type — visible placeholder, never a blank screen or a
      // thrown error (FR-006). The exhaustive switch above makes this the
      // only path for a server-sent type outside the v1 vocabulary.
      return (
        <UnknownBlock
          label={(block as { type?: string }).type ?? "unknown"}
        />
      );
  }
}

function BlockList({ blocks }: { blocks: PageBlock[] }) {
  return (
    <>
      {blocks.map((block, i) => (
        <BlockView key={i} block={block} />
      ))}
    </>
  );
}

/**
 * Turns a server-driven PageSchema into React output using only
 * substrate-owned components — the property that keeps plugin code out of the
 * browser (ADR_S0016 §5). An unknown block degrades to a visible placeholder;
 * the rest of the page still renders.
 */
export function SchemaRenderer({ schema }: { schema: PageSchema }) {
  return (
    <div className="space-y-6" data-slot="schema-renderer">
      <h1 className="text-3xl font-semibold tracking-tight">{schema.title}</h1>
      <div className="space-y-4">
        <BlockList blocks={schema.blocks} />
      </div>
    </div>
  );
}
