// SPDX-License-Identifier: Apache-2.0
/**
 * Every form in the screens posts (ASVS 5.0 V14.2.1: keep sensitive data out
 * of URLs).
 *
 * The forms submit through JavaScript, but a form without `method` falls back
 * to GET whenever the script hasn't run yet (or is off, or a crawler submits
 * it), and a GET puts every field, an email address, a password, a one-time
 * code, in the URL, the server's logs and the browser's history. With
 * `method="post"` the fields travel in the request body instead.
 *
 * This reads the sources rather than rendering each form, so a new form that
 * forgets the method fails here. e2e/headers.spec.ts submits the sign-in
 * forms in a real browser without their script.
 */
import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const frontend = path.resolve(__dirname, "..");
const roots = [
  path.join(frontend, "app"),
  path.join(frontend, "components"),
  path.resolve(frontend, "..", "ui", "src"),
];

function sources(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sources(full);
    return /\.tsx$/.test(entry.name) && !/\.stories\.tsx$/.test(entry.name) ? [full] : [];
  });
}

/** Each `<form ...>` opening tag, with the file and line it starts on. */
function formTags(): { where: string; tag: string }[] {
  return roots.flatMap(sources).flatMap((file) => {
    const text = fs.readFileSync(file, "utf8");
    return [...text.matchAll(/<form\b[^>]*>/g)].map((match) => ({
      where: `${path.relative(frontend, file)}:${text.slice(0, match.index).split("\n").length}`,
      tag: match[0],
    }));
  });
}

describe("forms", () => {
  const forms = formTags();

  it("finds the sign-in forms", () => {
    const files = forms.map((form) => form.where.split(":")[0]);
    expect(files).toEqual(
      expect.arrayContaining([
        "app/login/page.tsx",
        "app/login/two-step/page.tsx",
        path.join("app", "auth", "verify", "page.tsx"),
      ]),
    );
    expect(files.filter((file) => file === "app/login/page.tsx")).toHaveLength(2);
  });

  it.each(formTags().map((form) => [form.where, form.tag]))("%s posts", (_where, tag) => {
    expect(tag).toMatch(/\smethod="post"/);
  });
});
