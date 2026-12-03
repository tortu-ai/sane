# SPDX-License-Identifier: Apache-2.0
"""HTTP routes, mounted by the plugin host at ``/api/v1/plugins/costs``.

One read-only route. It takes a Sane service key with ``costs.read``
(``Authorization: Bearer sane_...``), never a browser session. Amounts are
JSON strings so they stay exact decimals.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Response
from pydantic import BaseModel

from sane_plugin_costs.access import CostsReader
from sane_plugin_costs.declaration import FixedCost, Period, declared_costs, round_cents

router = APIRouter()


class FixedCostPublic(BaseModel):
    name: str
    provider: str
    amount: Decimal
    currency: str
    period: Period
    monthly_amount: Decimal
    note: str | None = None
    billing_url: str | None = None


class CostsPublic(BaseModel):
    """The declared fixed costs and their monthly total in each currency."""

    fixed: list[FixedCostPublic]
    monthly_totals: dict[str, Decimal]


def _public(cost: FixedCost) -> FixedCostPublic:
    return FixedCostPublic(
        name=cost.name,
        provider=cost.provider,
        amount=cost.amount,
        currency=cost.currency,
        period=cost.period,
        monthly_amount=round_cents(cost.monthly_amount),
        note=cost.note,
        billing_url=str(cost.billing_url) if cost.billing_url else None,
    )


@router.get(
    "",
    response_model=CostsPublic,
    summary="The app's declared fixed costs and monthly totals per currency",
    responses={
        401: {"description": "No valid service key"},
        403: {"description": "The key lacks costs.read, or is a group's key"},
    },
)
async def get_costs(_principal: CostsReader, response: Response) -> CostsPublic:
    response.headers["Cache-Control"] = "no-store"
    declaration = declared_costs()
    return CostsPublic(
        fixed=[_public(cost) for cost in declaration.fixed],
        monthly_totals=declaration.monthly_totals(),
    )
