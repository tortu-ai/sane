# SPDX-License-Identifier: Apache-2.0
"""The app's cost declaration: ``[[tool.sane.costs.fixed]]`` in its pyproject.

The plugin reads it once, at startup, from the same ``pyproject.toml`` that
holds the app's ``[tool.sane.plugins]`` pins (``SANE_PYPROJECT_PATH``, or the
nearest one with a ``[tool.sane]`` table above the working directory). Every
entry is checked with pydantic; anything wrong raises
:class:`CostsDeclarationError`, naming the file and each bad field, so the
plugin fails at load instead of serving wrong numbers.
"""

from __future__ import annotations

import logging
import tomllib
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError
from sane_core.config import get_settings

logger = logging.getLogger(__name__)

MONTHS_PER_YEAR = Decimal(12)
CENT = Decimal("0.01")

Period = Literal["monthly", "yearly"]


class CostsDeclarationError(RuntimeError):
    """The app's cost declaration can't be read or doesn't validate."""


class FixedCost(BaseModel):
    """One fixed cost the app pays: a hosting plan, a domain, a subscription."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    provider: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    currency: str = Field(pattern=r"^[A-Z]{3}$", description="ISO 4217 code, e.g. USD")
    period: Period
    note: str | None = Field(default=None, max_length=1000)
    billing_url: HttpUrl | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _amount_is_a_number(cls, value: Any) -> Any:
        if isinstance(value, bool):
            msg = "amount must be a number, not true or false"
            raise ValueError(msg)
        if isinstance(value, float):
            # TOML reads 19.99 as a float; go through its shortest text form so
            # the amount stays 19.99 instead of 19.989999...
            return Decimal(repr(value))
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def _upper_currency(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("billing_url")
    @classmethod
    def _plain_https(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is None:
            return None
        if value.scheme != "https":
            msg = "billing_url must start with https://"
            raise ValueError(msg)
        if value.username or value.password:
            msg = "billing_url must not hold a user name or password"
            raise ValueError(msg)
        return value

    @property
    def monthly_amount(self) -> Decimal:
        """The exact monthly equivalent (a yearly amount divided by 12)."""
        if self.period == "yearly":
            return self.amount / MONTHS_PER_YEAR
        return self.amount


class CostsDeclaration(BaseModel):
    """Everything under ``[tool.sane.costs]``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    fixed: list[FixedCost] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_names(self) -> CostsDeclaration:
        seen: set[str] = set()
        for cost in self.fixed:
            key = cost.name.casefold()
            if key in seen:
                msg = f"two fixed costs are named {cost.name!r}; names must be unique"
                raise ValueError(msg)
            seen.add(key)
        return self

    def monthly_totals(self) -> dict[str, Decimal]:
        """Monthly total per currency, rounded to the cent once, after summing."""
        totals: dict[str, Decimal] = {}
        for cost in self.fixed:
            totals[cost.currency] = totals.get(cost.currency, Decimal(0)) + cost.monthly_amount
        return {currency: round_cents(totals[currency]) for currency in sorted(totals)}


def round_cents(value: Decimal) -> Decimal:
    """Round half up to two decimal places."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Reading the declaration
# ---------------------------------------------------------------------------


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        msg = f"costs: {path} is not valid TOML: {exc}"
        raise CostsDeclarationError(msg) from exc
    except OSError as exc:
        msg = f"costs: can't read {path}: {exc.strerror or exc}"
        raise CostsDeclarationError(msg) from exc


def find_app_pyproject(start: Path | None = None) -> Path | None:
    """The app's pyproject: ``SANE_PYPROJECT_PATH``, else the nearest one with ``[tool.sane]``.

    This is the same file the plugin host reads the plugin pins from.
    """
    configured = get_settings().sane_pyproject_path
    if configured is not None:
        return Path(configured)
    current = (start or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        candidate = directory / "pyproject.toml"
        if candidate.is_file():
            tool = _read_toml(candidate).get("tool")
            if isinstance(tool, dict) and "sane" in tool:
                return candidate
    return None


def _describe(exc: PydanticValidationError) -> str:
    parts = []
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"]) or "costs"
        parts.append(f"{where}: {error['msg']}")
    return "; ".join(parts)


def parse_declaration(data: Any, *, source: str = "[tool.sane.costs]") -> CostsDeclaration:
    """Validate the ``[tool.sane.costs]`` table (already parsed from TOML)."""
    if data is None:
        return CostsDeclaration()
    if not isinstance(data, dict):
        msg = f"costs: [tool.sane.costs] in {source} must be a table"
        raise CostsDeclarationError(msg)
    try:
        return CostsDeclaration.model_validate(data)
    except PydanticValidationError as exc:
        msg = f"costs: the declaration in {source} is invalid: {_describe(exc)}"
        raise CostsDeclarationError(msg) from None


def read_declaration(path: Path | None = None) -> CostsDeclaration:
    """Read and check the declaration from *path* (default: the app's pyproject).

    No pyproject, or one with no ``[tool.sane.costs]`` table, declares no
    costs; that is logged, not an error.
    """
    path = path if path is not None else find_app_pyproject()
    if path is None:
        logger.warning("costs.no_pyproject: no pyproject.toml with [tool.sane]; no costs declared")
        return CostsDeclaration()
    tool = _read_toml(path).get("tool")
    sane = tool.get("sane") if isinstance(tool, dict) else None
    costs = sane.get("costs") if isinstance(sane, dict) else None
    if costs is None:
        logger.warning("costs.not_declared path=%s: no [tool.sane.costs] table", path)
    return parse_declaration(costs, source=str(path))


# ---------------------------------------------------------------------------
# The loaded declaration
# ---------------------------------------------------------------------------


class _State:
    declaration: CostsDeclaration | None = None


def load_declared_costs(path: Path | None = None) -> CostsDeclaration:
    """Read the declaration and keep it for the routes. Called at plugin load."""
    declaration = read_declaration(path)
    _State.declaration = declaration
    logger.info("costs.loaded fixed=%d", len(declaration.fixed))
    return declaration


def declared_costs() -> CostsDeclaration:
    """The declaration read at startup (read now if it hasn't been)."""
    if _State.declaration is None:
        return load_declared_costs()
    return _State.declaration


def set_declared_costs(declaration: CostsDeclaration | None) -> None:
    """Replace the kept declaration (tests, or an app that builds its own)."""
    _State.declaration = declaration
