import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";
import { globalIgnores } from "eslint/config";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

// eslint-config-next@15.x ships legacy eslintrc-format configs (no native
// flat-config export). FlatCompat is the standard Next.js-documented bridge
// for consuming them from an ESLint 9 flat config file.
const compat = new FlatCompat({
  baseDirectory: __dirname,
});

// XSS gate (core/docs/SECURITY.md, "User HTML"). Each entry names a DOM sink
// that turns a string into markup or script. The only sanctioned way to put
// HTML on a page is components/security/SafeHtml.tsx, which takes a
// SanitizedHtml (HTML the backend ran through sanitize_html). The same rules
// live for Semgrep in .semgrep/xss.yml at the repo root.
const SAFE_HTML_HINT =
  "Render user HTML with <SafeHtml> (components/security/SafeHtml.tsx) after the backend sanitized it; see core/docs/SECURITY.md.";
const JS_URL = "/^\\s*javascript:/i";
const URL_ATTRS = "/^(href|src|action|formAction|xlinkHref)$/";

const xssSyntax = [
  {
    // react/no-danger only sees DOM elements; this also catches custom
    // components and `<Tag>` variables that pass the prop through.
    selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
    message: `dangerouslySetInnerHTML is an XSS sink. ${SAFE_HTML_HINT}`,
  },
  {
    selector: "Property[key.name='dangerouslySetInnerHTML']",
    message: `dangerouslySetInnerHTML is an XSS sink. ${SAFE_HTML_HINT}`,
  },
  {
    selector: "AssignmentExpression[left.property.name=/^(innerHTML|outerHTML)$/]",
    message: `Assigning innerHTML/outerHTML is an XSS sink. Use textContent or React. ${SAFE_HTML_HINT}`,
  },
  {
    selector: "CallExpression[callee.property.name='insertAdjacentHTML']",
    message: `insertAdjacentHTML is an XSS sink. ${SAFE_HTML_HINT}`,
  },
  {
    selector: "CallExpression[callee.object.name='document'][callee.property.name=/^(write|writeln)$/]",
    message: "document.write is an XSS sink and blocks parsing. Build DOM nodes or use React.",
  },
  {
    selector: `JSXAttribute[name.name=${URL_ATTRS}] > Literal[value=${JS_URL}]`,
    message: "javascript: URLs run script. Use an onClick handler or a real http(s) link.",
  },
  {
    selector: `JSXAttribute[name.name=${URL_ATTRS}] > JSXExpressionContainer > Literal[value=${JS_URL}]`,
    message: "javascript: URLs run script. Use an onClick handler or a real http(s) link.",
  },
  {
    selector: `JSXAttribute[name.name=${URL_ATTRS}] > JSXExpressionContainer > TemplateLiteral > TemplateElement[value.raw=${JS_URL}]`,
    message: "javascript: URLs run script. Use an onClick handler or a real http(s) link.",
  },
  {
    selector: `AssignmentExpression[left.property.name='href'] > Literal[value=${JS_URL}]`,
    message: "javascript: URLs run script. Navigate to a real http(s) URL.",
  },
];

// SanitizedHtml is a branded type. Values get the brand from a response type
// in lib/api (a field the backend typed SafeHtml); casting a string to it
// anywhere else would skip the sanitizer.
const brandCastSyntax = [
  {
    selector: "TSAsExpression > TSTypeReference.typeAnnotation[typeName.name='SanitizedHtml']",
    message:
      "Don't cast to SanitizedHtml. Type the API response field as SanitizedHtml in lib/api, where the backend sanitized it.",
  },
  {
    selector: "TSTypeAssertion > TSTypeReference.typeAnnotation[typeName.name='SanitizedHtml']",
    message:
      "Don't cast to SanitizedHtml. Type the API response field as SanitizedHtml in lib/api, where the backend sanitized it.",
  },
];

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    rules: {
      "react/no-danger": "error",
      "no-restricted-syntax": ["error", ...xssSyntax, ...brandCastSyntax],
    },
  },
  {
    // The API layer is where a response field gets the SanitizedHtml brand,
    // and tests build fixtures; both may cast. Every other XSS rule stays on.
    files: ["lib/api/**", "test/**"],
    rules: {
      "no-restricted-syntax": ["error", ...xssSyntax],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
];

export default eslintConfig;
