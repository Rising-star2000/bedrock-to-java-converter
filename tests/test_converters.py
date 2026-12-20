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
