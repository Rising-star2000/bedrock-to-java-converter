"""Bedrock entity converter combining BP entities, RP client_entity, spawn rules, and animations."""

from __future__ import annotations

from typing import Any, Dict, List

from converter.bedrock_parser.manifest import sanitize_identifier, to_pascal_case
from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.feature_detector.detector import PARTIAL_ENTITY_COMPONENTS, SUPPORTED_ENTITY_COMPONENTS
from converter.models import (
    ConversionIssue,
    EntityGoalIR,
    EntityIR,
    EntitySpawnRuleIR,
    JavaModIR,
)


def _humanize(identifier_path: str) -> str:
    return identifier_path.replace("_", " ").title()


def _map_ai_goals(comps: Dict[str, Any]) -> List[EntityGoalIR]:
    goals: List[EntityGoalIR] = []

    def prio(comp: Any, default: int) -> int:
        if isinstance(comp, dict) and isinstance(comp.get("priority"), (int, float)):
            return int(comp["priority"])
        return default

    def speed(comp: Any, default: float = 1.0) -> float:
        if isinstance(comp, dict):
            for key in ("speed_multiplier", "speed"):
                if isinstance(comp.get(key), (int, float)):
                    return float(comp[key])
        return default

    if "minecraft:behavior.float" in comps:
        goals.append(EntityGoalIR(prio(comps["minecraft:behavior.float"], 0), "goal", "minecraft:behavior.float", "new FloatGoal(this)"))
    if "minecraft:behavior.panic" in comps:
        c = comps["minecraft:behavior.panic"]
        goals.append(EntityGoalIR(prio(c, 1), "goal", "minecraft:behavior.panic", f"new PanicGoal(this, {speed(c, 1.25):.2f}D)"))
    if "minecraft:behavior.leap_at_target" in comps:
        c = comps["minecraft:behavior.leap_at_target"]
        yd = float(c.get("yd", 0.4)) if isinstance(c, dict) else 0.4
        goals.append(EntityGoalIR(prio(c, 2), "goal", "minecraft:behavior.leap_at_target", f"new LeapAtTargetGoal(this, {yd:.2f}F)"))
    if "minecraft:behavior.melee_attack" in comps:
        c = comps["minecraft:behavior.melee_attack"]
        goals.append(EntityGoalIR(prio(c, 3), "goal", "minecraft:behavior.melee_attack", f"new MeleeAttackGoal(this, {speed(c, 1.1):.2f}D, true)"))
    if "minecraft:behavior.breed" in comps:
        c = comps["minecraft:behavior.breed"]
        goals.append(EntityGoalIR(prio(c, 3), "goal", "minecraft:behavior.breed", f"new BreedGoal(this, {speed(c, 1.0):.2f}D)"))
    if "minecraft:behavior.tempt" in comps:
        c = comps["minecraft:behavior.tempt"]
        goals.append(EntityGoalIR(prio(c, 4), "goal", "minecraft:behavior.tempt", f"new TemptGoal(this, {speed(c, 1.1):.2f}D, stack -> stack.is(Items.WHEAT), false)"))
    if "minecraft:behavior.follow_parent" in comps:
        c = comps["minecraft:behavior.follow_parent"]
        goals.append(EntityGoalIR(prio(c, 5), "goal", "minecraft:behavior.follow_parent", f"new FollowParentGoal(this, {speed(c, 1.1):.2f}D)"))
    if "minecraft:behavior.avoid_mob_type" in comps:
        c = comps["minecraft:behavior.avoid_mob_type"]
        goals.append(EntityGoalIR(prio(c, 3), "goal", "minecraft:behavior.avoid_mob_type", f"new AvoidEntityGoal<>(this, Player.class, 6.0F, {speed(c, 1.0):.2f}D, 1.2D)"))
    if "minecraft:behavior.random_stroll" in comps:
        c = comps["minecraft:behavior.random_stroll"]
        goals.append(EntityGoalIR(prio(c, 6), "goal", "minecraft:behavior.random_stroll", f"new WaterAvoidingRandomStrollGoal(this, {speed(c, 1.0):.2f}D)"))
    if "minecraft:behavior.look_at_player" in comps:
        c = comps["minecraft:behavior.look_at_player"]
        dist = float(c.get("look_distance", 8.0)) if isinstance(c, dict) else 8.0
        goals.append(EntityGoalIR(prio(c, 7), "goal", "minecraft:behavior.look_at_player", f"new LookAtPlayerGoal(this, Player.class, {dist:.1f}F)"))
    if "minecraft:behavior.random_look_around" in comps:
        c = comps["minecraft:behavior.random_look_around"]
        goals.append(EntityGoalIR(prio(c, 8), "goal", "minecraft:behavior.random_look_around", "new RandomLookAroundGoal(this)"))

    # Target goals
    if "minecraft:behavior.hurt_by_target" in comps:
        c = comps["minecraft:behavior.hurt_by_target"]
        goals.append(EntityGoalIR(prio(c, 1), "target", "minecraft:behavior.hurt_by_target", "new HurtByTargetGoal(this)"))
    if "minecraft:behavior.nearest_attackable_target" in comps:
        c = comps["minecraft:behavior.nearest_attackable_target"]
        goals.append(EntityGoalIR(prio(c, 2), "target", "minecraft:behavior.nearest_attackable_target", "new NearestAttackableTargetGoal<>(this, Player.class, true)"))

    # Guarantee sane defaults if no goals specified
    if not any(g.goal_type == "goal" for g in goals):
        goals.extend([
            EntityGoalIR(0, "goal", "default_float", "new FloatGoal(this)"),
            EntityGoalIR(5, "goal", "default_stroll", "new WaterAvoidingRandomStrollGoal(this, 1.0D)"),
            EntityGoalIR(6, "goal", "default_look", "new LookAtPlayerGoal(this, Player.class, 8.0F)"),
            EntityGoalIR(7, "goal", "default_look_around", "new RandomLookAroundGoal(this)"),
        ])

    goals.sort(key=lambda g: (g.goal_type, g.priority))
    return goals


