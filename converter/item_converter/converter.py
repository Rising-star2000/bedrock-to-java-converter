"""Bedrock custom item converter to Java ItemIR."""

from __future__ import annotations

from typing import Any, Dict, List

from converter.asset_converter.converter import resolve_texture_key
from converter.bedrock_parser.manifest import sanitize_identifier, to_pascal_case
from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.feature_detector.detector import PARTIAL_ITEM_COMPONENTS, SUPPORTED_ITEM_COMPONENTS
from converter.models import ConversionIssue, ItemIR, JavaModIR


def _humanize(identifier_path: str) -> str:
    return identifier_path.replace("_", " ").title()


def _extract_icon_key(comp_val: Any) -> str:
    if isinstance(comp_val, str):
        return comp_val
    if isinstance(comp_val, dict):
        if "texture" in comp_val:
            return str(comp_val["texture"])
        textures = comp_val.get("textures")
        if isinstance(textures, dict) and textures.get("default"):
            return str(textures["default"])
    return ""


def _extract_display_name(comp_val: Any, fallback: str) -> str:
    if isinstance(comp_val, str):
        return comp_val
    if isinstance(comp_val, dict):
        return str(comp_val.get("value") or fallback)
    return fallback


def _detect_tool_kind(components: Dict[str, Any], item_id: str) -> str | None:
    digger = components.get("minecraft:digger")
    if isinstance(digger, dict):
        raw = str(digger).lower()
        if "pickaxe" in raw or "stone" in raw or "ore" in raw:
            return "pickaxe"
        if "axe" in raw or "log" in raw or "wood" in raw:
            return "axe"
        if "shovel" in raw or "dirt" in raw or "sand" in raw:
            return "shovel"
        if "hoe" in raw or "leaves" in raw or "crop" in raw:
            return "hoe"
    if "pickaxe" in item_id:
        return "pickaxe"
    if "axe" in item_id and "pickaxe" not in item_id:
        return "axe"
    if "shovel" in item_id:
        return "shovel"
    if "hoe" in item_id:
        return "hoe"
    return None


def _detect_armor_slot(components: Dict[str, Any]) -> str | None:
    wearable = components.get("minecraft:wearable")
    if not isinstance(wearable, dict):
        return None
    slot = str(wearable.get("slot") or "").lower()
    mapping = {
        "slot.armor.head": "HELMET",
        "slot.armor.chest": "CHESTPLATE",
        "slot.armor.legs": "LEGGINGS",
        "slot.armor.feet": "BOOTS",
    }
    return mapping.get(slot)


