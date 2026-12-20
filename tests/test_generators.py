"""Tests for Fabric, NeoForge, and Forge generators across multiple MC versions."""

from pathlib import Path

import pytest

from converter.pipeline import convert_addon


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("loader", ["fabric", "neoforge", "forge"])
@pytest.mark.parametrize("mc_version", ["1.21.1", "1.21.4", "1.20.1"])
def test_generate_and_validate_all_loaders_and_versions(tmp_path, loader, mc_version):
    res = convert_addon(
        input_path=FIXTURES / "sample_adventure.mcaddon",
        output_root=tmp_path / f"{loader}_{mc_version}",
        loader=loader,
        mc_version=mc_version,
        compile_jar=False,
        ai_assist=True,
    )
    assert res.validation is not None
    assert res.validation.passed, f"Validation failed for {loader} {mc_version}: {res.validation.to_dict()}"

    # Check honest summary statuses: Scripts & UI definitions must require review
    by_feat = {s.feature: s.status for s in res.summary}
    assert by_feat["Textures"] == "Converted"
    assert by_feat["Recipes"] == "Converted"
    assert by_feat["Scripts"] == "Requires review"
    assert by_feat["UI definitions"] == "Requires review"
    assert by_feat["Animations"] == "Partially converted"
    assert (res.output_dir / "CONVERSION_REPORT.md").is_file()
