"""Tests for Bedrock addon extractor, JSONC parser, manifest parser, and pack loader."""

import zipfile
from pathlib import Path

import pytest

from converter.bedrock_parser.extractor import ExtractionError, extract_addon
from converter.bedrock_parser.jsonc import JsoncParseError, parse_jsonc
from converter.bedrock_parser.manifest import sanitize_mod_id
from converter.bedrock_parser.pack_loader import load_bedrock_addon


FIXTURES = Path(__file__).parent / "fixtures"


def test_jsonc_strips_comments_trailing_commas_and_preserves_urls():
    raw = """
    // top comment
    {
      "url": "https://example.com/a//b", /* inline block */
      "items": [1, 2, 3,],
    }
    """
    parsed = parse_jsonc(raw)
    assert parsed["url"] == "https://example.com/a//b"
    assert parsed["items"] == [1, 2, 3]


def test_jsonc_invalid_raises():
    with pytest.raises(JsoncParseError):
        parse_jsonc("{invalid json")


def test_sanitize_mod_id():
    assert sanitize_mod_id("Ruby Adventure BP!") == "ruby_adventure_bp"
    assert sanitize_mod_id("123 Pack") == "mod_123_pack"
    assert sanitize_mod_id("") == "converted_addon"


def test_load_mcaddon_unpacks_nested_mcpacks(tmp_path):
    addon = load_bedrock_addon(FIXTURES / "sample_adventure.mcaddon", tmp_path / "work")
    assert addon.mod_id == "ruby_adventure"
    assert len(addon.behavior_packs) == 1
    assert len(addon.resource_packs) == 1
    assert len(addon.bp_entities) == 2
    assert len(addon.bp_blocks) == 3
    assert len(addon.bp_items) == 4
    assert len(addon.recipes) == 5
    assert len(addon.loot_tables) == 2
    assert len(addon.spawn_rules) == 1
    assert len(addon.scripts) == 1
    assert len(addon.animations) == 1
    assert len(addon.animation_controllers) == 1
    assert len(addon.models) == 3
    assert len(addon.sound_files) == 1
    assert len(addon.particles) == 1
    assert len(addon.ui_definitions) == 1
    assert len(addon.functions) == 1


def test_load_mcpack_and_extracted_dir(tmp_path):
    a1 = load_bedrock_addon(FIXTURES / "minimal_items.mcpack", tmp_path / "w1")
    a2 = load_bedrock_addon(FIXTURES / "extracted_pack", tmp_path / "w2")
    assert a1.mod_id == "minimal_gem_pack"
    assert a2.mod_id == "minimal_gem_pack"
    assert len(a1.bp_items) == 1
    assert len(a2.bp_items) == 1


def test_extract_blocks_zip_slip(tmp_path):
    bad_zip = tmp_path / "evil.mcaddon"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.txt", "boom")
    with pytest.raises(ExtractionError, match="path traversal"):
        extract_addon(bad_zip, tmp_path / "out")
