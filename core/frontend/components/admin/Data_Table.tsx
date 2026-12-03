// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { ArrowDownIcon, ArrowUpIcon, ArrowUpDownIcon } from "lucide-react";
import { FlexRender, type ReactTable, type RowData } from "@tanstack/react-table";

import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@tortu-ai/sane-ui/ui/table";

import { ariaSort, PAGE_SIZES, type AdminTableFeatures } from "@/lib/admin/table";

export interface DataTableProps<TData extends RowData> {
  table: ReactTable<AdminTableFeatures, TData>;
  /** Names the table for screen readers (and on paper). */
  caption: string;
  /** Shown in place of rows when there are none. */
  empty: string;
  loading?: boolean;
  /** Hides the paging controls (short lists). */
  hidePaging?: boolean;
}

/**
 * Renders an admin table: real table markup, sortable headers as buttons
 * inside `th[aria-sort]`, and paging controls (Previous / Next, page size)
 * that stay off the printout.
 */
export function DataTable<TData extends RowData>({
  table,
  caption,
  empty,
  loading = false,
  hidePaging = false,
}: DataTableProps<TData>) {
  const t = useTranslations("sane");
  const sizeId = useId();
  const statusId = useId();
  const rows = table.getRowModel().rows;
  const columnCount = table.getAllLeafColumns().length;
  const { pageIndex, pageSize } = table.state.pagination;
  const pageCount = Math.max(table.getPageCount(), 1);
  const rowCount = table.getRowCount();

  return (
    <div className="admin-table">
      <Table
        scrollLabel={caption}
        aria-busy={loading || undefined}
        aria-describedby={hidePaging ? undefined : statusId}
      >
        <TableCaption className="sr-only print:not-sr-only print:mb-2 print:text-left print:text-sm">
          {caption}
        </TableCaption>
        <TableHeader>
          {table.getHeaderGroups().map((group) => (
            <TableRow key={group.id} className="hover:bg-transparent">
              {group.headers.map((header) => {
                const column = header.column;
                const canSort = column.getCanSort();
                const sorted = column.getIsSorted();
                return (
                  <TableHead
                    key={header.id}
                    scope="col"
                    aria-sort={canSort ? ariaSort(sorted) : undefined}
                    className="text-xs"
                  >
                    {header.isPlaceholder ? null : canSort ? (
                      <button
                        type="button"
                        onClick={column.getToggleSortingHandler()}
                        className="-mx-1 inline-flex items-center gap-1 rounded px-1 py-0.5 font-medium hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring"
                      >
                        <FlexRender header={header} />
                        {sorted === "asc" ? (
                          <ArrowUpIcon className="size-3.5 print:hidden" aria-hidden="true" />
                        ) : sorted === "desc" ? (
                          <ArrowDownIcon className="size-3.5 print:hidden" aria-hidden="true" />
                        ) : (
                          <ArrowUpDownIcon
                            className="size-3.5 text-muted-foreground print:hidden"
                            aria-hidden="true"
                          />
                        )}
                      </button>
                    ) : (
                      <FlexRender header={header} />
                    )}
                  </TableHead>
                );
              })}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {rows.length === 0 ? (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={columnCount} className="py-6 text-center text-xs text-muted-foreground">
                {loading ? t("common.loading") : empty}
              </TableCell>
            </TableRow>
          ) : (
            rows.map((row) => (
              <TableRow key={row.id}>
                {row.getAllCells().map((cell) => (
                  <TableCell key={cell.id} className="text-xs">
                    <FlexRender cell={cell} />
                  </TableCell>
                ))}
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>

      {hidePaging ? null : (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs print:hidden">
          <p id={statusId} aria-live="polite" className="text-muted-foreground">
            {rowCount === 0
              ? t("admin.table.noRows")
              : t("admin.table.status", { page: pageIndex + 1, pages: pageCount, rows: rowCount })}
          </p>
          <span className="flex-1" />
          <label htmlFor={sizeId} className="text-muted-foreground">
            {t("admin.table.rowsPerPage")}
          </label>
          <select
            id={sizeId}
            value={pageSize}
            onChange={(e) => table.setPageSize(Number(e.target.value))}
            className="rounded-md border border-input bg-background px-2 py-1 text-xs text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
          <Button
            variant="outline"
            size="sm"
            onClick={() => table.previousPage()}
            disabled={!table.getCanPreviousPage()}
          >
            {t("admin.table.previous")}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => table.nextPage()}
            disabled={!table.getCanNextPage()}
          >
            {t("admin.table.next")}
          </Button>
        </div>
      )}
    </div>
  );
}
