"""Deterministic builder for realistic Bedrock test addon fixtures.

Generates:
- tests/fixtures/sample_adventure.mcaddon (multi-pack BP + RP covering all 17 categories)
- tests/fixtures/minimal_items.mcpack (single .mcpack)
- tests/fixtures/extracted_pack/ (extracted directory fixture)
"""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw


FIXTURES_DIR = Path(__file__).resolve().parent


def _png_bytes(size: tuple[int, int], bg: tuple[int, int, int, int], accent: tuple[int, int, int, int]) -> bytes:
    img = Image.new("RGBA", size, bg)
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle([2, 2, w - 3, h - 3], outline=accent, width=2)
    draw.rectangle([w // 4, h // 4, (3 * w) // 4, (3 * h) // 4], fill=accent)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _minimal_ogg_bytes() -> bytes:
    # Minimal OggS header stub recognized by file checks
    return b"OggS\x00\x02" + b"\x00" * 22 + b"\x01\x1e\x01vorbis" + b"\x00" * 32


def _write_json(root: Path, rel: str, obj: object) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def _write_text(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def _write_bytes(root: Path, rel: str, data: bytes) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def _zip_dir(src_dir: Path, out_zip: Path) -> None:
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(src_dir).as_posix())


def build_sample_adventure(tmp_root: Path) -> Path:
    bp = tmp_root / "adventure_bp"
    rp = tmp_root / "adventure_rp"

    # Behavior Pack manifest (with JSONC comment to test JSONC parser too!)
    _write_text(
        bp,
        "manifest.json",
        """// Sample Adventure Behavior Pack manifest
{
  "format_version": 2,
  "header": {
    "name": "Ruby Adventure BP",
    "description": "Realistic Bedrock addon fixture with entities, blocks, items, recipes, animations, and scripts.",
    "uuid": "11111111-1111-4111-8111-111111111111",
    "version": [1, 0, 0],
    "min_engine_version": [1, 20, 80]
  },
  "modules": [
    {
      "type": "data",
      "uuid": "22222222-2222-4222-8222-222222222222",
      "version": [1, 0, 0]
    },
    {
      "type": "script",
      "language": "javascript",
      "uuid": "33333333-3333-4333-8333-333333333333",
      "entry": "scripts/main.js",
      "version": [1, 0, 0]
    }
  ],
  "metadata": {
    "authors": ["Bedrock2Java Test Suite"]
  }
}
""",
    )

    # Resource Pack manifest
    _write_json(
        rp,
        "manifest.json",
        {
            "format_version": 2,
            "header": {
                "name": "Ruby Adventure RP",
                "description": "Textures, models, animations, sounds, and UI for Ruby Adventure.",
                "uuid": "44444444-4444-4444-8444-444444444444",
                "version": [1, 0, 0],
                "min_engine_version": [1, 20, 80],
            },
            "modules": [
                {
                    "type": "resources",
                    "uuid": "55555555-5555-4555-8555-555555555555",
                    "version": [1, 0, 0],
                }
            ],
            "metadata": {"authors": ["Bedrock2Java Test Suite"]},
        },
    )

    # 2 Custom Entities (hostile ruby_golem + passive crystal_fox)
    _write_json(
        bp,
        "entities/ruby_golem.json",
        {
            "format_version": "1.20.80",
            "minecraft:entity": {
                "description": {"identifier": "ruby_adv:ruby_golem", "is_spawnable": True, "is_summonable": True},
                "components": {
                    "minecraft:type_family": {"family": ["ruby_golem", "monster"]},
                    "minecraft:health": {"value": 60, "max": 60},
                    "minecraft:movement": {"value": 0.24},
                    "minecraft:attack": {"damage": 7},
                    "minecraft:follow_range": {"value": 24},
                    "minecraft:knockback_resistance": {"value": 0.6},
                    "minecraft:collision_box": {"width": 1.1, "height": 2.2},
                    "minecraft:navigation.walk": {"can_path_over_water": True},
                    "minecraft:loot": {"table": "loot_tables/entities/ruby_golem.json"},
                    "minecraft:behavior.float": {"priority": 0},
                    "minecraft:behavior.melee_attack": {"priority": 2, "speed_multiplier": 1.1},
                    "minecraft:behavior.random_stroll": {"priority": 5, "speed_multiplier": 0.9},
                    "minecraft:behavior.look_at_player": {"priority": 6, "look_distance": 10.0},
                    "minecraft:behavior.random_look_around": {"priority": 7},
                    "minecraft:behavior.hurt_by_target": {"priority": 1},
                    "minecraft:behavior.nearest_attackable_target": {"priority": 2},
                },
            },
        },
    )
    _write_json(
        bp,
        "entities/crystal_fox.json",
        {
            "format_version": "1.20.80",
            "minecraft:entity": {
                "description": {"identifier": "ruby_adv:crystal_fox", "is_spawnable": True, "is_summonable": True},
                "components": {
                    "minecraft:type_family": {"family": ["crystal_fox", "mob"]},
                    "minecraft:health": {"value": 16, "max": 16},
                    "minecraft:movement": {"value": 0.32},
                    "minecraft:collision_box": {"width": 0.7, "height": 0.8},
                    "minecraft:navigation.walk": {"can_path_over_water": True},
                    "minecraft:behavior.float": {"priority": 0},
                    "minecraft:behavior.panic": {"priority": 1, "speed_multiplier": 1.35},
                    "minecraft:behavior.tempt": {"priority": 3, "speed_multiplier": 1.1},
                    "minecraft:behavior.random_stroll": {"priority": 5, "speed_multiplier": 1.0},
                    "minecraft:behavior.look_at_player": {"priority": 6, "look_distance": 8.0},
                    "minecraft:behavior.random_look_around": {"priority": 7},
                },
            },
        },
    )

    # 3 Custom Blocks (ruby_ore, crystal_lamp, pedestal_block)
    _write_json(
        bp,
        "blocks/ruby_ore.json",
        {
            "format_version": "1.20.80",
            "minecraft:block": {
                "description": {"identifier": "ruby_adv:ruby_ore"},
                "components": {
                    "minecraft:destructible_by_mining": {"seconds_to_destroy": 3.0},
                    "minecraft:destructible_by_explosion": {"explosion_resistance": 6.0},
                    "minecraft:loot": "loot_tables/blocks/ruby_ore.json",
                    "minecraft:material_instances": {
                        "*": {"texture": "ruby_ore", "render_method": "opaque"}
                    },
                },
            },
        },
    )
    _write_json(
        bp,
        "blocks/crystal_lamp.json",
        {
            "format_version": "1.20.80",
            "minecraft:block": {
                "description": {
                    "identifier": "ruby_adv:crystal_lamp",
                    "states": {"ruby_adv:lit": [True, False]},
                },
                "components": {
                    "minecraft:destructible_by_mining": {"seconds_to_destroy": 0.8},
                    "minecraft:light_emission": 14,
                    "minecraft:material_instances": {
                        "*": {"texture": "crystal_lamp", "render_method": "alpha_test"}
                    },
                },
            },
        },
    )
    _write_json(
        bp,
        "blocks/pedestal_block.json",
        {
            "format_version": "1.20.80",
            "minecraft:block": {
                "description": {"identifier": "ruby_adv:pedestal_block"},
                "components": {
                    "minecraft:destructible_by_mining": {"seconds_to_destroy": 2.0},
                    "minecraft:collision_box": {"origin": [-6, 0, -6], "size": [12, 14, 12]},
                    "minecraft:geometry": "geometry.pedestal_block",
                    "minecraft:on_interact": {},
                    "minecraft:material_instances": {
                        "*": {"texture": "pedestal_block", "render_method": "opaque"}
                    },
                },
            },
        },
    )

    # 4 Custom Items (ruby_gem, ruby_sword, berry_pie, ruby_helmet)
    _write_json(
        bp,
        "items/ruby_gem.json",
        {
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "ruby_adv:ruby_gem"},
                "components": {
                    "minecraft:icon": {"texture": "ruby_gem"},
                    "minecraft:max_stack_size": 64,
                    "minecraft:display_name": {"value": "Ruby Gem"},
                    "minecraft:lore": ["A shimmering gemstone from Bedrock."],
                },
            },
        },
    )
    _write_json(
        bp,
        "items/ruby_sword.json",
        {
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "ruby_adv:ruby_sword"},
                "components": {
                    "minecraft:icon": {"texture": "ruby_sword"},
                    "minecraft:hand_equipped": True,
                    "minecraft:durability": {"max_durability": 850},
                    "minecraft:damage": {"value": 8},
                    "minecraft:display_name": {"value": "Ruby Sword"},
                },
            },
        },
    )
    _write_json(
        bp,
        "items/berry_pie.json",
        {
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "ruby_adv:berry_pie"},
                "components": {
                    "minecraft:icon": {"texture": "berry_pie"},
                    "minecraft:max_stack_size": 16,
                    "minecraft:food": {"nutrition": 6, "saturation_modifier": 0.8, "can_always_eat": True},
                    "minecraft:display_name": {"value": "Ruby Berry Pie"},
                },
            },
        },
    )
    _write_json(
        bp,
        "items/ruby_helmet.json",
        {
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "ruby_adv:ruby_helmet"},
                "components": {
                    "minecraft:icon": {"texture": "ruby_helmet"},
                    "minecraft:durability": {"max_durability": 320},
                    "minecraft:wearable": {"slot": "slot.armor.head", "protection": 3},
                    "minecraft:display_name": {"value": "Ruby Helmet"},
                },
            },
        },
    )

    # 5 Recipes (shaped, shapeless, furnace, smithing, brewing)
    _write_json(
        bp,
        "recipes/ruby_sword.json",
        {
            "format_version": "1.20.10",
            "minecraft:recipe_shaped": {
                "description": {"identifier": "ruby_adv:ruby_sword_recipe"},
                "pattern": ["R", "R", "S"],
                "key": {
                    "R": {"item": "ruby_adv:ruby_gem"},
                    "S": {"item": "minecraft:stick"},
                },
                "result": {"item": "ruby_adv:ruby_sword", "count": 1},
            },
        },
    )
    _write_json(
        bp,
        "recipes/berry_pie.json",
        {
            "format_version": "1.20.10",
            "minecraft:recipe_shapeless": {
                "description": {"identifier": "ruby_adv:berry_pie_recipe"},
                "ingredients": [
                    {"item": "minecraft:sweet_berries"},
                    {"item": "minecraft:sugar"},
                    {"item": "minecraft:wheat"},
                ],
                "result": {"item": "ruby_adv:berry_pie", "count": 1},
            },
        },
    )
    _write_json(
        bp,
        "recipes/smelt_ruby_ore.json",
        {
            "format_version": "1.20.10",
            "minecraft:recipe_furnace": {
                "description": {"identifier": "ruby_adv:smelt_ruby_ore"},
                "tags": ["furnace", "blast_furnace"],
                "input": "ruby_adv:ruby_ore",
                "output": "ruby_adv:ruby_gem",
            },
        },
    )
    _write_json(
        bp,
        "recipes/smith_ruby_helmet.json",
        {
            "format_version": "1.20.10",
            "minecraft:recipe_smithing_transform": {
                "description": {"identifier": "ruby_adv:smith_ruby_helmet"},
                "template": "minecraft:netherite_upgrade_smithing_template",
                "base": "minecraft:iron_helmet",
                "addition": "ruby_adv:ruby_gem",
                "result": {"item": "ruby_adv:ruby_helmet", "count": 1},
            },
        },
    )
    _write_json(
        bp,
        "recipes/ruby_brew.json",
        {
            "format_version": "1.20.10",
            "minecraft:recipe_brewing_mix": {
                "description": {"identifier": "ruby_adv:ruby_swiftness_brew"},
                "input": "minecraft:potion_type:awkward",
                "reagent": "ruby_adv:ruby_gem",
                "output": "minecraft:potion_type:swiftness",
            },
        },
    )

    # Loot tables
    _write_json(
        bp,
        "loot_tables/blocks/ruby_ore.json",
        {
            "pools": [
                {
                    "rolls": 1,
                    "entries": [
                        {
                            "type": "item",
                            "name": "ruby_adv:ruby_gem",
                            "weight": 1,
                            "functions": [{"function": "set_count", "count": {"min": 1, "max": 2}}],
                        }
                    ],
                }
            ]
        },
    )
    _write_json(
        bp,
        "loot_tables/entities/ruby_golem.json",
        {
            "pools": [
                {
                    "rolls": 1,
                    "entries": [{"type": "item", "name": "ruby_adv:ruby_gem", "weight": 1}],
                }
            ]
        },
    )

    # Spawn rules
    _write_json(
        bp,
        "spawn_rules/ruby_golem.json",
        {
            "format_version": "1.8.0",
            "minecraft:spawn_rules": {
                "description": {"identifier": "ruby_adv:ruby_golem", "population_control": "monster"},
                "conditions": [
                    {
                        "minecraft:weight": {"default": 12},
                        "minecraft:herd": {"min_size": 1, "max_size": 2},
                        "minecraft:biome_filter": {"test": "has_biome_tag", "value": "mountain"},
                    }
                ],
            },
        },
    )

    # Functions
    _write_text(bp, "functions/greet.mcfunction", "say Welcome to Ruby Adventure!\n")

    # @minecraft/server Script
    _write_text(
        bp,
        "scripts/main.js",
        """import { world, system } from "@minecraft/server";

world.afterEvents.itemUse.subscribe((ev) => {
  ev.source.sendMessage("Ruby power activated!");
  ev.source.addEffect("speed", 100);
});

world.afterEvents.playerBreakBlock.subscribe((ev) => {
  ev.player.sendMessage("Block mined!");
});

system.runInterval(() => {
  // Periodic world tick effect (requires review in Java)
  world.sendMessage("Ruby pulse");
}, 200);
""",
    )

    # RP Client entities
    _write_json(
        rp,
        "entity/ruby_golem.entity.json",
        {
            "format_version": "1.10.0",
            "minecraft:client_entity": {
                "description": {
                    "identifier": "ruby_adv:ruby_golem",
                    "geometry": {"default": "geometry.ruby_golem"},
                    "textures": {"default": "textures/entity/ruby_golem"},
                    "animations": {
                        "walk": "animation.ruby_golem.walk",
                        "ctrl": "controller.animation.ruby_golem",
                    },
                }
            },
        },
    )
    _write_json(
        rp,
        "entity/crystal_fox.entity.json",
        {
            "format_version": "1.10.0",
            "minecraft:client_entity": {
                "description": {
                    "identifier": "ruby_adv:crystal_fox",
                    "geometry": {"default": "geometry.crystal_fox"},
                    "textures": {"default": "textures/entity/crystal_fox"},
                }
            },
        },
    )

    # RP Geometry models
    _write_json(
        rp,
        "models/entity/ruby_golem.geo.json",
        {
            "format_version": "1.12.0",
            "minecraft:geometry": [
                {
                    "description": {"identifier": "geometry.ruby_golem", "texture_width": 64, "texture_height": 64},
                    "bones": [
                        {"name": "body", "pivot": [0, 12, 0], "cubes": [{"origin": [-6, 10, -4], "size": [12, 14, 8], "uv": [0, 0]}]},
                        {"name": "head", "parent": "body", "pivot": [0, 24, 0], "cubes": [{"origin": [-4, 24, -4], "size": [8, 8, 8], "uv": [0, 22]}]},
                        {"name": "left_leg", "pivot": [-3, 10, 0], "cubes": [{"origin": [-5, 0, -2], "size": [4, 10, 4], "uv": [32, 0]}]},
                        {"name": "right_leg", "pivot": [3, 10, 0], "cubes": [{"origin": [1, 0, -2], "size": [4, 10, 4], "uv": [32, 14]}]},
                    ],
                }
            ],
        },
    )
    _write_json(
        rp,
        "models/entity/crystal_fox.geo.json",
        {
            "format_version": "1.12.0",
            "minecraft:geometry": [
                {
                    "description": {"identifier": "geometry.crystal_fox", "texture_width": 32, "texture_height": 32},
                    "bones": [
                        {"name": "body", "pivot": [0, 6, 0], "cubes": [{"origin": [-3, 4, -5], "size": [6, 5, 10], "uv": [0, 0]}]},
                        {"name": "head", "parent": "body", "pivot": [0, 7, -5], "cubes": [{"origin": [-3, 5, -9], "size": [6, 5, 4], "uv": [0, 15]}]},
                    ],
                }
            ],
        },
    )
    _write_json(
        rp,
        "models/blocks/pedestal_block.geo.json",
        {
            "format_version": "1.12.0",
            "minecraft:geometry": [
                {
                    "description": {"identifier": "geometry.pedestal_block", "texture_width": 32, "texture_height": 32},
                    "bones": [
                        {"name": "base", "pivot": [0, 0, 0], "cubes": [{"origin": [-6, 0, -6], "size": [12, 3, 12], "uv": [0, 0]}]},
                        {"name": "pillar", "pivot": [0, 3, 0], "cubes": [{"origin": [-3, 3, -3], "size": [6, 9, 6], "uv": [0, 15]}]},
                        {"name": "top", "pivot": [0, 12, 0], "cubes": [{"origin": [-5, 12, -5], "size": [10, 2, 10], "uv": [0, 0]}]},
                    ],
                }
            ],
        },
    )

    # RP Animations & Animation Controllers
    _write_json(
        rp,
        "animations/ruby_golem.animation.json",
        {
            "format_version": "1.8.0",
            "animations": {
                "animation.ruby_golem.walk": {
                    "loop": True,
                    "animation_length": 1.0,
                    "bones": {
                        "left_leg": {"rotation": ["math.sin(query.anim_time * 360) * 30", 0, 0]},
                        "right_leg": {"rotation": ["math.sin(query.anim_time * 360 + 180) * 30", 0, 0]},
                    },
                }
            },
        },
    )
    _write_json(
        rp,
        "animation_controllers/ruby_golem.animation_controllers.json",
        {
            "format_version": "1.10.0",
            "animation_controllers": {
                "controller.animation.ruby_golem": {
                    "initial_state": "default",
                    "states": {
                        "default": {"animations": ["walk"], "transitions": [{"attack": "query.is_moving"}]}
                    },
                }
            },
        },
    )

    # RP Texture maps & PNGs
    _write_json(
        rp,
        "textures/terrain_texture.json",
        {
            "texture_data": {
                "ruby_ore": {"textures": "textures/blocks/ruby_ore"},
                "crystal_lamp": {"textures": "textures/blocks/crystal_lamp"},
                "pedestal_block": {"textures": "textures/blocks/pedestal_block"},
            }
        },
    )
    _write_json(
        rp,
        "textures/item_texture.json",
        {
            "texture_data": {
                "ruby_gem": {"textures": "textures/items/ruby_gem"},
                "ruby_sword": {"textures": "textures/items/ruby_sword"},
                "berry_pie": {"textures": "textures/items/berry_pie"},
                "ruby_helmet": {"textures": "textures/items/ruby_helmet"},
            }
        },
    )
    _write_bytes(rp, "pack_icon.png", _png_bytes((64, 64), (30, 12, 24, 255), (225, 45, 90, 255)))
    _write_bytes(rp, "textures/blocks/ruby_ore.png", _png_bytes((16, 16), (110, 110, 115, 255), (220, 35, 75, 255)))
    _write_bytes(rp, "textures/blocks/crystal_lamp.png", _png_bytes((16, 16), (40, 200, 220, 220), (190, 255, 255, 255)))
    _write_bytes(rp, "textures/blocks/pedestal_block.png", _png_bytes((16, 16), (70, 65, 80, 255), (170, 140, 220, 255)))
    _write_bytes(rp, "textures/items/ruby_gem.png", _png_bytes((16, 16), (0, 0, 0, 0), (230, 40, 80, 255)))
    _write_bytes(rp, "textures/items/ruby_sword.png", _png_bytes((16, 16), (0, 0, 0, 0), (255, 75, 110, 255)))
    _write_bytes(rp, "textures/items/berry_pie.png", _png_bytes((16, 16), (0, 0, 0, 0), (190, 50, 95, 255)))
    _write_bytes(rp, "textures/items/ruby_helmet.png", _png_bytes((16, 16), (0, 0, 0, 0), (210, 30, 70, 255)))
    _write_bytes(rp, "textures/entity/ruby_golem.png", _png_bytes((64, 64), (100, 90, 95, 255), (220, 40, 80, 255)))
    _write_bytes(rp, "textures/entity/crystal_fox.png", _png_bytes((32, 32), (80, 190, 230, 255), (220, 250, 255, 255)))
    _write_bytes(rp, "textures/particle/ruby_spark.png", _png_bytes((8, 8), (0, 0, 0, 0), (255, 120, 160, 255)))

    # RP Sounds
    _write_json(
        rp,
        "sounds/sound_definitions.json",
        {
            "format_version": "1.14.0",
            "sound_definitions": {
                "ruby_adv.golem_step": {
                    "category": "hostile",
                    "sounds": ["sounds/mob/golem_step"],
                }
            },
        },
    )
    _write_bytes(rp, "sounds/mob/golem_step.ogg", _minimal_ogg_bytes())

    # RP Particles
    _write_json(
        rp,
        "particles/ruby_spark.particle.json",
        {
            "format_version": "1.10.0",
            "particle_effect": {
                "description": {
                    "identifier": "ruby_adv:ruby_spark",
                    "basic_render_parameters": {"texture": "textures/particle/ruby_spark"},
                }
            },
        },
    )

    # RP UI definition (intentionally unsupported in auto-converter)
    _write_json(
        rp,
        "ui/ruby_hud.json",
        {"namespace": "ruby_hud", "panel": {"type": "panel"}},
    )

    # RP Lang
    _write_text(
        rp,
        "texts/en_US.lang",
        """tile.ruby_adv:ruby_ore.name=Ruby Ore
tile.ruby_adv:crystal_lamp.name=Crystal Lamp
tile.ruby_adv:pedestal_block.name=Ruby Pedestal
item.ruby_adv:ruby_gem.name=Ruby Gem
item.ruby_adv:ruby_sword.name=Ruby Sword
item.ruby_adv:berry_pie.name=Ruby Berry Pie
item.ruby_adv:ruby_helmet.name=Ruby Helmet
entity.ruby_adv:ruby_golem.name=Ruby Golem
entity.ruby_adv:crystal_fox.name=Crystal Fox
""",
    )

    # Package as .mcaddon containing two nested .mcpack archives
    bp_pack = tmp_root / "ruby_adventure_bp.mcpack"
    rp_pack = tmp_root / "ruby_adventure_rp.mcpack"
    _zip_dir(bp, bp_pack)
    _zip_dir(rp, rp_pack)

    out_mcaddon = FIXTURES_DIR / "sample_adventure.mcaddon"
    with zipfile.ZipFile(out_mcaddon, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(bp_pack, arcname="ruby_adventure_bp.mcpack")
        zf.write(rp_pack, arcname="ruby_adventure_rp.mcpack")

    # Also build minimal_items.mcpack
    out_minimal = FIXTURES_DIR / "minimal_items.mcpack"
    mini_dir = tmp_root / "mini_pack"
    _write_json(
        mini_dir,
        "manifest.json",
        {
            "format_version": 2,
            "header": {
                "name": "Minimal Gem Pack",
                "description": "Single mcpack fixture",
                "uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                "version": [1, 0, 0],
            },
            "modules": [{"type": "data", "uuid": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "version": [1, 0, 0]}],
        },
    )
    _write_json(
        mini_dir,
        "items/sapphire.json",
        {
            "format_version": "1.20.80",
            "minecraft:item": {
                "description": {"identifier": "mini:sapphire"},
                "components": {"minecraft:icon": {"texture": "sapphire"}, "minecraft:max_stack_size": 64},
            },
        },
    )
    _zip_dir(mini_dir, out_minimal)

    # Also build extracted_pack directory fixture
    extracted_dir = FIXTURES_DIR / "extracted_pack"
    if extracted_dir.exists():
        shutil.rmtree(extracted_dir)
    shutil.copytree(mini_dir, extracted_dir)

    return out_mcaddon


def main() -> None:
    tmp = FIXTURES_DIR / "_tmp_build"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        out = build_sample_adventure(tmp)
        print(f"Built fixture: {out}")
        print(f"Built fixture: {FIXTURES_DIR / 'minimal_items.mcpack'}")
        print(f"Built fixture: {FIXTURES_DIR / 'extracted_pack'}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
