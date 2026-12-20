"""Compatibility test performing real Gradle compilation of a converted Fabric 1.21.1 mod."""

import zipfile
from pathlib import Path

import pytest

from converter.pipeline import convert_addon


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.gradle
def test_real_fabric_1_21_1_gradle_build(tmp_path):
    res = convert_addon(
        input_path=FIXTURES / "sample_adventure.mcaddon",
        output_root=tmp_path / "fabric_build",
        loader="fabric",
        mc_version="1.21.1",
        compile_jar=True,
        ai_assist=True,
    )
    assert res.validation is not None
    assert res.validation.passed, f"Validation failed: {res.validation.to_dict()}\nBuild log:\n{res.build_log[-2500:]}"
    assert res.compiled is True, f"Gradle build failed!\nBuild log:\n{res.build_log[-3500:]}"
    assert res.jar_path is not None and res.jar_path.is_file()
    assert res.jar_path.stat().st_size > 5_000

    with zipfile.ZipFile(res.jar_path, "r") as zf:
        entries = set(zf.namelist())
        assert "fabric.mod.json" in entries
        assert any(e.endswith("RubyAdventureMod.class") for e in entries)
        assert any(e.endswith("RubyAdventureModClient.class") for e in entries)
        assert any(e.endswith("RubyGolemEntity.class") for e in entries)
        assert any(e.endswith("RubyGolemModel.class") for e in entries)
        assert any(e.endswith("RubyGolemRenderer.class") for e in entries)
        assert any(e.endswith("PedestalBlockBlock.class") for e in entries)
        assert any(e.endswith("RubyGemItem.class") for e in entries)
        assert any(e.endswith("ModScriptEvents.class") for e in entries)
        assert any(e.startswith(f"assets/{res.mod_id}/textures/") and e.endswith(".png") for e in entries)
        assert any(e.startswith(f"data/{res.mod_id}/recipe/") and e.endswith(".json") for e in entries)
        assert any(e.startswith(f"data/{res.mod_id}/loot_table/") and e.endswith(".json") for e in entries)
