// SPDX-License-Identifier: Apache-2.0
/**
 * The one TanStack Table feature set the admin tables share.
 *
 * Sorting and paging are registered with their client row models. A table
 * whose rows come a page at a time from the server (users, audit, keys) sets
 * `manualSorting` / `manualPagination` and passes `rowCount`; a table that
 * holds every row (members, invites, join requests) lets the client sort and
 * slice. Kept at module scope so the table never sees a new features object.
 *
 * Every admin table passes `sortDescFirst: false`. Without it TanStack picks a
 * column's first direction from its first rows (text: ascending, anything
 * else: descending), so a header clicked before the rows load sorted
 * descending, and the same click sorted ascending a moment later.
 */
import {
  createPaginatedRowModel,
  createSortedRowModel,
  rowPaginationFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  sortFn_datetime,
  sortFn_text,
  tableFeatures,
  type PaginationState,
  type SortingState,
} from "@tanstack/react-table";

export const adminTableFeatures = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
    datetime: sortFn_datetime,
    text: sortFn_text,
  },
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
});

export type AdminTableFeatures = typeof adminTableFeatures;

export const PAGE_SIZES = [10, 25, 50, 100] as const;
export const DEFAULT_PAGE_SIZE = 25;

export const firstPage = (pageSize: number = DEFAULT_PAGE_SIZE): PaginationState => ({
  pageIndex: 0,
  pageSize,
});

/** The server's `limit` and `offset` for a TanStack page. */
export function toLimitOffset(page: PaginationState): { limit: number; offset: number } {
  return { limit: page.pageSize, offset: page.pageIndex * page.pageSize };
}

/** The first sort as the server's `sort` and `order`, or the fallback. */
export function toSortParams<T extends string>(
  sorting: SortingState,
  allowed: readonly T[],
  fallback: { sort: T; order: "asc" | "desc" },
): { sort: T; order: "asc" | "desc" } {
  const first = sorting[0];
  if (!first || !(allowed as readonly string[]).includes(first.id)) return fallback;
  return { sort: first.id as T, order: first.desc ? "desc" : "asc" };
}

/** The `aria-sort` value for a column's sort state. */
export function ariaSort(sorted: false | "asc" | "desc"): "ascending" | "descending" | "none" {
  if (sorted === "asc") return "ascending";
  if (sorted === "desc") return "descending";
  return "none";
}
