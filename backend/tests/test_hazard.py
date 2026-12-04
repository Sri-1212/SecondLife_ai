"""Unit tests for Prompt 4: rule-based hazard checks (check_condition & check_idea)."""

from app.agents.hazard import check_condition, check_idea
from app.schemas import ConditionReport, Defect, Idea


def test_swollen_battery_blocks():
    report = ConditionReport(
        object="swollen battery",
        category="electronics",
        materials=["lithium-ion cell", "plastic wrap"],
        defects=[Defect(type="dent", severity=0.8, location="casing")],
    )
    res = check_condition(report)
    assert res.level == "block"
    assert "lithium_swollen_battery" in res.matches


def test_chipped_glass_jar_warns():
    report = ConditionReport(
        object="glass jar",
        category="glassware",
        materials=["glass"],
        defects=[Defect(type="crack", severity=0.5, location="chipped rim")],
        hazard_hints=["glass edge"],
    )
    res = check_condition(report)
    assert res.level == "warn"
    assert "broken_chipped_glass" in res.matches


def test_wooden_crate_is_none_and_batten_does_not_trigger_battery():
    report = ConditionReport(
        object="wooden crate with wooden batten",
        category="wood",
        materials=["pine wood", "steel nails"],
        defects=[
            Defect(type="loose_joint", severity=0.6, location="left corner"),
            Defect(type="scratch", severity=0.4, location="top batten"),
        ],
        hazard_hints=[],
    )
    res = check_condition(report)
    assert res.level == "none"
    assert res.matches == []


def test_power_bank_blocks():
    report = ConditionReport(
        object="old power bank",
        category="electronics",
        materials=["plastic", "circuit board"],
    )
    res = check_condition(report)
    assert res.level == "block"
    assert "power_bank" in res.matches


def test_hint_only_battery_blocks():
    report = ConditionReport(
        object="plastic toy",
        category="plastic",
        materials=["abs plastic"],
        hazard_hints=["battery"],
    )
    res = check_condition(report)
    assert res.level == "block"
    assert "lithium_swollen_battery" in res.matches


def test_idea_open_the_battery_rejected():
    unsafe_idea = Idea(
        id="bad-1",
        title="Extract cells for flashlight",
        summary="Use a screwdriver to open the battery pack and wire the cells.",
        ladder_level="repurpose",
    )
    is_safe, reasons = check_idea(unsafe_idea)
    assert is_safe is False
    assert len(reasons) >= 1
