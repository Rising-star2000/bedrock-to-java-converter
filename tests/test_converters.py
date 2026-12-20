"""Tests for entity, block, item, recipe, animation, script, asset, and AI converters."""

from pathlib import Path

from converter.ai_assistant.translator import validate_java_snippet
from converter.animation_converter.converter import translate_molang_expr
from converter.bedrock_parser.pack_loader import load_bedrock_addon
from converter.block_converter.converter import convert_blocks
from converter.entity_converter.converter import convert_entities
from converter.item_converter.converter import convert_items
from converter.models import JavaModIR
from converter.recipe_converter.converter import convert_loot_tables, convert_recipes
from converter.script_converter.converter import convert_scripts
from converter.asset_converter.converter import convert_assets
from converter.animation_converter.converter import convert_animations
from converter.version_adapters import get_version_adapter


FIXTURES = Path(__file__).parent / "fixtures"


def test_molang_translation_and_fallback():
    expr, ok = translate_molang_expr("math.sin(query.anim_time * 360) * 30")
    assert ok is True
    assert expr is not None and "Math.sin" in expr

    expr2, ok2 = translate_molang_expr("variable.custom_state + query.target_x_rotation")
    assert ok2 is False
    assert expr2 is None


def test_validate_java_snippet():
    assert validate_java_snippet("public void test() { int x = (1 + 2); }") is True
    assert validate_java_snippet("public void test() { int x = 1;") is False


def test_all_converters_populate_ir(tmp_path):
    addon = load_bedrock_addon(FIXTURES / "sample_adventure.mcaddon", tmp_path / "w")
    adapter = get_version_adapter("1.21.1")
    mod_ir = JavaModIR(
        mod_id=addon.mod_id,
        display_name=addon.display_name,
        version=addon.version,
        description=addon.description,
        authors=addon.authors,
        package_name=f"com.bedrock2java.{addon.mod_id}",
        main_class_name="RubyAdventureMod",
        mc_version="1.21.1",
        loader="fabric",
    )

    convert_assets(addon, mod_ir)
    convert_items(addon, mod_ir)
    convert_blocks(addon, mod_ir)
    convert_recipes(addon, mod_ir, adapter)
    convert_loot_tables(addon, mod_ir)
    convert_animations(addon, mod_ir)
    convert_entities(addon, mod_ir)
    convert_scripts(addon, mod_ir)

    assert mod_ir.textures_converted >= 10
    assert len(mod_ir.items) == 4
    kinds = {i.id: i.item_kind for i in mod_ir.items}
    assert kinds["ruby_sword"] == "sword"
    assert kinds["berry_pie"] == "food"
    assert kinds["ruby_helmet"] == "armor"

    assert len(mod_ir.blocks) == 3
    by_bid = {b.id: b for b in mod_ir.blocks}
    assert by_bid["crystal_lamp"].light_level == 14
    assert by_bid["crystal_lamp"].render_layer == "cutout"
    assert by_bid["pedestal_block"].custom_model_json is not None
    assert by_bid["pedestal_block"].collision_box is not None

    # 5 bedrock recipes: shaped, shapeless, furnace (2 tags -> smelting + blasting), smithing, + 1 brewing
    assert len(mod_ir.recipes) == 5
    assert len(mod_ir.brewing_recipes) == 1
    assert len(mod_ir.loot_tables) == 2

    # 2 entities with geometry & goals
    assert len(mod_ir.entities) == 2
    golem = next(e for e in mod_ir.entities if e.id == "ruby_golem")
    assert golem.base_class == "Monster"
    assert golem.geometry is not None
    assert golem.spawn_rule is not None

    # Animations & GeckoLib export
    assert len(mod_ir.animations) == 1
    assert len(mod_ir.animation_controllers) == 1
    assert any("animation.json" in k for k in mod_ir.geckolib_files)

    # Scripts
    assert len(mod_ir.script_handlers) == 3
    assert any(h.event_name == "itemUse" for h in mod_ir.script_handlers)
    assert any(h.event_name == "runInterval" for h in mod_ir.script_handlers)


