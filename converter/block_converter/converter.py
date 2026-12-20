"""Bedrock custom block converter to Java BlockIR."""

from __future__ import annotations

from typing import Any, Dict, List

from converter.asset_converter.converter import bedrock_geometry_to_java_block_model, resolve_texture_key
from converter.bedrock_parser.manifest import sanitize_identifier, to_pascal_case
from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.feature_detector.detector import PARTIAL_BLOCK_COMPONENTS, SUPPORTED_BLOCK_COMPONENTS
from converter.models import BlockIR, BlockStatePropIR, ConversionIssue, JavaModIR


def _humanize(identifier_path: str) -> str:
    return identifier_path.replace("_", " ").title()


def _parse_collision_box(comp_val: Any) -> tuple[bool, tuple[float, float, float, float, float, float] | None]:
    if comp_val is False:
        return False, None
    if comp_val is True or comp_val is None:
        return True, None
    if isinstance(comp_val, dict):
        origin = comp_val.get("origin") or [-8, 0, -8]
        size = comp_val.get("size") or [16, 16, 16]
        if len(origin) >= 3 and len(size) >= 3:
            ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
            sx, sy, sz = float(size[0]), float(size[1]), float(size[2])
            min_x = max(0.0, min(16.0, ox + 8.0))
            min_y = max(0.0, min(16.0, oy))
            min_z = max(0.0, min(16.0, oz + 8.0))
            max_x = max(min_x + 0.1, min(16.0, ox + sx + 8.0))
            max_y = max(min_y + 0.1, min(16.0, oy + sy))
            max_z = max(min_z + 0.1, min(16.0, oz + sz + 8.0))
            return True, (round(min_x, 3), round(min_y, 3), round(min_z, 3), round(max_x, 3), round(max_y, 3), round(max_z, 3))
    return True, None


def _parse_block_states(desc: Dict[str, Any]) -> List[BlockStatePropIR]:
    props: List[BlockStatePropIR] = []
    states = desc.get("states") or {}
    if not isinstance(states, dict):
        return props
    for raw_name, raw_vals in states.items():
        clean_name = raw_name.split(":")[-1].lower().replace("-", "_")
        if isinstance(raw_vals, list) and raw_vals:
            if all(isinstance(v, bool) for v in raw_vals):
                props.append(BlockStatePropIR(clean_name, "boolean", bool(raw_vals[0]), [False, True]))
            elif all(isinstance(v, int) for v in raw_vals):
                props.append(BlockStatePropIR(clean_name, "integer", int(raw_vals[0]), [min(raw_vals), max(raw_vals)]))
        elif isinstance(raw_vals, dict) and "values" in raw_vals:
            vrange = raw_vals["values"]
            if isinstance(vrange, dict) and "min" in vrange and "max" in vrange:
                mn, mx = int(vrange["min"]), int(vrange["max"])
                props.append(BlockStatePropIR(clean_name, "integer", mn, [mn, mx]))
    return props


