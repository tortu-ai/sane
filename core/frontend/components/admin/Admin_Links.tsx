// SPDX-License-Identifier: Apache-2.0
import Link from "next/link";

import type { AdminLink } from "@/lib/admin/access";

/** The admin pages as links with what each is for (the admin home and Settings). */
export function AdminLinkList({ links }: { links: AdminLink[] }) {
  return (
    <ul className="space-y-2">
      {links.map((link) => (
        <li key={link.id}>
          <Link
            href={link.href}
            className="block rounded-md bg-surface-2 px-3 py-2.5 transition-colors hover:bg-surface-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <span className="block text-sm font-medium">{link.label}</span>
            <span className="block text-xs text-muted-foreground">{link.description}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
