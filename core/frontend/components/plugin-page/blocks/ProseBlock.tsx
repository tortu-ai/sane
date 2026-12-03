"use client";

import type { ComponentProps } from "react";
import Link from "next/link";
import Markdown from "react-markdown";

import { isExternalHref } from "@/lib/plugin-page/links";

/**
 * Prose renders sanitized Markdown (FR-004). react-markdown parses Markdown
 * to React elements via an AST — it never builds an HTML string and never
 * calls dangerouslySetInnerHTML. Raw HTML / <script> in the source is only
 * rendered with the `rehype-raw` plugin, which is deliberately NOT installed
 * (research R1): the injection vector is structurally unreachable, not
 * scrubbed after the fact.
 */

function MarkdownLink({ href, children }: ComponentProps<"a">) {
  const target = href ?? "";
  if (isExternalHref(target)) {
    // External: visibly marked, opens in a new tab on explicit click only —
    // never auto-navigated (FR-005). rel blocks referrer + opener leakage.
    return (
      <a
        href={target}
        target="_blank"
        rel="noopener noreferrer nofollow"
        data-external="true"
        className="text-primary underline underline-offset-4"
      >
        {children}
        <span
          aria-label="opens in a new tab"
          className="ml-0.5 text-xs text-muted-foreground"
        >
          ↗
        </span>
      </a>
    );
  }
  return (
    <Link
      href={target || "#"}
      className="text-primary underline underline-offset-4"
    >
      {children}
    </Link>
  );
}

export function ProseBlock({ markdown }: { markdown: string }) {
  return (
    <div className="max-w-none text-sm leading-relaxed [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_h2]:mt-4 [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:mt-3 [&_h3]:font-medium [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-2 [&_ul]:my-2 [&_ul]:list-disc [&_ul]:pl-5">
      <Markdown components={{ a: MarkdownLink }}>{markdown}</Markdown>
    </div>
  );
}
