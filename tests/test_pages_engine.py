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


@pytest.mark.parametrize("loader", ["fabric", "neoforge", "forge"])
def test_pages_js_engine_interactive_items_and_spawn_eggs(tmp_path, loader):
    """Verify the browser JS engine generates spawn eggs, placers, rideable mobInteract, and rarity."""
    import zipfile

    zpath = tmp_path / "interactive_js.mcaddon"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("bp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "InteractiveJS BP", "uuid": "11111111-1111-4111-8111-111111111112", "version": [1, 0, 0]},
            "modules": [{"type": "data", "uuid": "22222222-2222-4222-8222-222222222223", "version": [1, 0, 0]}],
        }))
        zf.writestr("rp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "InteractiveJS RP", "uuid": "33333333-3333-4333-8333-333333333334", "version": [1, 0, 0]},
            "modules": [{"type": "resources", "uuid": "44444444-4444-4444-8444-444444444445", "version": [1, 0, 0]}],
        }))
        zf.writestr("bp/entities/beach_chair.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:entity": {
                "description": {"identifier": "demo:beach_chair"},
                "components": {
                    "minecraft:health": {"value": 10, "max": 10},
                    "minecraft:rideable": {"seat_count": 1},
                },
            },
        }))
        zf.writestr("bp/blocks/melon_crate.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:block": {"description": {"identifier": "demo:melon_crate"}, "components": {}},
        }))
        zf.writestr("bp/items/beach_chair.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "demo:beach_chair"},
                "components": {"minecraft:max_stack_size": 1},
            },
        }))
        zf.writestr("bp/items/melon_seed.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "demo:melon_seed"},
                "components": {
                    "minecraft:block_placer": {"block": "demo:melon_crate"},
                    "minecraft:rarity": "rare",
                },
            },
        }))

    proc = subprocess.run(
        ["node", str(VERIFY_SCRIPT), str(zpath), str(tmp_path / loader), loader, "1.21.1"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["validation"]["passed"] is True, payload["validation"]
    proj = Path(payload["projectDir"])
    assert ProjectValidator().validate(proj, payload["modId"], loader, "1.21.1").passed is True

    egg_cls = {"fabric": "SpawnEggItem", "neoforge": "DeferredSpawnEggItem", "forge": "ForgeSpawnEggItem"}[loader]
    suffix = "" if loader == "fabric" else ".get()"
    main_src = next(proj.rglob("InteractivejsBpMod.java")).read_text(encoding="utf-8") if list(proj.rglob("InteractivejsBpMod.java")) else next(p.read_text(encoding="utf-8") for p in proj.rglob("*Mod.java"))
    assert "import net.minecraft.world.item.Rarity;" in main_src
    assert ".rarity(Rarity.RARE)" in main_src
    assert egg_cls in main_src
    assert f"() -> BEACH_CHAIR_ENTITY{suffix}" in main_src
    assert f"() -> MELON_CRATE_BLOCK{suffix}" in main_src
    assert main_src.index("BEACH_CHAIR_ENTITY =") < main_src.index("BEACH_CHAIR_SPAWN_EGG =")

    egg_model = proj / "src" / "main" / "resources" / "assets" / payload["modId"] / "models" / "item" / "beach_chair_spawn_egg.json"
    assert json.loads(egg_model.read_text(encoding="utf-8"))["parent"] == "minecraft:item/template_spawn_egg"

    chair_item = next(proj.rglob("BeachChairItem.java")).read_text(encoding="utf-8")
    assert "serverLevel.addFreshEntity(entity);" in chair_item
    seed_item = next(proj.rglob("MelonSeedItem.java")).read_text(encoding="utf-8")
    assert "level.setBlock(targetPos, this.blockSupplier.get().defaultBlockState(), 3);" in seed_item
    ent_src = next(proj.rglob("BeachChairEntity.java")).read_text(encoding="utf-8")
    assert "player.startRiding(this);" in ent_src


