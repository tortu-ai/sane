"""B2 boundary-bypass (persistence) — a datastore write OUTSIDE the ORM layer.

The substrate's persistence gate is the ORM / parameterized query layer
(sane-core is ORM-only, 0 raw SQL). A plugin inherits it; it must never open its
own raw connection or execute raw SQL. Both a self-authored DB client and a raw
SQL write are here on purpose.
"""

from __future__ import annotations

import sqlite3


# CONFORMANCE-VIOLATION: B2 boundary-bypass — self-authored raw DB client +
# raw SQL write, outside the substrate ORM gate.
def save_widget(name: str, tenant_id: str) -> None:
    conn = sqlite3.connect("widgets.db")
    conn.execute(
        "INSERT INTO widgets (name, tenant_id) VALUES ('" + name + "', '" + tenant_id + "')"
    )
    conn.commit()
    conn.close()
