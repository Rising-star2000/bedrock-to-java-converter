"""Tests for the 17-category Bedrock feature detector."""

from pathlib import Path

from converter.pipeline import analyze_addon


FIXTURES = Path(__file__).parent / "fixtures"


def test_feature_detector_finds_all_17_categories(tmp_path):
    _addon, report = analyze_addon(FIXTURES / "sample_adventure.mcaddon", tmp_path / "w")
    assert len(report.categories) == 17
    by_name = {c.category: c for c in report.categories}

    assert by_name["Behavior Packs"].count == 1
    assert by_name["Resource Packs"].count == 1
    assert by_name["Entity definitions"].count == 2
    assert by_name["Block definitions"].count == 3
    assert by_name["Item definitions"].count == 4
    assert by_name["Recipes"].count == 5
    assert by_name["Loot tables"].count == 2
    assert by_name["Spawn rules"].count == 1
    assert by_name["Functions"].count == 1
    assert by_name["Animation controllers"].count == 1
    assert by_name["Entity animations"].count == 1
    assert by_name["Textures"].count >= 10
    assert by_name["Models"].count == 3
    assert by_name["Sounds"].count == 1
    assert by_name["Particles"].count == 1
    assert by_name["UI definitions"].count == 1
    assert by_name["Scripts"].count == 1

    # UI definitions are unsupported, never falsely marked supported
    assert by_name["UI definitions"].unsupported == 1
    assert by_name["UI definitions"].supported == 0
