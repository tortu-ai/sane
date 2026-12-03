"""Reading and checking the app's cost declaration."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sane_plugin_costs import (
    CostsDeclaration,
    CostsDeclarationError,
    FixedCost,
    declared_costs,
    load_declared_costs,
    read_declaration,
)
from sane_plugin_costs.declaration import find_app_pyproject, parse_declaration, round_cents
from tests.helpers import write_pyproject


def _cost(**overrides) -> dict:
    cost = {
        "name": "Database",
        "provider": "Neon",
        "amount": 19,
        "currency": "USD",
        "period": "monthly",
    }
    cost.update(overrides)
    return cost


def test_reads_the_fixed_costs(tmp_path: Path) -> None:
    declaration = read_declaration(write_pyproject(tmp_path))
    database, domain, server = declaration.fixed
    assert (database.name, database.provider, database.amount) == ("Database", "Neon", 19)
    assert str(database.billing_url) == "https://console.neon.tech/app/billing"
    assert database.note is None
    # A TOML float keeps its written value, and the currency is upper-cased.
    assert (domain.amount, domain.currency, domain.note) == (
        Decimal("10.44"),
        "USD",
        "bugout.report",
    )
    assert domain.monthly_amount == Decimal("0.87")
    assert server.amount == Decimal("4.51")


def test_monthly_totals_per_currency(tmp_path: Path) -> None:
    declaration = read_declaration(write_pyproject(tmp_path))
    assert declaration.monthly_totals() == {"EUR": Decimal("4.51"), "USD": Decimal("19.87")}


def test_totals_round_once_after_summing() -> None:
    declaration = parse_declaration(
        {
            "fixed": [
                _cost(name="a", amount="1", period="yearly"),
                _cost(name="b", amount="1", period="yearly"),
            ]
        }
    )
    # 1/12 rounds to 0.08 on its own, but the two together are 0.1666... -> 0.17.
    assert [round_cents(cost.monthly_amount) for cost in declaration.fixed] == [
        Decimal("0.08"),
        Decimal("0.08"),
    ]
    assert declaration.monthly_totals() == {"USD": Decimal("0.17")}


def test_optional_fields_may_be_null() -> None:
    [cost] = parse_declaration({"fixed": [_cost(note=None, billing_url=None)]}).fixed
    assert (cost.note, cost.billing_url) == (None, None)


def test_no_costs_means_no_totals() -> None:
    assert parse_declaration(None) == CostsDeclaration()
    assert parse_declaration({}).monthly_totals() == {}


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"amount": -1}, "fixed.0.amount: Input should be greater than or equal to 0"),
        ({"amount": True}, "amount must be a number"),
        ({"amount": "lots"}, "fixed.0.amount"),
        ({"amount": "1.23456"}, "fixed.0.amount"),
        ({"amount": float("nan")}, "fixed.0.amount"),
        ({"currency": "dollars"}, "fixed.0.currency"),
        ({"currency": 840}, "fixed.0.currency"),
        ({"period": "weekly"}, "fixed.0.period: Input should be 'monthly' or 'yearly'"),
        ({"name": "  "}, "fixed.0.name"),
        ({"provider": None}, "fixed.0.provider"),
        ({"billing_url": "http://example.com/billing"}, "must start with https://"),
        ({"billing_url": "https://me:pw@example.com/"}, "must not hold a user name"),
        ({"billing_url": "not a url"}, "fixed.0.billing_url"),
        ({"note": "x" * 1001}, "fixed.0.note"),
        ({"cost": 3}, "fixed.0.cost: Extra inputs are not permitted"),
    ],
)
def test_a_bad_entry_is_named(overrides: dict, expected: str) -> None:
    with pytest.raises(CostsDeclarationError) as caught:
        parse_declaration({"fixed": [_cost(**overrides)]}, source="app/pyproject.toml")
    message = str(caught.value)
    assert message.startswith("costs: the declaration in app/pyproject.toml is invalid: ")
    assert expected in message


def test_every_bad_field_is_listed() -> None:
    with pytest.raises(CostsDeclarationError) as caught:
        parse_declaration({"fixed": [_cost(amount=-1), _cost(name="b", period="daily")]})
    assert "fixed.0.amount" in str(caught.value)
    assert "fixed.1.period" in str(caught.value)


def test_missing_required_fields() -> None:
    with pytest.raises(CostsDeclarationError, match=r"fixed\.0\.currency: Field required"):
        parse_declaration(
            {"fixed": [{"name": "a", "provider": "b", "amount": 1, "period": "monthly"}]}
        )


def test_names_must_be_unique() -> None:
    with pytest.raises(CostsDeclarationError, match="two fixed costs are named 'database'"):
        parse_declaration({"fixed": [_cost(), _cost(name="database")]})


def test_unknown_keys_under_costs_are_refused() -> None:
    with pytest.raises(CostsDeclarationError, match="variable: Extra inputs are not permitted"):
        parse_declaration({"fixed": [], "variable": []})


@pytest.mark.parametrize("data", [[_cost()], "costs", 3])
def test_costs_must_be_a_table(data: object) -> None:
    with pytest.raises(CostsDeclarationError, match=r"must be a table"):
        parse_declaration(data)


def test_fixed_must_be_a_list() -> None:
    with pytest.raises(CostsDeclarationError, match="fixed: Input should be a valid list"):
        parse_declaration({"fixed": _cost()})


def test_no_costs_table_declares_nothing(tmp_path: Path, caplog) -> None:
    path = write_pyproject(tmp_path, costs="")
    assert read_declaration(path).fixed == []
    assert "costs.not_declared" in caplog.text


def test_malformed_toml_is_named(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    path.write_text("[tool.sane\n")
    with pytest.raises(CostsDeclarationError, match="is not valid TOML"):
        read_declaration(path)


def test_unreadable_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(CostsDeclarationError, match="can't read"):
        read_declaration(tmp_path / "missing.toml")


def test_finds_the_app_pyproject_above_the_working_directory(tmp_path: Path) -> None:
    app = write_pyproject(tmp_path)
    nested = tmp_path / "backend" / "app"
    nested.mkdir(parents=True)
    # A pyproject without [tool.sane] on the way up is skipped.
    (tmp_path / "backend" / "pyproject.toml").write_text('[project]\nname = "x"\n')
    assert find_app_pyproject(nested) == app


def test_no_app_pyproject(tmp_path: Path, monkeypatch, caplog) -> None:
    monkeypatch.chdir(tmp_path)
    assert find_app_pyproject() is None
    assert read_declaration().fixed == []
    assert "costs.no_pyproject" in caplog.text


def test_sane_pyproject_path_wins(tmp_path: Path, monkeypatch) -> None:
    app = write_pyproject(tmp_path)
    monkeypatch.setenv("SANE_PYPROJECT_PATH", str(app))
    monkeypatch.chdir("/")
    assert find_app_pyproject() == app
    assert [cost.name for cost in read_declaration().fixed] == ["Database", "Domain", "Server"]


def test_loaded_declaration_is_kept(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    write_pyproject(tmp_path)
    # Nothing loaded yet: the first read loads it.
    assert len(declared_costs().fixed) == 3
    other = tmp_path / "other"
    other.mkdir()
    replacement = load_declared_costs(write_pyproject(other, costs=""))
    assert declared_costs() is replacement


def test_fixed_cost_is_frozen() -> None:
    cost = FixedCost.model_validate(_cost())
    with pytest.raises(ValueError, match="frozen"):
        cost.name = "other"  # type: ignore[misc]
