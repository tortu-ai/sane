import { NextIntlClientProvider } from "next-intl";
import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createColumnHelper, useTable } from "@tanstack/react-table";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DataTable } from "@/components/admin/Data_Table";
import { adminLinks, activeGroupLabel, can, canOpen, type AdminPageId } from "@/lib/admin/access";
import { pluginNotice, waitingForRestart } from "@/lib/admin/plugins";
import { dayAfter, dayStart, expiryFromDay, formatDateTime, formatDetails } from "@/lib/admin/format";
import {
  adminTableFeatures,
  ariaSort,
  firstPage,
  toLimitOffset,
  toSortParams,
  type AdminTableFeatures,
} from "@/lib/admin/table";
import {
  deleteUser,
  getAdminAccess,
  issueServiceKey,
  listAudit,
  listGroupAudit,
  listServiceKeys,
  listPluginSwitches,
  listUsers,
  restartServer,
  revokeServiceKey,
  setPluginSwitch,
  toQuery,
  type AdminAccess,
} from "@/lib/api/admin";
import {
  approveJoinRequest,
  changeMemberRole,
  createInvite,
  declineJoinRequest,
  removeMember,
  revokeInvite,
} from "@/lib/api/groups";
import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";

type Catalog = typeof en;

/** Render `element` the way the app does, inside the translations provider. */
function render(element: ReactElement, locale = "en", messages: Catalog = en): string {
  return renderToStaticMarkup(createElement(NextIntlClientProvider, { locale, messages }, element));
}

const NOBODY: AdminAccess = {
  is_sane_admin: false,
  active_group: null,
  group_permissions: [],
  registered_permissions: [],
  roles: ["admin", "member", "viewer"],
};
const GROUP = { id: "g-1", slug: "home", display_name: "Our home", role: "admin" };
const GROUP_ADMIN: AdminAccess = {
  ...NOBODY,
  active_group: GROUP,
  group_permissions: ["audit.view", "group.view", "members.invite", "members.manage", "service_keys.manage"],
};
const MEMBER: AdminAccess = {
  ...NOBODY,
  active_group: { ...GROUP, role: "member" },
  group_permissions: ["group.view", "members.view"],
};
const ROOT: AdminAccess = { ...NOBODY, is_sane_admin: true, registered_permissions: ["group.view"] };

