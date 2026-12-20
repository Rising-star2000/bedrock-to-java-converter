"""Bedrock addon feature detector covering all 17 pack categories and components."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from converter.bedrock_parser.pack_loader import BedrockAddon


# Component support classifications for honest pre-conversion reporting.
SUPPORTED_ITEM_COMPONENTS = {
    "minecraft:icon": "Mapped to Java item model & texture",
    "minecraft:display_name": "Mapped to assets/<modid>/lang/en_us.json",
    "minecraft:lore": "Mapped to Item.appendHoverText tooltip",
    "minecraft:max_stack_size": "Mapped to Item.Properties().stacksTo(...)",
    "minecraft:durability": "Mapped to Item.Properties().durability(...)",
    "minecraft:food": "Mapped to FoodProperties.Builder()",
    "minecraft:damage": "Mapped to SwordItem / tool attack damage",
    "minecraft:digger": "Mapped to Pickaxe/Axe/Shovel/Hoe item subclass",
    "minecraft:wearable": "Mapped to ArmorItem equipment slot",
    "minecraft:armor": "Mapped to ArmorItem defense attribute",
    "minecraft:hand_equipped": "Mapped to item/handheld parent model",
    "minecraft:foil": "Supported via glint metadata note",
    "minecraft:glint": "Supported via glint metadata note",
    "minecraft:rarity": "Mapped to Item.Properties().rarity(Rarity.*)",
    "minecraft:entity_placer": "Mapped to right-click entity spawner Item.useOn()",
    "minecraft:block_placer": "Mapped to right-click block placement Item.useOn()",
}

PARTIAL_ITEM_COMPONENTS = {
    "minecraft:on_use": "Generates custom Item subclass use() stub for review",
    "minecraft:custom_components": "Custom JS component requires manual Java logic",
    "minecraft:use_modifiers": "Mapped partially to use duration metadata",
    "minecraft:cooldown": "Logged with ItemCooldowns implementation hint",
    "minecraft:enchantable": "Mapped via standard tool/armor class defaults",
}

SUPPORTED_BLOCK_COMPONENTS = {
    "minecraft:destructible_by_mining": "Mapped to BlockBehaviour.Properties.strength(hardness, ...)",
    "minecraft:destructible_by_explosion": "Mapped to BlockBehaviour.Properties.strength(..., resistance)",
    "minecraft:collision_box": "Mapped to VoxelShape / Block.box(...) or .noCollission()",
    "minecraft:selection_box": "Tracked alongside collision shape",
    "minecraft:light_emission": "Mapped to .lightLevel(state -> N)",
    "minecraft:light_dampening": "Tracked for opacity/occlusion hints",
    "minecraft:material_instances": "Mapped to block textures & render layer (solid/cutout/translucent)",
    "minecraft:geometry": "Converted from Bedrock geometry JSON to Java block model elements",
    "minecraft:loot": "Mapped to Java data/<modid>/loot_table/blocks/*.json",
    "minecraft:map_color": "Mapped to MapColor",
    "minecraft:unit_cube": "Mapped to minecraft:block/cube_all",
}

PARTIAL_BLOCK_COMPONENTS = {
    "minecraft:on_interact": "Generates custom Block subclass with useWithoutItem/use override",
    "minecraft:custom_components": "Custom JS block component requires manual Java logic",
    "minecraft:transformation": "Rotation/translation noted in conversion report",
    "minecraft:placement_filter": "Generates review note for canSurvive override",
    "minecraft:flammable": "Logged with flammability note",
}

SUPPORTED_ENTITY_COMPONENTS = {
    "minecraft:health": "Mapped to Attributes.MAX_HEALTH",
    "minecraft:movement": "Mapped to Attributes.MOVEMENT_SPEED",
    "minecraft:attack": "Mapped to Attributes.ATTACK_DAMAGE",
    "minecraft:follow_range": "Mapped to Attributes.FOLLOW_RANGE",
    "minecraft:knockback_resistance": "Mapped to Attributes.KNOCKBACK_RESISTANCE",
    "minecraft:collision_box": "Mapped to EntityType.Builder.sized(width, height)",
    "minecraft:scale": "Mapped to PoseStack scaling in MobRenderer",
    "minecraft:type_family": "Used to classify Monster / Animal / PathfinderMob",
    "minecraft:navigation.walk": "Mapped to GroundPathNavigation (default)",
    "minecraft:navigation.fly": "Mapped to FlyingPathNavigation",
    "minecraft:navigation.swim": "Mapped to WaterBoundPathNavigation",
    "minecraft:loot": "Mapped to entity loot table JSON",
    "minecraft:equipment": "Mapped to initial equipment notes",
    "minecraft:behavior.float": "Mapped to FloatGoal",
    "minecraft:behavior.melee_attack": "Mapped to MeleeAttackGoal",
    "minecraft:behavior.random_stroll": "Mapped to WaterAvoidingRandomStrollGoal",
    "minecraft:behavior.look_at_player": "Mapped to LookAtPlayerGoal",
    "minecraft:behavior.random_look_around": "Mapped to RandomLookAroundGoal",
    "minecraft:behavior.panic": "Mapped to PanicGoal",
    "minecraft:behavior.tempt": "Mapped to TemptGoal",
    "minecraft:behavior.nearest_attackable_target": "Mapped to NearestAttackableTargetGoal",
    "minecraft:behavior.hurt_by_target": "Mapped to HurtByTargetGoal",
    "minecraft:behavior.leap_at_target": "Mapped to LeapAtTargetGoal",
    "minecraft:behavior.avoid_mob_type": "Mapped to AvoidEntityGoal",
    "minecraft:behavior.breed": "Mapped to BreedGoal",
    "minecraft:behavior.follow_parent": "Mapped to FollowParentGoal",
    "minecraft:physics": "Handled by Java Mob physics",
    "minecraft:pushable": "Handled by Java Mob collision physics",
    "minecraft:movement.basic": "Handled by default MoveControl",
    "minecraft:jump.static": "Handled by default JumpControl",
}

PARTIAL_ENTITY_COMPONENTS = {
    "minecraft:rideable": "Right-click riding/sitting enabled via mobInteract(); custom seat offsets need review",
    "minecraft:tameable": "Requires TamableAnimal subclass review",
    "minecraft:spell_effects": "Custom effect application noted in report",
    "minecraft:shooter": "RangedAttackGoal template note emitted",
    "minecraft:behavior.ranged_attack": "Requires RangedAttackMob interface implementation",
    "minecraft:boss": "Requires ServerBossEvent setup",
    "minecraft:variant": "Variant SynchedEntityData template note emitted",
    "minecraft:mark_variant": "Variant SynchedEntityData template note emitted",
}


@dataclass
class ComponentFinding:
    name: str
    status: str  # "supported" | "partial" | "unsupported"
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "status": self.status, "note": self.note}


@dataclass
class DetectedEntry:
    identifier: str
    source_path: str
    support_level: str  # "supported" | "partial" | "unsupported"
    components: List[ComponentFinding] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "identifier": self.identifier,
            "source_path": self.source_path,
            "support_level": self.support_level,
            "components": [c.to_dict() for c in self.components],
        }


@dataclass
class FeatureCategoryReport:
    category: str
    count: int
    supported: int = 0
    partial: int = 0
    unsupported: int = 0
    entries: List[DetectedEntry] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "count": self.count,
            "supported": self.supported,
            "partial": self.partial,
            "unsupported": self.unsupported,
            "entries": [e.to_dict() for e in self.entries],
        }


@dataclass
class FeatureReport:
    mod_id: str
    display_name: str
    version: str
    description: str
    authors: List[str]
    categories: List[FeatureCategoryReport] = field(default_factory=list)
    parse_errors: List[str] = field(default_factory=list)

    def get_category(self, name: str) -> FeatureCategoryReport | None:
        for cat in self.categories:
            if cat.category == name:
                return cat
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mod_id": self.mod_id,
            "display_name": self.display_name,
            "version": self.version,
            "description": self.description,
            "authors": self.authors,
            "total_assets": sum(c.count for c in self.categories),
            "categories": [c.to_dict() for c in self.categories],
            "parse_errors": self.parse_errors,
        }


def _classify_components(
    components: Dict[str, Any],
    supported_map: Dict[str, str],
    partial_map: Dict[str, str],
) -> tuple[str, List[ComponentFinding]]:
    findings: List[ComponentFinding] = []
    level = "supported"
    for comp_name in sorted(components.keys()):
        if comp_name in supported_map:
            findings.append(ComponentFinding(comp_name, "supported", supported_map[comp_name]))
        elif comp_name in partial_map:
            findings.append(ComponentFinding(comp_name, "partial", partial_map[comp_name]))
            if level == "supported":
                level = "partial"
        else:
            findings.append(
                ComponentFinding(
                    comp_name,
                    "unsupported",
                    f"No automatic Java equivalent for '{comp_name}'; flagged for review",
                )
            )
            level = "partial"
    return level, findings


def _tally(cat: FeatureCategoryReport) -> FeatureCategoryReport:
    cat.count = len(cat.entries)
    cat.supported = sum(1 for e in cat.entries if e.support_level == "supported")
    cat.partial = sum(1 for e in cat.entries if e.support_level == "partial")
    cat.unsupported = sum(1 for e in cat.entries if e.support_level == "unsupported")
    return cat


def detect_features(addon: BedrockAddon) -> FeatureReport:
    """Scan a parsed BedrockAddon and produce a structured 17-category FeatureReport."""
    categories: List[FeatureCategoryReport] = []

    # 1. Behavior Packs
    bp_cat = FeatureCategoryReport("Behavior Packs", 0)
    for bp in addon.behavior_packs:
        bp_cat.entries.append(DetectedEntry(bp.name, bp.manifest_path.name, "supported"))
    categories.append(_tally(bp_cat))

    # 2. Resource Packs
    rp_cat = FeatureCategoryReport("Resource Packs", 0)
    for rp in addon.resource_packs:
        rp_cat.entries.append(DetectedEntry(rp.name, rp.manifest_path.name, "supported"))
    categories.append(_tally(rp_cat))

    # 3. Entity definitions
    ent_cat = FeatureCategoryReport("Entity definitions", 0)
    for asset in addon.bp_entities:
        ent = (asset.data or {}).get("minecraft:entity", {}) if isinstance(asset.data, dict) else {}
        desc = ent.get("description", {}) if isinstance(ent, dict) else {}
        ident = desc.get("identifier", asset.path.stem)
        comps = ent.get("components", {}) if isinstance(ent, dict) else {}
        if isinstance(comps, dict):
            level, findings = _classify_components(comps, SUPPORTED_ENTITY_COMPONENTS, PARTIAL_ENTITY_COMPONENTS)
        else:
            level, findings = "supported", []
        ent_cat.entries.append(DetectedEntry(ident, asset.rel_path, level, findings))
    categories.append(_tally(ent_cat))

    # 4. Block definitions
    blk_cat = FeatureCategoryReport("Block definitions", 0)
    for asset in addon.bp_blocks:
        blk = (asset.data or {}).get("minecraft:block", {}) if isinstance(asset.data, dict) else {}
        desc = blk.get("description", {}) if isinstance(blk, dict) else {}
        ident = desc.get("identifier", asset.path.stem)
        comps = blk.get("components", {}) if isinstance(blk, dict) else {}
        if isinstance(comps, dict):
            level, findings = _classify_components(comps, SUPPORTED_BLOCK_COMPONENTS, PARTIAL_BLOCK_COMPONENTS)
        else:
            level, findings = "supported", []
        blk_cat.entries.append(DetectedEntry(ident, asset.rel_path, level, findings))
    categories.append(_tally(blk_cat))

    # 5. Item definitions
    itm_cat = FeatureCategoryReport("Item definitions", 0)
    for asset in addon.bp_items:
        itm = (asset.data or {}).get("minecraft:item", {}) if isinstance(asset.data, dict) else {}
        desc = itm.get("description", {}) if isinstance(itm, dict) else {}
        ident = desc.get("identifier", asset.path.stem)
        comps = itm.get("components", {}) if isinstance(itm, dict) else {}
        if isinstance(comps, dict):
            level, findings = _classify_components(comps, SUPPORTED_ITEM_COMPONENTS, PARTIAL_ITEM_COMPONENTS)
        else:
            level, findings = "supported", []
        itm_cat.entries.append(DetectedEntry(ident, asset.rel_path, level, findings))
    categories.append(_tally(itm_cat))

    # 6. Recipes
    rec_cat = FeatureCategoryReport("Recipes", 0)
    supported_recipe_keys = {
        "minecraft:recipe_shaped",
        "minecraft:recipe_shapeless",
        "minecraft:recipe_furnace",
        "minecraft:recipe_smithing_transform",
        "minecraft:recipe_brewing_mix",
    }
    for asset in addon.recipes:
        if isinstance(asset.data, dict):
            matched_key = next((k for k in asset.data if k.startswith("minecraft:recipe_")), "unknown")
            ident = (asset.data.get(matched_key) or {}).get("description", {}).get("identifier", asset.path.stem)
            lvl = "supported" if matched_key in supported_recipe_keys else "unsupported"
            rec_cat.entries.append(
                DetectedEntry(
                    ident,
                    asset.rel_path,
                    lvl,
                    [ComponentFinding(matched_key, lvl, "Mapped to Java recipe/brewing registry" if lvl == "supported" else "Recipe type not yet supported")],
                )
            )
    categories.append(_tally(rec_cat))

    # 7. Loot tables
    loot_cat = FeatureCategoryReport("Loot tables", 0)
    for asset in addon.loot_tables:
        loot_cat.entries.append(DetectedEntry(asset.rel_path, asset.rel_path, "supported"))
    categories.append(_tally(loot_cat))

    # 8. Spawn rules
    spawn_cat = FeatureCategoryReport("Spawn rules", 0)
    for asset in addon.spawn_rules:
        sr = (asset.data or {}).get("minecraft:spawn_rules", {}) if isinstance(asset.data, dict) else {}
        ident = (sr.get("description") or {}).get("identifier", asset.path.stem)
        spawn_cat.entries.append(DetectedEntry(ident, asset.rel_path, "supported"))
    categories.append(_tally(spawn_cat))

    # 9. Functions
    fn_cat = FeatureCategoryReport("Functions", 0)
    for asset in addon.functions:
        fn_cat.entries.append(
            DetectedEntry(
                asset.path.stem,
                asset.rel_path,
                "partial",
                [ComponentFinding("mcfunction", "partial", "Copied as data reference; Bedrock command syntax may require Java updates")],
            )
        )
    categories.append(_tally(fn_cat))

    # 10. Animation controllers
    ac_cat = FeatureCategoryReport("Animation controllers", 0)
    for asset in addon.animation_controllers:
        controllers = (asset.data or {}).get("animation_controllers", {}) if isinstance(asset.data, dict) else {}
        for ac_id in controllers:
            ac_cat.entries.append(
                DetectedEntry(
                    ac_id,
                    asset.rel_path,
                    "partial",
                    [ComponentFinding("animation_controller", "partial", "Converted to GeckoLib JSON + state machine review template")],
                )
            )
    categories.append(_tally(ac_cat))

    # 11. Entity animations
    anim_cat = FeatureCategoryReport("Entity animations", 0)
    for asset in addon.animations:
        anims = (asset.data or {}).get("animations", {}) if isinstance(asset.data, dict) else {}
        for anim_id in anims:
            anim_cat.entries.append(DetectedEntry(anim_id, asset.rel_path, "partial"))
    categories.append(_tally(anim_cat))

    # 12. Textures
    tex_cat = FeatureCategoryReport("Textures", 0)
    for asset in addon.textures:
        lvl = "supported" if asset.path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tga") else "unsupported"
        tex_cat.entries.append(DetectedEntry(asset.rel_path, asset.rel_path, lvl))
    categories.append(_tally(tex_cat))

    # 13. Models
    mod_cat = FeatureCategoryReport("Models", 0)
    for asset in addon.models:
        if isinstance(asset.data, dict):
            geoms = asset.data.get("minecraft:geometry")
            if isinstance(geoms, list):
                for g in geoms:
                    gid = ((g or {}).get("description") or {}).get("identifier", asset.path.stem)
                    mod_cat.entries.append(DetectedEntry(gid, asset.rel_path, "supported"))
            else:
                legacy_keys = [k for k in asset.data if k.startswith("geometry.")]
                for k in legacy_keys:
                    mod_cat.entries.append(DetectedEntry(k, asset.rel_path, "supported"))
    categories.append(_tally(mod_cat))

    # 14. Sounds
    snd_cat = FeatureCategoryReport("Sounds", 0)
    for asset in addon.sound_files:
        lvl = "supported" if asset.path.suffix.lower() == ".ogg" else "partial"
        note = "OGG Vorbis directly compatible with Java Edition" if lvl == "supported" else f"{asset.path.suffix} requires manual transcoding to .ogg"
        snd_cat.entries.append(DetectedEntry(asset.rel_path, asset.rel_path, lvl, [ComponentFinding(asset.path.suffix, lvl, note)]))
    categories.append(_tally(snd_cat))

    # 15. Particles
    part_cat = FeatureCategoryReport("Particles", 0)
    for asset in addon.particles:
        pe = (asset.data or {}).get("particle_effect", {}) if isinstance(asset.data, dict) else {}
        ident = (pe.get("description") or {}).get("identifier", asset.path.stem)
        part_cat.entries.append(
            DetectedEntry(
                ident,
                asset.rel_path,
                "partial",
                [ComponentFinding("particle_effect", "partial", "Particle texture & metadata copied; custom Bedrock curves require Java particle provider")],
            )
        )
    categories.append(_tally(part_cat))

    # 16. UI definitions
    ui_cat = FeatureCategoryReport("UI definitions", 0)
    for asset in addon.ui_definitions:
        ui_cat.entries.append(
            DetectedEntry(
                asset.path.stem,
                asset.rel_path,
                "unsupported",
                [ComponentFinding("bedrock_json_ui", "unsupported", "Bedrock JSON UI has no direct Java equivalent; recreate using Java Screen/AbstractContainerScreen")],
            )
        )
    categories.append(_tally(ui_cat))

    # 17. Scripts
    scr_cat = FeatureCategoryReport("Scripts", 0)
    for asset in addon.scripts:
        scr_cat.entries.append(
            DetectedEntry(
                asset.path.name,
                asset.rel_path,
                "partial",
                [ComponentFinding("@minecraft/server", "partial", "Analyzed for event/timer translation; arbitrary JS requires manual Java review")],
            )
        )
    categories.append(_tally(scr_cat))

    return FeatureReport(
        mod_id=addon.mod_id,
        display_name=addon.display_name,
        version=addon.version,
        description=addon.description,
        authors=addon.authors,
        categories=categories,
        parse_errors=list(addon.parse_errors),
    )
