// SPDX-License-Identifier: Apache-2.0
/**
 * Building one language's messages: its string file, English underneath for
 * anything it lacks, and the strings the backend adds on top (role and
 * permission names, and admin overrides, which win over the files).
 *
 * Keys are dotted and start with their owner (`sane.login.title`), the same
 * keys the backend's `.po` files and the overrides table use.
 */

import { DEFAULT_LOCALE, type Language } from "./config";

export type Messages = { [key: string]: string | Messages };

/** Metadata kept in a message file (e.g. machine-translated), not a string. */
export const META_KEY = "_meta";

function isTree(value: unknown): value is Messages {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A copy of `base` with `extra` laid over it, leaf by leaf. */
export function mergeMessages(base: Messages, extra: Messages): Messages {
  const out: Messages = { ...base };
  for (const [key, value] of Object.entries(extra)) {
    if (key === META_KEY) continue;
    const current = out[key];
    if (isTree(value)) {
      out[key] = mergeMessages(isTree(current) ? current : {}, value);
    } else if (typeof value === "string" && !isTree(current)) {
      // A string never replaces a whole branch: `sane.login` stays a tree.
      out[key] = value;
    }
  }
  return out;
}

/** `{"sane.role.admin": "Admin"}` -> `{sane: {role: {admin: "Admin"}}}`. */
export function unflatten(flat: Record<string, string>): Messages {
  const out: Messages = {};
  for (const [dotted, text] of Object.entries(flat)) {
    if (typeof text !== "string") continue;
    const parts = dotted.split(".");
    if (parts.some((part) => part === "" || part === META_KEY || part === "__proto__")) continue;
    let node: Messages = out;
    let blocked = false;
    for (const part of parts.slice(0, -1)) {
      const next = node[part];
      if (typeof next === "string") {
        blocked = true; // a leaf already sits where a branch would go
        break;
      }
      if (!isTree(next)) node[part] = {};
      node = node[part] as Messages;
    }
    const leaf = parts[parts.length - 1];
    if (!blocked && !isTree(node[leaf])) node[leaf] = text;
  }
  return out;
}

/** Whether a message file says it is an unchecked machine translation. */
export function isMachineTranslated(file: Messages): boolean {
  const meta = file[META_KEY];
  return isTree(meta) && meta.machine_translated === "true";
}

/** One language's file over English, then the backend's strings over both. */
export function buildMessages(
  files: Record<Language, Messages>,
  language: Language,
  backend: Record<string, string> = {},
): Messages {
  const english = mergeMessages({}, files[DEFAULT_LOCALE]);
  const own = language === DEFAULT_LOCALE ? english : mergeMessages(english, files[language]);
  return mergeMessages(own, unflatten(backend));
}