def _parse_client_entity_map(addon: BedrockAddon) -> Dict[str, Dict[str, Any]]:
    mapping: Dict[str, Dict[str, Any]] = {}
    for asset in addon.rp_entities:
        data = asset.data if isinstance(asset.data, dict) else {}
        ce = data.get("minecraft:client_entity")
        if not isinstance(ce, dict):
            continue
        desc = ce.get("description") or {}
        ident = desc.get("identifier")
        if ident:
            mapping[str(ident)] = desc
    return mapping


def _parse_spawn_rule_map(addon: BedrockAddon) -> Dict[str, EntitySpawnRuleIR]:
    mapping: Dict[str, EntitySpawnRuleIR] = {}
    for asset in addon.spawn_rules:
        data = asset.data if isinstance(asset.data, dict) else {}
        sr = data.get("minecraft:spawn_rules")
        if not isinstance(sr, dict):
            continue
        desc = sr.get("description") or {}
        ident = str(desc.get("identifier") or "")
        if not ident:
            continue
        pop = str(desc.get("population_control") or "animal").lower()
        cat = "MONSTER" if pop == "monster" else ("WATER_CREATURE" if pop == "water_animal" else "CREATURE")
        weight = 10
        mn, mx = 1, 3
        biome_tag = "minecraft:is_overworld"
        conditions = sr.get("conditions") or []
        if isinstance(conditions, list) and conditions:
            c0 = conditions[0] if isinstance(conditions[0], dict) else {}
            if isinstance(c0.get("minecraft:weight"), dict):
                weight = int(c0["minecraft:weight"].get("default") or 10)
            if isinstance(c0.get("minecraft:herd"), dict):
                mn = int(c0["minecraft:herd"].get("min_size") or 1)
                mx = int(c0["minecraft:herd"].get("max_size") or 3)
            bf = c0.get("minecraft:biome_filter")
            if isinstance(bf, dict) and bf.get("value"):
                bval = str(bf["value"]).lower()
                if "forest" in bval:
                    biome_tag = "minecraft:is_forest"
                elif "mountain" in bval or "hill" in bval:
                    biome_tag = "minecraft:is_mountain"
                elif "nether" in bval:
                    biome_tag = "minecraft:is_nether"
                elif "jungle" in bval:
                    biome_tag = "minecraft:is_jungle"
        mapping[ident] = EntitySpawnRuleIR(
            weight=max(1, weight),
            min_group_size=max(1, mn),
            max_group_size=max(mn, mx),
            biome_tag=biome_tag,
            category=cat,
        )
    return mapping