def convert_items(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Translate Bedrock BP item definitions into Java ItemIR objects."""
    seen_ids: set[str] = set()

    # Merge any RP item icon hints
    rp_icons: Dict[str, str] = {}
    for rp_asset in addon.rp_items:
        data = rp_asset.data if isinstance(rp_asset.data, dict) else {}
        itm = data.get("minecraft:item") or {}
        ident = (itm.get("description") or {}).get("identifier")
        icon = (itm.get("components") or {}).get("minecraft:icon")
        if ident and icon:
            rp_icons[ident] = _extract_icon_key(icon)

    for asset in addon.bp_items:
        data = asset.data if isinstance(asset.data, dict) else {}
        itm = data.get("minecraft:item")
        if not isinstance(itm, dict):
            continue
        desc = itm.get("description") or {}
        raw_id = str(desc.get("identifier") or asset.path.stem)
        _, item_path = sanitize_identifier(raw_id, mod_ir.mod_id)
        if item_path in seen_ids:
            continue
        seen_ids.add(item_path)

        comps = itm.get("components") or {}
        if not isinstance(comps, dict):
            comps = {}

        # Display name & lang key
        lang_key = f"item.{mod_ir.mod_id}.{item_path}"
        display_name = mod_ir.lang_entries.get(lang_key) or _extract_display_name(
            comps.get("minecraft:display_name"), _humanize(item_path)
        )
        mod_ir.lang_entries.setdefault(lang_key, display_name)

        # Lore
        lore: List[str] = []
        raw_lore = comps.get("minecraft:lore")
        if isinstance(raw_lore, list):
            lore = [str(line) for line in raw_lore]

        # Stack size & durability (mutually exclusive in Java)
        max_stack = int(comps.get("minecraft:max_stack_size") or 64)
        durability = 0
        dur_comp = comps.get("minecraft:durability")
        if isinstance(dur_comp, dict):
            durability = int(dur_comp.get("max_durability") or 0)
        elif isinstance(dur_comp, (int, float)):
            durability = int(dur_comp)
        if durability > 0:
            max_stack = 1

        # Food
        food_nutrition = 0
        food_saturation = 0.6
        always_edible = False
        is_food = isinstance(comps.get("minecraft:food"), dict)
        if is_food:
            food = comps["minecraft:food"]
            food_nutrition = int(food.get("nutrition") or 2)
            food_saturation = float(food.get("saturation_modifier") or 0.6)
            always_edible = bool(food.get("can_always_eat", False))

        # Damage / weapon
        damage = 0.0
        dmg_comp = comps.get("minecraft:damage")
        if isinstance(dmg_comp, dict):
            damage = float(dmg_comp.get("value") or 0.0)
        elif isinstance(dmg_comp, (int, float)):
            damage = float(dmg_comp)

        # Armor
        armor_slot = _detect_armor_slot(comps)
        armor_defense = 0
        armor_comp = comps.get("minecraft:armor")
        if isinstance(armor_comp, dict):
            armor_defense = int(armor_comp.get("protection") or 2)
        elif isinstance(comps.get("minecraft:wearable"), dict):
            armor_defense = int(comps["minecraft:wearable"].get("protection") or 2)

        # Rarity
        rarity = ""
        rar_comp = comps.get("minecraft:rarity")
        rar_val = ""
        if isinstance(rar_comp, str):
            rar_val = rar_comp.strip().lower()
        elif isinstance(rar_comp, dict):
            rar_val = str(rar_comp.get("value") or "").strip().lower()
        if rar_val in {"common", "uncommon", "rare", "epic"}:
            rarity = rar_val.upper()

        # Entity / block placement components
        places_entity_id = None
        ep_comp = comps.get("minecraft:entity_placer")
        if isinstance(ep_comp, dict) and ep_comp.get("entity"):
            _, ep_path = sanitize_identifier(str(ep_comp["entity"]), mod_ir.mod_id)
            places_entity_id = ep_path

        places_block_id = None
        bp_comp = comps.get("minecraft:block_placer")
        if isinstance(bp_comp, dict) and bp_comp.get("block"):
            _, bp_path = sanitize_identifier(str(bp_comp["block"]), mod_ir.mod_id)
            places_block_id = bp_path

        # Custom interactions
        has_custom_use = any(k in comps for k in ("minecraft:on_use", "minecraft:custom_components"))
        handheld = bool(comps.get("minecraft:hand_equipped", False))

        # Determine item kind
        tool_kind = _detect_tool_kind(comps, item_path)
        if armor_slot:
            item_kind = "armor"
            if durability == 0:
                durability = 165
        elif damage > 0 and (handheld or "sword" in item_path or tool_kind is None):
            item_kind = "sword"
            handheld = True
            if durability == 0:
                durability = 250
        elif tool_kind:
            item_kind = tool_kind
            handheld = True
            if durability == 0:
                durability = 250
        elif is_food:
            item_kind = "food"
        elif has_custom_use:
            item_kind = "custom"
        else:
            item_kind = "basic"

        # Texture resolution
        icon_key = _extract_icon_key(comps.get("minecraft:icon")) or rp_icons.get(raw_id) or item_path
        resolved_tex = resolve_texture_key(icon_key, addon.item_texture_map, "item") or f"item/{item_path}"
        texture_ref = f"{mod_ir.mod_id}:{resolved_tex}"

        # Track partial/unsupported components
        unsupported: List[str] = []
        support_level = "supported"
        for cname in sorted(comps.keys()):
            if cname in SUPPORTED_ITEM_COMPONENTS:
                continue
            if cname in PARTIAL_ITEM_COMPONENTS:
                unsupported.append(cname)
                support_level = "partial"
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Items",
                        feature_id=raw_id,
                        severity="warning",
                        bedrock_component=cname,
                        message=f"Item '{raw_id}' component '{cname}' is partially converted.",
                        suggestion=PARTIAL_ITEM_COMPONENTS[cname],
                    )
                )
            else:
                unsupported.append(cname)
                support_level = "partial"
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Items",
                        feature_id=raw_id,
                        severity="warning",
                        bedrock_component=cname,
                        message=f"Item '{raw_id}' uses unsupported component '{cname}'.",
                        suggestion="Implement equivalent logic manually in the generated Item subclass.",
                    )
                )

        requires_custom = bool(lore) or has_custom_use or bool(places_entity_id) or bool(places_block_id)

        mod_ir.items.append(
            ItemIR(
                id=item_path,
                class_name=f"{to_pascal_case(item_path)}Item",
                display_name=display_name,
                item_kind=item_kind,
                max_stack_size=max_stack,
                durability=durability,
                damage=damage,
                food_nutrition=food_nutrition,
                food_saturation=food_saturation,
                always_edible=always_edible,
                armor_slot=armor_slot,
                armor_defense=armor_defense,
                texture_path=texture_ref,
                lore=lore,
                has_custom_use=has_custom_use,
                requires_custom_class=requires_custom,
                handheld=handheld,
                rarity=rarity,
                places_entity_id=places_entity_id,
                places_block_id=places_block_id,
                support_level=support_level,
                unsupported_components=unsupported,
            )
        )
