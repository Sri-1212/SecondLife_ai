"""Unit tests for Prompt 7: deterministic pricing and CO2e lookup tools."""

from app import llm
from app.schemas import BomLine, ConditionReport, MaterialQty
from app.tools import co2, pricing


def test_load_prices_cached_and_has_expected_fields():
    pricing._PRICES_CACHE = None
    first = pricing.load_prices()
    second = pricing.load_prices()

    assert first is second
    assert "wood_glue_small" in first
    entry = first["wood_glue_small"]
    assert set(entry.keys()) == {"name", "unit", "price_lo", "price_hi"}
    assert entry["price_lo"] <= entry["price_hi"]


def test_bom_cost_owned_item_costs_zero_and_unknown_skipped():
    bom = [
        MaterialQty(material_id="sandpaper_sheet", qty=2),
        MaterialQty(material_id="wood_glue_small", qty=1),
        MaterialQty(material_id="mystery_item", qty=3),
    ]
    res = pricing.bom_cost(bom, owned_materials=["sandpaper_sheet"])

    assert res["unknown"] == ["mystery_item"]
    assert len(res["lines"]) == 2
    assert all(isinstance(line, BomLine) for line in res["lines"])

    owned_line = next(line for line in res["lines"] if line.material_id == "sandpaper_sheet")
    bought_line = next(line for line in res["lines"] if line.material_id == "wood_glue_small")

    assert owned_line.owned is True
    assert owned_line.unit_cost_lo == 0.0
    assert owned_line.unit_cost_hi == 0.0

    assert bought_line.owned is False
    assert bought_line.unit_cost_lo == 50.0
    assert bought_line.unit_cost_hi == 90.0

    assert res["cost_lo"] == 50.0
    assert res["cost_hi"] == 90.0
    assert res["cost_lo"] <= res["cost_hi"]


def test_bom_cost_rounds_to_nearest_five_and_all_owned_is_zero():
    bom = [
        MaterialQty(material_id="sandpaper_sheet", qty=0.4),  # 6..12 -> rounds to 5..10
    ]
    res = pricing.bom_cost(bom, owned_materials=[])
    assert res["cost_lo"] % 5 == 0
    assert res["cost_hi"] % 5 == 0
    assert res["cost_lo"] == 5.0
    assert res["cost_hi"] == 10.0
    assert res["cost_lo"] <= res["cost_hi"]

    all_owned = pricing.bom_cost(
        [MaterialQty(material_id="sandpaper_sheet", qty=2)],
        owned_materials=["sandpaper_sheet"],
    )
    assert all_owned["cost_lo"] == 0.0
    assert all_owned["cost_hi"] == 0.0


def test_co2e_saved_wooden_crate_and_default_mass():
    crate = ConditionReport(
        object="old wooden crate",
        category="wood",
        materials=["pine wood", "steel nails"],
    )
    kg, basis = co2.co2e_saved(crate)
    assert kg > 0
    assert kg == 1.12  # 2.5 kg * 0.45 kg CO2e/kg = 1.125 -> 1.12
    assert "wooden crate" in basis
    assert "wood" in basis

    # Unmatched object keyword falls back to default 0.5 kg mass
    custom_box = ConditionReport(
        object="handcrafted souvenir box",
        category="wood",
        materials=["wood"],
    )
    kg_default, basis_default = co2.co2e_saved(custom_box)
    assert kg_default == 0.23 or kg_default == 0.22  # 0.5 * 0.45 = 0.225
    assert "0.5 kg" in basis_default


def test_co2e_saved_unknown_material_returns_zero():
    unknown_mat = ConditionReport(
        object="strange gadget",
        category="other",
        materials=["unobtainium"],
    )
    kg, basis = co2.co2e_saved(unknown_mat)
    assert kg == 0.0
    assert basis == "not estimated"

    no_mat = ConditionReport(object="wooden crate", category="wood", materials=[])
    kg2, basis2 = co2.co2e_saved(no_mat)
    assert kg2 == 0.0
    assert basis2 == "not estimated"


def test_tools_never_call_llm(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("LLM must never be called from pricing or co2 tools")

    monkeypatch.setattr(llm, "generate_json", fail)
    monkeypatch.setattr(llm, "generate_text", fail)
    monkeypatch.setattr(llm, "embed", fail)

    pricing.bom_cost([MaterialQty(material_id="wood_glue_small", qty=1)], owned_materials=[])
    co2.co2e_saved(ConditionReport(object="wooden crate", materials=["pine wood"]))