def convert_entities(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Convert Bedrock BP entities merged with RP client entities, animations, and spawn rules."""
    client_map = _parse_client_entity_map(addon)
    spawn_map = _parse_spawn_rule_map(addon)
    anim_by_id = {a.identifier: a for a in mod_ir.animations}
    ac_by_id = {ac.identifier: ac for ac in mod_ir.animation_controllers}
    seen_ids: set[str] = set()

    for asset in addon.bp_entities:
        data = asset.data if isinstance(asset.data, dict) else {}
        ent = data.get("minecraft:entity")
        if not isinstance(ent, dict):
            continue
        desc = ent.get("description") or {}
        raw_id = str(desc.get("identifier") or asset.path.stem)
        _, ent_path = sanitize_identifier(raw_id, mod_ir.mod_id)
        if ent_path in seen_ids:
            continue
        seen_ids.add(ent_path)

        comps = ent.get("components") or {}
        if not isinstance(comps, dict):
            comps = {}

        # Lang entry
        lang_key = f"entity.{mod_ir.mod_id}.{ent_path}"
        display_name = mod_ir.lang_entries.get(lang_key) or _humanize(ent_path)
        mod_ir.lang_entries.setdefault(lang_key, display_name)

        # Collision dimensions
        col = comps.get("minecraft:collision_box") or {}
        width = float(col.get("width", 0.6)) if isinstance(col, dict) else 0.6
        height = float(col.get("height", 1.8)) if isinstance(col, dict) else 1.8

        # Attributes
        health_comp = comps.get("minecraft:health") or {}
        max_health = float(health_comp.get("max") or health_comp.get("value") or 20.0) if isinstance(health_comp, dict) else 20.0
        move_comp = comps.get("minecraft:movement") or {}
        movement_speed = float(move_comp.get("value", 0.25)) if isinstance(move_comp, dict) else 0.25
        atk_comp = comps.get("minecraft:attack") or {}
        attack_damage = float(atk_comp.get("damage", 2.0)) if isinstance(atk_comp, dict) else 2.0
        follow_comp = comps.get("minecraft:follow_range") or {}
        follow_range = float(follow_comp.get("value", 16.0)) if isinstance(follow_comp, dict) else 16.0
        kb_comp = comps.get("minecraft:knockback_resistance") or {}
        kb_res = float(kb_comp.get("value", 0.0)) if isinstance(kb_comp, dict) else 0.0
        scale_comp = comps.get("minecraft:scale") or {}
        scale = float(scale_comp.get("value", 1.0)) if isinstance(scale_comp, dict) else 1.0

        # Navigation
        navigation = "walk"
        if "minecraft:navigation.fly" in comps:
            navigation = "fly"
        elif "minecraft:navigation.swim" in comps:
            navigation = "swim"

        # Hostility / class classification
        families = []
        tf = comps.get("minecraft:type_family")
        if isinstance(tf, dict):
            families = [str(f).lower() for f in (tf.get("family") or [])]
        is_hostile = (
            "monster" in families
            or "undead" in families
            or "minecraft:behavior.nearest_attackable_target" in comps
        )
        base_class = "Monster" if is_hostile else "PathfinderMob"
        mob_category = "MONSTER" if is_hostile else ("WATER_CREATURE" if navigation == "swim" else "CREATURE")

        # AI Goals
        goals = _map_ai_goals(comps)
        # Note: BreedGoal requires Animal; if base_class is PathfinderMob, replace BreedGoal/FollowParentGoal safely.
        if base_class != "Animal":
            filtered_goals: List[EntityGoalIR] = []
            for g in goals:
                if g.bedrock_name in ("minecraft:behavior.breed", "minecraft:behavior.follow_parent"):
                    mod_ir.issues.append(
                        ConversionIssue(
                            category="Entities",
                            feature_id=raw_id,
                            severity="info",
                            bedrock_component=g.bedrock_name,
                            message=f"'{g.bedrock_name}' skipped on PathfinderMob/Monster base class for '{raw_id}'; extend Animal to enable breeding.",
                        )
                    )
                    continue
                filtered_goals.append(g)
            goals = filtered_goals

        # Loot table
        loot_path = None
        loot_comp = comps.get("minecraft:loot")
        if isinstance(loot_comp, dict) and loot_comp.get("table"):
            loot_path = str(loot_comp["table"]).replace("\\", "/")

        # Equipment
        equip_items: List[str] = []
        equip_comp = comps.get("minecraft:equipment")
        if isinstance(equip_comp, dict) and equip_comp.get("table"):
            equip_items.append(str(equip_comp["table"]))

        # Merge RP client entity (geometry, texture, animations)
        ce_desc = client_map.get(raw_id) or {}
        geom_ir = None
        geoms_map = ce_desc.get("geometry") or {}
        if isinstance(geoms_map, dict) and geoms_map:
            default_gid = str(geoms_map.get("default") or next(iter(geoms_map.values())))
            geom_ir = mod_ir.geometries.get(default_gid)
            if geom_ir:
                mod_ir.geckolib_files[f"geo/{ent_path}.geo.json"] = {
                    "format_version": "1.12.0",
                    "minecraft:geometry": [geom_ir.raw] if geom_ir.raw else [],
                }

        tex_rel_path = f"textures/entity/{ent_path}.png"
        tex_map = ce_desc.get("textures") or {}
        if isinstance(tex_map, dict) and tex_map:
            default_tex = str(tex_map.get("default") or next(iter(tex_map.values()))).replace("\\", "/")
            if not default_tex.endswith(".png"):
                default_tex += ".png"
            tex_rel_path = default_tex.lower()

        linked_anims = []
        linked_ctrls = []
        anims_map = ce_desc.get("animations") or {}
        if isinstance(anims_map, dict):
            for _alias, aid in anims_map.items():
                aid_str = str(aid)
                if aid_str in anim_by_id:
                    linked_anims.append(anim_by_id[aid_str])
                elif aid_str in ac_by_id:
                    linked_ctrls.append(ac_by_id[aid_str])

        spawn_rule = spawn_map.get(raw_id)

        # Component support accounting
        unsupported: List[str] = []
        support_level = "supported"
        for cname in sorted(comps.keys()):
            if cname in SUPPORTED_ENTITY_COMPONENTS:
                continue
            unsupported.append(cname)
            support_level = "partial"
            hint = PARTIAL_ENTITY_COMPONENTS.get(cname, "Implement equivalent behavior manually in the entity Java class.")
            mod_ir.issues.append(
                ConversionIssue(
                    category="Entities",
                    feature_id=raw_id,
                    severity="warning",
                    bedrock_component=cname,
                    message=f"Entity '{raw_id}' component '{cname}' is partially converted or unsupported.",
                    suggestion=hint,
                )
            )

        pascal = to_pascal_case(ent_path)
        is_rideable = "minecraft:rideable" in comps
        color_hash = sum((idx + 1) * ord(ch) for idx, ch in enumerate(ent_path))
        palette = [
            (0x3B82F6, 0xDBEAFE), (0xEF4444, 0xFEE2E2), (0x10B981, 0xD1FAE5),
            (0xF59E0B, 0xFEF3C7), (0x8B5CF6, 0xEDE9FE), (0xEC4899, 0xFCE7F3),
            (0x06B6D4, 0xCFFAFE), (0x84CC16, 0xECFCCB),
        ]
        egg_primary, egg_secondary = palette[color_hash % len(palette)]
        mod_ir.lang_entries.setdefault(f"item.{mod_ir.mod_id}.{ent_path}_spawn_egg", f"{display_name} Spawn Egg")

        mod_ir.entities.append(
            EntityIR(
                id=ent_path,
                class_name=f"{pascal}Entity",
                model_class_name=f"{pascal}Model",
                renderer_class_name=f"{pascal}Renderer",
                display_name=display_name,
                base_class=base_class,  # type: ignore[arg-type]
                mob_category=mob_category,  # type: ignore[arg-type]
                width=max(0.2, width),
                height=max(0.2, height),
                max_health=max(1.0, max_health),
                movement_speed=max(0.05, movement_speed),
                attack_damage=max(0.0, attack_damage),
                follow_range=max(4.0, follow_range),
                knockback_resistance=max(0.0, min(1.0, kb_res)),
                scale=max(0.1, scale),
                navigation=navigation,  # type: ignore[arg-type]
                is_hostile=is_hostile,
                is_rideable=is_rideable,
                egg_primary_color=egg_primary,
                egg_secondary_color=egg_secondary,
                goals=goals,
                geometry=geom_ir,
                texture_rel_path=tex_rel_path,
                animations=linked_anims,
                animation_controllers=linked_ctrls,
                spawn_rule=spawn_rule,
                loot_table_path=loot_path,
                equipment_items=equip_items,
                support_level=support_level,  # type: ignore[arg-type]
                unsupported_components=unsupported,
            )
        )

    # Validate & auto-link placement items after all entities are registered
    entity_ids = {e.id for e in mod_ir.entities}
    block_ids = {b.id for b in mod_ir.blocks}
    for item in mod_ir.items:
        if item.places_entity_id and item.places_entity_id not in entity_ids:
            item.places_entity_id = None
        if item.places_block_id and item.places_block_id not in block_ids:
            item.places_block_id = None
        if (
            not item.places_entity_id
            and not item.places_block_id
            and item.item_kind == "basic"
            and item.id in entity_ids
        ):
            item.places_entity_id = item.id
        if item.places_entity_id or item.places_block_id:
            item.requires_custom_class = True
        else:
            item.requires_custom_class = bool(item.lore) or item.has_custom_use

