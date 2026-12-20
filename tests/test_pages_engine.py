"""Parity tests verifying the browser JS converter (pages/js/) passes Python's ProjectValidator."""

import json
import subprocess
from pathlib import Path

import pytest

from converter.validation.validator import ProjectValidator


REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"
VERIFY_SCRIPT = REPO_ROOT / "tests" / "verify_pages_engine.mjs"


@pytest.mark.parametrize("loader", ["fabric", "neoforge", "forge"])
def test_pages_js_engine_passes_python_validator(tmp_path, loader):
    proc = subprocess.run(
        ["node", str(VERIFY_SCRIPT), str(FIXTURES / "sample_adventure.mcaddon"), str(tmp_path / loader), loader, "1.21.1"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["validation"]["passed"] is True, payload["validation"]

    proj_dir = Path(payload["projectDir"])
    assert (proj_dir / ".github" / "workflows" / "build-mod.yml").is_file()
    assert (proj_dir / "CONVERSION_REPORT.md").is_file()
    assert any(proj_dir.rglob("RubyGolemEntity.java"))
    assert any(proj_dir.rglob("RubyGolemModel.java"))
    assert any(proj_dir.rglob("ModScriptEvents.java"))
    assert any(proj_dir.rglob("*.png"))

    report = ProjectValidator().validate(proj_dir, payload["modId"], loader, "1.21.1")
    assert report.passed is True, report.to_dict()
    assert report.error_count == 0


def test_pages_js_engine_root_bone_no_collision(tmp_path):
    """Ensure the browser JS engine handles bones named 'Root' without duplicate ModelPart fields."""
    import zipfile

    zpath = tmp_path / "root_bone.mcaddon"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("bp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "RootJS BP", "uuid": "11111111-1111-4111-8111-111111111111", "version": [1, 0, 0]},
            "modules": [{"type": "data", "uuid": "22222222-2222-4222-8222-222222222222", "version": [1, 0, 0]}],
        }))
        zf.writestr("rp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "RootJS RP", "uuid": "33333333-3333-4333-8333-333333333333", "version": [1, 0, 0]},
            "modules": [{"type": "resources", "uuid": "44444444-4444-4444-8444-444444444444", "version": [1, 0, 0]}],
        }))
        zf.writestr("bp/entities/hero.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:entity": {"description": {"identifier": "test:hero"}, "components": {"minecraft:health": {"value": 20, "max": 20}}},
        }))
        zf.writestr("rp/entity/hero.entity.json", json.dumps({
            "format_version": "1.10.0",
            "minecraft:client_entity": {"description": {"identifier": "test:hero", "geometry": {"default": "geometry.hero"}, "textures": {"default": "textures/entity/hero"}}},
        }))
        zf.writestr("rp/models/entity/hero.geo.json", json.dumps({
            "format_version": "1.12.0",
            "minecraft:geometry": [{
                "description": {"identifier": "geometry.hero", "texture_width": 64, "texture_height": 64},
                "bones": [{"name": "Root", "pivot": [0, 0, 0], "cubes": [{"origin": [-4, 0, -4], "size": [8, 8, 8], "uv": [0, 0]}]}],
            }],
        }))

    proc = subprocess.run(
        ["node", str(VERIFY_SCRIPT), str(zpath), str(tmp_path / "out"), "fabric", "1.21.1"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["validation"]["passed"] is True, payload["validation"]
    model_file = next(Path(payload["projectDir"]).rglob("HeroModel.java"))
    code = model_file.read_text(encoding="utf-8")
    assert "private final ModelPart modelRoot;" in code
    assert "private final ModelPart bone_root;" in code
    assert code.count("private final ModelPart root;") == 0
    assert ProjectValidator().validate(Path(payload["projectDir"]), payload["modId"], "fabric", "1.21.1").passed is True

