import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GroupSwitcherView, NO_GROUP, toGroupId } from "@/components/shell/Group_Switcher";
import { groupLabel, listMyGroups, setActiveGroup, type GroupSummary } from "@/lib/api/groups";

const HOME: GroupSummary = { id: "g-1", slug: "home", display_name: "Our home", role: "admin" };
const CREW: GroupSummary = { id: "g-2", slug: "crew", display_name: null, role: "member" };

function render(props: Partial<Parameters<typeof GroupSwitcherView>[0]> = {}): string {
  return renderToStaticMarkup(
    createElement(GroupSwitcherView, {
      groups: [HOME, CREW],
      activeGroupId: "g-2",
      onSelect: () => {},
      ...props,
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("groups API", () => {
  it("lists the caller's groups", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ active_group_id: null, groups: [HOME] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await expect(listMyGroups()).resolves.toEqual({ active_group_id: null, groups: [HOME] });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/groups$/);
    expect(init.method).toBeUndefined();
  });

  it("switches the active group with PUT /groups/active", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ active_group_id: "g-1", groups: [HOME] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await setActiveGroup("g-1");
    await setActiveGroup(null);
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toMatch(/\/api\/v1\/groups\/active$/);
    expect(calls[0][1].method).toBe("PUT");
    expect(JSON.parse(calls[0][1].body as string)).toEqual({ group_id: "g-1" });
    expect(JSON.parse(calls[1][1].body as string)).toEqual({ group_id: null });
  });

  it("labels a group by its display name, else its handle", () => {
    expect(groupLabel(HOME)).toBe("Our home");
    expect(groupLabel(CREW)).toBe("crew");
    expect(groupLabel({ ...CREW, display_name: "  " })).toBe("crew");
  });
});

describe("GroupSwitcherView", () => {
  it("renders a labelled select with every group and the active one chosen", () => {
    const html = render();
    const id = /<select id="([^"]+)"/.exec(html)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`<label for="${id}"`);
    expect(html).toContain(">Group</label>");
    expect(html).toContain('<option value="g-1">Our home</option>');
    expect(html).toContain('<option value="g-2" selected="">crew</option>');
    expect(html).toContain(`<option value="${NO_GROUP}">No group selected</option>`);
    expect(html).not.toContain('role="alert"');
  });

  it("selects 'no group' when none is active", () => {
    expect(render({ activeGroupId: null })).toContain(
      '<option value="" selected="">No group selected</option>',
    );
  });

  it("renders nothing for someone in no group", () => {
    expect(render({ groups: [] })).toBe("");
  });

  it("disables the select while saving and ties an error to it", () => {
    const html = render({ busy: true, error: "You aren't a member of that group." });
    expect(html).toContain("disabled");
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-invalid="true"');
    const errorId = /<p id="([^"]+)" role="alert"/.exec(html)?.[1];
    expect(errorId).toBeTruthy();
    expect(html).toContain(`aria-describedby="${errorId}"`);
    expect(html).toContain("You aren&#x27;t a member of that group.");
  });

  it("maps the empty choice to clearing the active group", () => {
    expect(toGroupId(NO_GROUP)).toBeNull();
    expect(toGroupId("g-1")).toBe("g-1");
  });
});
