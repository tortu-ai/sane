// SPDX-License-Identifier: Apache-2.0
/**
 * Runs in the browser before the screens' own code (Next.js 15.3+).
 *
 * Zod 4 compiles object schemas with `new Function` when it may. It finds out
 * by trying `Function("")` once, and under the screens' Content-Security-
 * Policy (no 'unsafe-eval'; see middleware.ts) that try is a CSP violation
 * the browser reports, even though Zod catches it and falls back. Telling Zod
 * up front not to compile skips the try. Parsing works the same, a little
 * slower on very large objects.
 */
import { z } from "zod";

z.config({ jitless: true });
