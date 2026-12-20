"""Tests ensuring the validator detects broken projects and prevents fake successes."""

from pathlib import Path

from converter.pipeline import convert_addon
from converter.validation.validator import ProjectValidator


FIXTURES = Path(__file__).parent / "fixtures"


def test_validator_catches_broken_json_and_missing_metadata(tmp_path):
    res = convert_addon(
        input_path=FIXTURES / "sample_adventure.mcaddon",
        output_root=tmp_path / "out",
        loader="fabric",
        mc_version="1.21.1",
    )
    proj = res.output_dir
    # Corrupt a recipe JSON
    bad_rec = next((proj / "src" / "main" / "resources" / "data").rglob("*.json"))
    bad_rec.write_text("{broken json", encoding="utf-8")
    # Delete fabric.mod.json
    (proj / "src" / "main" / "resources" / "fabric.mod.json").unlink()
    # Add uppercase resource path
    bad_res = proj / "src" / "main" / "resources" / "assets" / res.mod_id / "BadFile.json"
    bad_res.write_text("{}", encoding="utf-8")

    report = ProjectValidator().validate(proj, res.mod_id, "fabric", "1.21.1")
    assert report.passed is False
    failed_names = {c.name for c in report.checks if not c.passed}
    assert "JSON files" in failed_names
    assert "Mod metadata" in failed_names
    assert "Resource paths" in failed_names


def test_validator_rejects_uncompiled_jar_claim(tmp_path):
    res = convert_addon(
        input_path=FIXTURES / "minimal_items.mcpack",
        output_root=tmp_path / "out",
        loader="fabric",
        mc_version="1.21.1",
    )
    report = ProjectValidator().validate(res.output_dir, res.mod_id, "fabric", "1.21.1", compiled=True, jar_path=None)
    assert report.passed is False