def test_interactive_items_spawn_eggs_and_rideable_entities(tmp_path):
    """Verify SpawnEggItem, entity/block placers, auto-linking, rideable mobInteract, and rarity."""
    import json
    import zipfile

    from converter.java_generator.fabric_generator import generate_fabric_project
    from converter.java_generator.forge_generator import generate_forge_project
    from converter.java_generator.neoforge_generator import generate_neoforge_project
    from converter.validation.validator import ProjectValidator

    zpath = tmp_path / "interactive.mcaddon"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("bp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "Interactive Pack", "uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "version": [1, 0, 0]},
            "modules": [{"type": "data", "uuid": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "version": [1, 0, 0]}],
        }))
        zf.writestr("rp/manifest.json", json.dumps({
            "format_version": 2,
            "header": {"name": "Interactive RP", "uuid": "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "version": [1, 0, 0]},
            "modules": [{"type": "resources", "uuid": "dddddddd-dddd-4ddd-8ddd-dddddddddddd", "version": [1, 0, 0]}],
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
            "minecraft:block": {
                "description": {"identifier": "demo:melon_crate"},
                "components": {},
            },
        }))
        # Auto-linked item matching entity id
        zf.writestr("bp/items/beach_chair.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "demo:beach_chair"},
                "components": {"minecraft:max_stack_size": 1},
            },
        }))
        # Explicit entity_placer + rarity
        zf.writestr("bp/items/chair_kit.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "demo:chair_kit"},
                "components": {
                    "minecraft:entity_placer": {"entity": "demo:beach_chair"},
                    "minecraft:rarity": "rare",
                },
            },
        }))
        # Explicit block_placer + food + rarity
        zf.writestr("bp/items/melon_seed.json", json.dumps({
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "demo:melon_seed"},
                "components": {
                    "minecraft:block_placer": {"block": "demo:melon_crate"},
                    "minecraft:food": {"nutrition": 2, "saturation_modifier": 0.4},
                    "minecraft:rarity": {"value": "epic"},
                },
            },
        }))

    addon = load_bedrock_addon(zpath, tmp_path / "work")
    adapter = get_version_adapter("1.21.1")
    mod_ir = JavaModIR(
        mod_id=addon.mod_id,
        display_name=addon.display_name,
        version=addon.version,
        description=addon.description,
        authors=addon.authors,
        package_name=f"com.bedrock2java.{addon.mod_id}",
        main_class_name="InteractiveMod",
        mc_version="1.21.1",
        loader="fabric",
    )
    convert_assets(addon, mod_ir)
    convert_items(addon, mod_ir)
    convert_blocks(addon, mod_ir)
    convert_entities(addon, mod_ir)

    by_id = {i.id: i for i in mod_ir.items}
    assert by_id["beach_chair"].places_entity_id == "beach_chair"
    assert by_id["beach_chair"].requires_custom_class is True
    assert by_id["chair_kit"].places_entity_id == "beach_chair"
    assert by_id["chair_kit"].rarity == "RARE"
    assert by_id["melon_seed"].places_block_id == "melon_crate"
    assert by_id["melon_seed"].rarity == "EPIC"

    ent = mod_ir.entities[0]
    assert ent.is_rideable is True
    assert f"item.{mod_ir.mod_id}.beach_chair_spawn_egg" in mod_ir.lang_entries

    for loader, gen_fn, egg_cls, suffix in [
        ("fabric", generate_fabric_project, "SpawnEggItem", ""),
        ("neoforge", generate_neoforge_project, "DeferredSpawnEggItem", ".get()"),
        ("forge", generate_forge_project, "ForgeSpawnEggItem", ".get()"),
    ]:
        mod_ir.loader = loader
        out = generate_fabric_project(mod_ir, tmp_path / loader, adapter) if loader == "fabric" else gen_fn(mod_ir, tmp_path / loader, adapter)
        assert ProjectValidator().validate(out, mod_ir.mod_id, loader, "1.21.1").passed is True

        main_src = next(out.rglob("InteractiveMod.java")).read_text(encoding="utf-8")
        assert "import net.minecraft.world.item.Rarity;" in main_src
        assert ".rarity(Rarity.RARE)" in main_src
        assert ".rarity(Rarity.EPIC)" in main_src
        assert egg_cls in main_src
        assert "beach_chair_spawn_egg" in main_src
        assert f"() -> BEACH_CHAIR_ENTITY{suffix}" in main_src
        assert f"() -> MELON_CRATE_BLOCK{suffix}" in main_src
        # Entity field MUST be declared before item and spawn egg fields (prevents Fabric forward-ref compile error)
        assert main_src.index("BEACH_CHAIR_ENTITY =") < main_src.index("BEACH_CHAIR_SPAWN_EGG =")
        assert main_src.index("BEACH_CHAIR_ENTITY =") < main_src.index("CHAIR_KIT =")

        egg_model = out / "src" / "main" / "resources" / "assets" / mod_ir.mod_id / "models" / "item" / "beach_chair_spawn_egg.json"
        assert egg_model.is_file()
        assert json.loads(egg_model.read_text(encoding="utf-8"))["parent"] == "minecraft:item/template_spawn_egg"

        chair_item = next(out.rglob("BeachChairItem.java")).read_text(encoding="utf-8")
        assert "public InteractionResult useOn(UseOnContext context)" in chair_item
        assert "serverLevel.addFreshEntity(entity);" in chair_item

        seed_item = next(out.rglob("MelonSeedItem.java")).read_text(encoding="utf-8")
        assert "level.setBlock(targetPos, this.blockSupplier.get().defaultBlockState(), 3);" in seed_item

        ent_src = next(out.rglob("BeachChairEntity.java")).read_text(encoding="utf-8")
        assert "protected InteractionResult mobInteract(Player player, InteractionHand hand)" in ent_src
        assert "player.startRiding(this);" in ent_src

