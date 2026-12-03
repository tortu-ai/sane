import path from "node:path";
import { fileURLToPath } from "node:url";

import { ESLint } from "eslint";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeAll, describe, expect, it } from "vitest";

import { SafeHtml } from "@/components/security/SafeHtml";
import type { SanitizedHtml } from "@/lib/security/sanitized-html";

/**
 * The XSS gate in eslint.config.mjs: every DOM sink that turns a string into
 * markup or script is a lint error, outside the one SafeHtml component.
 * These tests lint small snippets with the real config, so a config change
 * that drops a rule fails here.
 */

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

let eslint: ESLint;

beforeAll(() => {
  eslint = new ESLint({ cwd: root });
});

async function xssErrors(code: string, file = "components/xss-fixture.tsx") {
  const [result] = await eslint.lintText(code, { filePath: path.join(root, file) });
  return result.messages
    .filter((m) => m.ruleId === "react/no-danger" || m.ruleId === "no-restricted-syntax")
    .map((m) => m.ruleId);
}

describe("XSS lint gate", () => {
  it.each([
    [
      "dangerouslySetInnerHTML prop",
      `export const A = ({ h }: { h: string }) => <div dangerouslySetInnerHTML={{ __html: h }} />;`,
    ],
    [
      "dangerouslySetInnerHTML on a component",
      `const Box = (p: object) => <div {...p} />;\nexport const A = ({ h }: { h: string }) => <Box dangerouslySetInnerHTML={{ __html: h }} />;`,
    ],
    [
      "dangerouslySetInnerHTML in a props object",
      `export const p = { dangerouslySetInnerHTML: { __html: "x" } };`,
    ],
    ["innerHTML assignment", `export function f(el: HTMLElement, s: string) { el.innerHTML = s; }`],
    ["innerHTML +=", `export function f(el: HTMLElement, s: string) { el.innerHTML += s; }`],
    ["outerHTML assignment", `export function f(el: HTMLElement, s: string) { el.outerHTML = s; }`],
    [
      "insertAdjacentHTML",
      `export function f(el: HTMLElement, s: string) { el.insertAdjacentHTML("beforeend", s); }`,
    ],
    ["document.write", `export function f(s: string) { document.write(s); }`],
    ["document.writeln", `export function f(s: string) { document.writeln(s); }`],
    ["javascript: href", `export const A = () => <a href="javascript:alert(1)">x</a>;`],
    ["JavaScript: href, mixed case", `export const A = () => <a href=" JavaScript:alert(1)">x</a>;`],
    ["javascript: href in braces", `export const A = () => <a href={"javascript:void(0)"}>x</a>;`],
    ["javascript: href template", "export const A = () => <a href={`javascript:${'x'}`}>x</a>;"],
    ["javascript: on location.href", `export function f() { location.href = "javascript:alert(1)"; }`],
    [
      "cast to SanitizedHtml",
      `import type { SanitizedHtml } from "@/lib/security/sanitized-html";\nexport const h = "<b>x</b>" as SanitizedHtml;`,
    ],
  ])("rejects %s", async (_name, code) => {
    expect(await xssErrors(code)).not.toHaveLength(0);
  });

  it.each([
    ["textContent", `export function f(el: HTMLElement, s: string) { el.textContent = s; }`],
    ["reading innerHTML", `export function f(el: HTMLElement) { return el.innerHTML.length; }`],
    ["https href", `export const A = () => <a href="https://example.com">x</a>;`],
    ["app-relative href", `export const A = () => <a href="/settings">x</a>;`],
  ])("allows %s", async (_name, code) => {
    expect(await xssErrors(code)).toEqual([]);
  });

  it("lets lib/api brand a response field but still blocks sinks there", async () => {
    const cast = `import type { SanitizedHtml } from "@/lib/security/sanitized-html";\nexport const h = "x" as SanitizedHtml;`;
    expect(await xssErrors(cast, "lib/api/fixture.ts")).toEqual([]);
    const sink = `export function f(el: HTMLElement, s: string) { el.innerHTML = s; }`;
    expect(await xssErrors(sink, "lib/api/fixture.ts")).not.toHaveLength(0);
  });

  it("passes the SafeHtml component itself", async () => {
    const file = path.join(root, "components/security/SafeHtml.tsx");
    const [result] = await eslint.lintFiles([file]);
    expect(result.messages).toEqual([]);
  });
});

describe("SafeHtml", () => {
  const html = "<p>Hello <strong>there</strong></p>" as SanitizedHtml;

  it("renders the sanitized HTML inside a div by default", () => {
    expect(renderToStaticMarkup(createElement(SafeHtml, { html }))).toBe(
      "<div><p>Hello <strong>there</strong></p></div>",
    );
  });

  it("takes a wrapper tag and class", () => {
    expect(
      renderToStaticMarkup(createElement(SafeHtml, { html, as: "section", className: "prose" })),
    ).toBe('<section class="prose"><p>Hello <strong>there</strong></p></section>');
  });

  it("renders nothing for a non-string", () => {
    const bad = { toString: () => "<script>x</script>" } as unknown as SanitizedHtml;
    expect(renderToStaticMarkup(createElement(SafeHtml, { html: bad }))).toBe("");
  });
});
