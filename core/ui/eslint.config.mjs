import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";
import { globalIgnores } from "eslint/config";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

// Same rule set as core/frontend (React hooks, Next's checks, typescript-eslint
// recommended) so moved components are held to the same bar.
const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    settings: {
      // No pages/ or app/ here; stop the Next plugin looking for one.
      next: { rootDir: __dirname },
    },
    rules: {
      "@next/next/no-html-link-for-pages": "off",
    },
  },
  globalIgnores(["dist/**", "node_modules/**"]),
];

export default eslintConfig;