def convert_blocks(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Translate Bedrock BP block definitions into Java BlockIR objects."""
    seen_ids: set[str] = set()

    for asset in addon.bp_blocks:
        data = asset.data if isinstance(asset.data, dict) else {}
        blk = data.get("minecraft:block")
        if not isinstance(blk, dict):
            continue
        desc = blk.get("description") or {}
        raw_id = str(desc.get("identifier") or asset.path.stem)
        _, block_path = sanitize_identifier(raw_id, mod_ir.mod_id)
        if block_path in seen_ids:
            continue
        seen_ids.add(block_path)

        comps = blk.get("components") or {}
        if not isinstance(comps, dict):
            comps = {}

        # Lang entry
        lang_key = f"block.{mod_ir.mod_id}.{block_path}"
        display_name = mod_ir.lang_entries.get(lang_key) or _humanize(block_path)
        mod_ir.lang_entries.setdefault(lang_key, display_name)

        # Hardness / mining
        hardness = 1.5
        mining = comps.get("minecraft:destructible_by_mining")
        if mining is False:
            hardness = -1.0
        elif isinstance(mining, dict):
            hardness = float(mining.get("seconds_to_destroy", 1.5))

        # Resistance / explosion
        resistance = 6.0
        explosion = comps.get("minecraft:destructible_by_explosion")
        if explosion is False:
            resistance = 3600000.0
        elif isinstance(explosion, dict):
            resistance = float(explosion.get("explosion_resistance", 6.0))

        # Light emission
        light_level = max(0, min(15, int(comps.get("minecraft:light_emission") or 0)))

        # Collision box
        has_collision, collision_box = _parse_collision_box(comps.get("minecraft:collision_box"))

        # Material instances & render layer
        textures: Dict[str, str] = {}
        render_layer = "solid"
        mat_inst = comps.get("minecraft:material_instances")
        if isinstance(mat_inst, dict):
            for face_key, mat in mat_inst.items():
                if not isinstance(mat, dict):
                    continue
                tex_key = str(mat.get("texture") or block_path)
                resolved = resolve_texture_key(tex_key, addon.terrain_texture_map, "block") or f"block/{block_path}"
                textures[face_key] = f"{mod_ir.mod_id}:{resolved}"
                rm = str(mat.get("render_method") or "opaque").lower()
                if rm in ("alpha_test", "alpha_test_single_sided"):
                    render_layer = "cutout"
                elif rm == "blend":
                    render_layer = "translucent"
        if "*" not in textures:
            default_tex = resolve_texture_key(block_path, addon.terrain_texture_map, "block") or f"block/{block_path}"
            textures["*"] = f"{mod_ir.mod_id}:{default_tex}"

        # Custom geometry
        geom_id = None
        custom_model_json = None
        geom_comp = comps.get("minecraft:geometry")
        if isinstance(geom_comp, str):
            geom_id = geom_comp
        elif isinstance(geom_comp, dict) and geom_comp.get("identifier"):
            geom_id = str(geom_comp["identifier"])

        if geom_id and geom_id != "minecraft:geometry.full_block":
            geom_ir = mod_ir.geometries.get(geom_id)
            if geom_ir:
                custom_model_json = bedrock_geometry_to_java_block_model(
                    geom_ir, textures["*"], mod_ir.issues, raw_id
                )
            else:
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Blocks",
                        feature_id=raw_id,
                        severity="warning",
                        bedrock_component="minecraft:geometry",
                        message=f"Block '{raw_id}' references geometry '{geom_id}' which was not found in RP models/; using cube_all fallback.",
                    )
                )

        # Block states
        state_props = _parse_block_states(desc)

        # Interaction behavior
        has_interaction = any(k in comps for k in ("minecraft:on_interact", "minecraft:custom_components"))

        # Loot table path
        loot_path = None
        loot_comp = comps.get("minecraft:loot")
        if isinstance(loot_comp, str):
            loot_path = loot_comp.replace("\\", "/")
            if loot_path.startswith("loot_tables/"):
                loot_path = loot_path[len("loot_tables/"):]

        # Track partial/unsupported components
        unsupported: List[str] = []
        support_level = "supported"
        for cname in sorted(comps.keys()):
            if cname in SUPPORTED_BLOCK_COMPONENTS:
                continue
            if cname in PARTIAL_BLOCK_COMPONENTS:
                unsupported.append(cname)
                support_level = "partial"
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Blocks",
                        feature_id=raw_id,
                        severity="warning",
                        bedrock_component=cname,
                        message=f"Block '{raw_id}' component '{cname}' is partially converted.",
                        suggestion=PARTIAL_BLOCK_COMPONENTS[cname],
                    )
                )
            else:
                unsupported.append(cname)
                support_level = "partial"
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Blocks",
                        feature_id=raw_id,
                        severity="warning",
                        bedrock_component=cname,
                        message=f"Block '{raw_id}' uses unsupported component '{cname}'.",
                        suggestion="Implement equivalent behavior manually in the generated Block subclass.",
                    )
                )

        requires_custom = bool(collision_box) or bool(state_props) or has_interaction

        mod_ir.blocks.append(
            BlockIR(
                id=block_path,
                class_name=f"{to_pascal_case(block_path)}Block",
                display_name=display_name,
                hardness=hardness,
                resistance=resistance,
                light_level=light_level,
                has_collision=has_collision,
                collision_box=collision_box,
                render_layer=render_layer,
                textures=textures,
                geometry_id=geom_id,
                custom_model_json=custom_model_json,
                state_properties=state_props,
                has_interaction=has_interaction,
                requires_custom_class=requires_custom,
                loot_table_path=loot_path,
                support_level=support_level,
                unsupported_components=unsupported,
            )
        )