function stubFetch(body: unknown = {}, status = 200) {
  const fetchMock = vi.fn(
    async () => new Response(status === 204 ? null : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return () => fetchMock.mock.calls.map((c) => c as unknown as [string, RequestInit]);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("who sees which admin pages", () => {
  it("shows nothing to someone with no admin rights", () => {
    expect(adminLinks(null)).toEqual([]);
    expect(adminLinks(NOBODY)).toEqual([]);
    expect(adminLinks(MEMBER)).toEqual([]);
    expect(can(null, "audit.view")).toBe(false);
  });

  it("shows a group admin the group pages, not Users", () => {
    expect(adminLinks(GROUP_ADMIN).map((l) => l.id)).toEqual(["members", "audit", "keys"]);
    expect(canOpen(GROUP_ADMIN, "users")).toBe(false);
  });

  it("shows a super admin Users, audit and keys; members needs a group", () => {
    expect(adminLinks(ROOT).map((l) => l.id)).toEqual(["users", "audit", "keys", "plugins"]);
    const withGroup = { ...ROOT, active_group: GROUP, group_permissions: GROUP_ADMIN.group_permissions };
    expect(adminLinks(withGroup).map((l) => l.id)).toEqual(["users", "members", "audit", "keys", "plugins"]);
  });

  it("shows the plugins page to super admins only", () => {
    expect(canOpen(ROOT, "plugins")).toBe(true);
    expect(canOpen(GROUP_ADMIN, "plugins")).toBe(false);
    expect(canOpen(NOBODY, "plugins")).toBe(false);
  });

  it("names the active group", () => {
    expect(activeGroupLabel(GROUP_ADMIN)).toBe("Our home");
    expect(activeGroupLabel({ ...GROUP_ADMIN, active_group: { ...GROUP, display_name: " " } })).toBe("home");
    expect(activeGroupLabel(NOBODY)).toBeNull();
  });
});

describe("table helpers", () => {
  it("turns a TanStack page into limit and offset", () => {
    expect(toLimitOffset({ pageIndex: 2, pageSize: 25 })).toEqual({ limit: 25, offset: 50 });
    expect(firstPage()).toEqual({ pageIndex: 0, pageSize: 25 });
  });

  it("maps the first sort to the server's sort and order", () => {
    const allowed = ["email", "created_at"] as const;
    const fallback = { sort: "created_at" as const, order: "desc" as const };
    expect(toSortParams([{ id: "email", desc: false }], allowed, fallback)).toEqual({
      sort: "email",
      order: "asc",
    });
    expect(toSortParams([{ id: "password", desc: true }], allowed, fallback)).toEqual(fallback);
    expect(toSortParams([], allowed, fallback)).toEqual(fallback);
  });

  it("gives aria-sort values", () => {
    expect(ariaSort("asc")).toBe("ascending");
    expect(ariaSort("desc")).toBe("descending");
    expect(ariaSort(false)).toBe("none");
  });
});

describe("formatting", () => {
  it("builds query strings from set values only", () => {
    expect(toQuery({ a: "x", b: "", c: null, d: undefined, e: 0, f: " y " })).toBe("?a=x&e=0&f=y");
    expect(toQuery({})).toBe("");
  });

  it("turns date inputs into day bounds", () => {
    const start = dayStart("2026-12-03");
    const end = dayAfter("2026-12-03");
    expect(start).toBeDefined();
    expect(end).toBeDefined();
    expect(new Date(end!).getTime() - new Date(start!).getTime()).toBeGreaterThanOrEqual(23 * 3600e3);
    expect(dayStart("")).toBeUndefined();
    expect(dayAfter("not a day")).toBeUndefined();
    expect(expiryFromDay("")).toBeNull();
    expect(expiryFromDay("2026-12-03")).toBe(end);
  });

  it("prints details on one line and tolerates bad times", () => {
    expect(formatDetails({ role: "member", fields: ["a", "b"], n: 2, x: { y: 1 } })).toBe(
      'role: member; fields: a, b; n: 2; x: {"y":1}',
    );
    expect(formatDetails(null)).toBe("");
    expect(formatDateTime(null)).toBe("");
    expect(formatDateTime("nope")).toBe("nope");
    expect(formatDateTime("2026-12-03T10:00:00Z")).not.toBe("");
  });

  it("prints a time in the screen's locale, not the browser's", () => {
    const iso = "2026-12-03T10:00:00Z";
    expect(formatDateTime(iso, "fr")).toBe(
      new Date(iso).toLocaleString("fr", { dateStyle: "medium", timeStyle: "short" }),
    );
    expect(formatDateTime(iso, "es")).toMatch(/dic/);
    expect(formatDateTime(iso, "en")).toMatch(/Dec/);
  });
});

describe("admin API", () => {
  it("reads access and lists users with filters", async () => {
    const calls = stubFetch({ items: [], total: 0, limit: 25, offset: 0 });
    await getAdminAccess();
    await listUsers({ q: "ada", status: "deleted", sort: "email", order: "asc", limit: 25, offset: 25 });
    expect(calls()[0][0]).toMatch(/\/api\/v1\/admin\/access$/);
    expect(calls()[1][0]).toMatch(
      /\/api\/v1\/admin\/users\?q=ada&status=deleted&sort=email&order=asc&limit=25&offset=25$/,
    );
  });

  it("soft-deletes a user with DELETE", async () => {
    const calls = stubFetch({});
    await deleteUser("u/1");
    const [url, init] = calls()[0];
    expect(url).toMatch(/\/api\/v1\/admin\/users\/u%2F1$/);
    expect(init.method).toBe("DELETE");
  });

  it("reads the whole audit log or one group's", async () => {
    const calls = stubFetch({ items: [], total: 0, limit: 25, offset: 0 });
    await listAudit({ action: "user.delete", limit: 25, offset: 0, group_id: "g-1" });
    await listGroupAudit("g-1", { actor: "ada@example.com", limit: 10, offset: 0 });
    expect(calls()[0][0]).toMatch(/\/admin\/audit\?action=user\.delete&limit=25&offset=0&group_id=g-1$/);
    expect(calls()[1][0]).toMatch(/\/groups\/g-1\/audit\?actor=ada%40example\.com&limit=10&offset=0$/);
  });

  it("lists, issues and revokes app and group keys", async () => {
    const calls = stubFetch({});
    await listServiceKeys({ kind: "app" }, { limit: 25, offset: 0 });
    await issueServiceKey({ kind: "app" }, {
      app_id: "helm",
      name: "Helm",
      permissions: ["helm.sync"],
      expires_at: null,
    });
    await revokeServiceKey({ kind: "group", groupId: "g-1" }, "k-1");
    const [list, issue, revoke] = calls();
    expect(list[0]).toMatch(/\/api\/v1\/admin\/service-keys\?limit=25&offset=0$/);
    expect(issue[1].method).toBe("POST");
    expect(JSON.parse(String(issue[1].body))).toEqual({
      app_id: "helm",
      name: "Helm",
      permissions: ["helm.sync"],
      expires_at: null,
    });
    expect(revoke[0]).toMatch(/\/api\/v1\/groups\/g-1\/service-keys\/k-1\/revoke$/);
    expect(revoke[1].method).toBe("POST");
  });
});

describe("plugin switches", () => {
  it("lists plugins, switches one and restarts", async () => {
    const calls = stubFetch({});
    await listPluginSwitches();
    await setPluginSwitch("mail/x", false);
    await restartServer();
    const [list, put, restart] = calls();
    expect(list[0]).toMatch(/\/api\/v1\/admin\/plugins$/);
    expect(put[0]).toMatch(/\/api\/v1\/admin\/plugins\/mail%2Fx$/);
    expect(put[1].method).toBe("PUT");
    expect(JSON.parse(String(put[1].body))).toEqual({ on: false });
    expect(restart[0]).toMatch(/\/api\/v1\/admin\/restart$/);
    expect(restart[1].method).toBe("POST");
  });

  it("says when a switch waits for a restart", () => {
    expect(pluginNotice({ on: true, restart_required: false })).toBeNull();
    expect(pluginNotice({ on: false, restart_required: true })).toBe("offLoaded");
    expect(pluginNotice({ on: true, restart_required: true })).toBe("onNotLoaded");
    const items = [
      { id: "a", restart_required: true },
      { id: "b", restart_required: false },
    ];
    expect(waitingForRestart(items).map((p) => p.id)).toEqual(["a"]);
  });
});

describe("members API", () => {
  it("calls the groups routes", async () => {
    const calls = stubFetch({});
    await changeMemberRole("g-1", "u-1", "viewer");
    await approveJoinRequest("g-1", "u-2", "member");
    await createInvite("g-1", { email: "x@example.com", role: "member" });
    const [role, approve, invite] = calls();
    expect(role[0]).toMatch(/\/groups\/g-1\/members\/u-1$/);
    expect(role[1].method).toBe("PATCH");
    expect(approve[0]).toMatch(/\/groups\/g-1\/join-requests\/u-2\/approve$/);
    expect(JSON.parse(String(approve[1].body))).toEqual({ role: "member" });
    expect(invite[0]).toMatch(/\/groups\/g-1\/invites$/);
  });

  it("removes, revokes and declines with no body back", async () => {
    const calls = stubFetch(null, 204);
    await removeMember("g-1", "u-1");
    await revokeInvite("g-1", "i-1");
    await declineJoinRequest("g-1", "u-2");
    const [remove, revoke, decline] = calls();
    expect(remove[1].method).toBe("DELETE");
    expect(revoke[0]).toMatch(/\/groups\/g-1\/invites\/i-1$/);
    expect(decline[0]).toMatch(/\/join-requests\/u-2\/decline$/);
    expect(decline[1].method).toBe("POST");
  });
});

describe("DataTable markup", () => {
  type Row = { id: string; email: string; created_at: string };
  const helper = createColumnHelper<AdminTableFeatures, Row>();
  const columns = helper.columns([
    helper.accessor("email", { header: "Email" }),
    helper.accessor("created_at", { header: "Created", enableSorting: false }),
  ]);

  function Harness({ rows, rowCount = 42 }: { rows: Row[]; rowCount?: number }) {
    const table = useTable({
      features: adminTableFeatures,
      columns,
      data: rows,
      getRowId: (row) => row.id,
      state: { sorting: [{ id: "email", desc: true }], pagination: firstPage(10) },
      manualSorting: true,
      manualPagination: true,
      rowCount,
    });
    return createElement(DataTable<Row>, { table, caption: "Users", empty: "No users." });
  }

  it("renders a captioned table with sortable headers as buttons", () => {
    const html = render(
      createElement(Harness, { rows: [{ id: "1", email: "ada@example.com", created_at: "x" }] }),
    );
    expect(html).toContain("<caption");
    expect(html).toContain(">Users</caption>");
    expect(html).toMatch(/<th[^>]*scope="col"[^>]*aria-sort="descending"[^>]*><button type="button"/);
    // An unsortable column has no aria-sort and no button.
    expect(html).toMatch(/<th[^>]*scope="col"[^>]*>Created<\/th>/);
    expect(html).toContain("ada@example.com");
    expect(html).toContain("Page 1 of 5 (42 rows)");
    expect(html).toContain("Rows per page");
    // A wide table scrolls; its container is a named region keyboard users can focus.
    expect(html).toMatch(/<div[^>]*role="region"[^>]*aria-label="Users"[^>]*tabindex="0"/i);
  });

  it("says so when there are no rows", () => {
    const html = render(createElement(Harness, { rows: [], rowCount: 0 }));
    expect(html).toContain("No users.");
    expect(html).toContain("No rows");
  });

  it("speaks the screen's language", () => {
    const row = [{ id: "1", email: "ada@example.com", created_at: "x" }];
    const spanish = render(createElement(Harness, { rows: row }), "es", es as unknown as Catalog);
    expect(spanish).toContain("Página 1 de 5 (42 filas)");
    expect(spanish).toContain("Filas por página");
    expect(spanish).toContain(">Siguiente<");
    const french = render(createElement(Harness, { rows: row, rowCount: 1 }), "fr", fr as unknown as Catalog);
    expect(french).toContain("Page 1 sur 1 (1 ligne)");
    expect(french).toContain("Lignes par page");
  });
});

/** Every string under `sane.admin`, by dotted key. */
function adminLeaves(file: unknown): Map<string, string> {
  const out = new Map<string, string>();
  const walk = (node: unknown, path: string) => {
    if (typeof node === "string") out.set(path, node);
    else if (node && typeof node === "object") {
      for (const [key, value] of Object.entries(node)) walk(value, path ? `${path}.${key}` : key);
    }
  };
  walk((file as { sane?: { admin?: unknown } }).sane?.admin, "");
  return out;
}

/** An ICU message's arguments and plural/select shape, ignoring the words. */
function icuShape(text: string): string[] {
  return [...text.matchAll(/\{\s*(\w+)\s*(?:,\s*(\w+))?|<\/?(\w+)>/g)]
    .map((m) => (m[3] ? `<${m[3]}>` : `${m[1]}${m[2] ? `,${m[2]}` : ""}`))
    .sort();
}

describe("admin strings", () => {
  const english = adminLeaves(en);

  it("exist in English, Spanish and French with the same keys", () => {
    expect(english.size).toBeGreaterThan(100);
    for (const [language, file] of [["es", es], ["fr", fr]] as const) {
      const own = adminLeaves(file);
      expect([...own.keys()].sort(), language).toEqual([...english.keys()].sort());
      for (const [key, text] of own) expect(text.trim(), `${language} ${key}`).not.toBe("");
    }
  });

  it("keep the same placeholders, plural forms and tags in every language", () => {
    for (const file of [es, fr]) {
      const own = adminLeaves(file);
      for (const [key, text] of english) expect(icuShape(own.get(key) ?? ""), key).toEqual(icuShape(text));
    }
  });

  it("name and describe every admin page and every status shown", () => {
    const pages: AdminPageId[] = ["users", "members", "audit", "keys"];
    const needed = [
      ...pages.flatMap((id) => [`pages.${id}.label`, `pages.${id}.description`]),
      ...["all", "active", "deleted"].map((s) => `users.statuses.${s}`),
      ...["active", "revoked", "expired"].map((s) => `keys.statuses.${s}`),
    ];
    for (const key of needed) expect(english.has(key), key).toBe(true);
    expect(adminLinks(ROOT).every((link) => english.has(`pages.${link.id}.label`))).toBe(true);
  });
});
