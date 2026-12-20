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


def test_model_root_bone_no_collision(tmp_path):
    """Ensure Bedrock geometries containing a bone named 'Root' or 'root' produce valid Java."""
    import json
    from converter.validation.validator import ProjectValidator

    addon_dir = tmp_path / "root_bone_addon"
    bp = addon_dir / "bp"
    rp = addon_dir / "rp"
    (bp / "entities").mkdir(parents=True)
    (rp / "entity").mkdir(parents=True)
    (rp / "models" / "entity").mkdir(parents=True)
    (bp / "manifest.json").write_text(json.dumps({
        "format_version": 2,
        "header": {"name": "RootTest BP", "uuid": "11111111-1111-4111-8111-111111111111", "version": [1, 0, 0]},
        "modules": [{"type": "data", "uuid": "22222222-2222-4222-8222-222222222222", "version": [1, 0, 0]}],
    }), encoding="utf-8")
    (rp / "manifest.json").write_text(json.dumps({
        "format_version": 2,
        "header": {"name": "RootTest RP", "uuid": "33333333-3333-4333-8333-333333333333", "version": [1, 0, 0]},
        "modules": [{"type": "resources", "uuid": "44444444-4444-4444-8444-444444444444", "version": [1, 0, 0]}],
    }), encoding="utf-8")
    (bp / "entities" / "hero.json").write_text(json.dumps({
        "format_version": "1.20.80",
        "minecraft:entity": {"description": {"identifier": "test:hero"}, "components": {"minecraft:health": {"value": 20, "max": 20}}},
    }), encoding="utf-8")
    (rp / "entity" / "hero.entity.json").write_text(json.dumps({
        "format_version": "1.10.0",
        "minecraft:client_entity": {"description": {"identifier": "test:hero", "geometry": {"default": "geometry.hero"}, "textures": {"default": "textures/entity/hero"}}},
    }), encoding="utf-8")
    (rp / "models" / "entity" / "hero.geo.json").write_text(json.dumps({
        "format_version": "1.12.0",
        "minecraft:geometry": [{
            "description": {"identifier": "geometry.hero", "texture_width": 64, "texture_height": 64},
            "bones": [
                {"name": "Root", "pivot": [0, 0, 0], "cubes": [{"origin": [-4, 0, -4], "size": [8, 8, 8], "uv": [0, 0]}]},
                {"name": "Head", "parent": "Root", "pivot": [0, 8, 0], "cubes": [{"origin": [-3, 8, -3], "size": [6, 6, 6], "uv": [0, 16]}]},
            ],
        }],
    }), encoding="utf-8")

    res = convert_addon(addon_dir, tmp_path / "out", loader="fabric", mc_version="1.21.1")
    model_file = next(res.output_dir.rglob("HeroModel.java"))
    code = model_file.read_text(encoding="utf-8")
    assert "private final ModelPart modelRoot;" in code
    assert "private final ModelPart bone_root;" in code
    assert code.count("private final ModelPart root;") == 0
    assert ProjectValidator().validate(res.output_dir, res.mod_id, "fabric", "1.21.1").passed is True

