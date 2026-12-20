"""Bedrock recipe and loot table converter to Java Edition formats."""

from __future__ import annotations

from typing import Any, Dict, List

from converter.bedrock_parser.manifest import sanitize_identifier
from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.models import BrewingRecipeIR, ConversionIssue, JavaModIR, LootTableIR, RecipeIR
from converter.version_adapters import VersionAdapter


# Bedrock -> Java vanilla item/tag ID normalization map.
BEDROCK_ITEM_TAG_MAP: Dict[str, str] = {
    "minecraft:planks": "#minecraft:planks",
    "minecraft:log": "#minecraft:logs",
    "minecraft:log2": "#minecraft:logs",
    "minecraft:wool": "#minecraft:wool",
    "minecraft:stone_brick": "minecraft:stone_bricks",
    "minecraft:cobblestone_wall": "minecraft:cobblestone_wall",
    "minecraft:stained_glass": "minecraft:white_stained_glass",
    "minecraft:wooden_slab": "#minecraft:wooden_slabs",
    "minecraft:sapling": "#minecraft:saplings",
    "minecraft:potion_type:awkward": "minecraft:awkward",
    "minecraft:potion_type:water": "minecraft:water",
    "minecraft:potion_type:mundane": "minecraft:mundane",
    "minecraft:potion_type:thick": "minecraft:thick",
    "minecraft:potion_type:swiftness": "minecraft:swiftness",
    "minecraft:potion_type:healing": "minecraft:healing",
    "minecraft:potion_type:strength": "minecraft:strength",
    "minecraft:potion_type:regeneration": "minecraft:regeneration",
    "minecraft:potion_type:poison": "minecraft:poison",
    "minecraft:potion_type:night_vision": "minecraft:night_vision",
}


def normalize_item_id(raw_id: str, mod_id: str) -> str:
    """Map a Bedrock item ID to a Java item ID or tag string."""
    if not raw_id:
        return "minecraft:air"
    low = raw_id.strip().lower()
    if low in BEDROCK_ITEM_TAG_MAP:
        return BEDROCK_ITEM_TAG_MAP[low]
    if low.startswith("tag:"):
        return "#" + low[4:]
    ns, path = sanitize_identifier(low, mod_id)
    return f"{ns}:{path}"


def _ingredient_to_java(ing: Any, mod_id: str) -> Dict[str, str]:
    if isinstance(ing, str):
        norm = normalize_item_id(ing, mod_id)
        return {"tag": norm[1:]} if norm.startswith("#") else {"item": norm}
    if isinstance(ing, dict):
        if "tag" in ing:
            tag = str(ing["tag"])
            if ":" not in tag:
                tag = f"minecraft:{tag}"
            return {"tag": tag.lower()}
        raw = str(ing.get("item") or "")
        norm = normalize_item_id(raw, mod_id)
        return {"tag": norm[1:]} if norm.startswith("#") else {"item": norm}
    return {"item": "minecraft:stone"}


def _result_to_java(res: Any, mod_id: str, adapter: VersionAdapter) -> Dict[str, Any]:
    if isinstance(res, list) and res:
        res = res[0]
    if isinstance(res, str):
        return {adapter.recipe_result_key: normalize_item_id(res, mod_id).lstrip("#")}
    if isinstance(res, dict):
        item_id = normalize_item_id(str(res.get("item") or "minecraft:stone"), mod_id).lstrip("#")
        count = int(res.get("count") or 1)
        out: Dict[str, Any] = {adapter.recipe_result_key: item_id}
        if count != 1 or adapter.mc_version.startswith("1.21"):
            out["count"] = count
        return out
    return {adapter.recipe_result_key: "minecraft:stone"}


def convert_recipes(addon: BedrockAddon, mod_ir: JavaModIR, adapter: VersionAdapter) -> None:
    """Convert Bedrock recipes (shaped, shapeless, furnace, smithing, brewing)."""
    seen_ids: set[str] = set()

    for asset in addon.recipes:
        data = asset.data
        if not isinstance(data, dict):
            continue

        if "minecraft:recipe_shaped" in data:
            rec = data["minecraft:recipe_shaped"]
            desc = rec.get("description") or {}
            _, rec_id = sanitize_identifier(str(desc.get("identifier") or asset.path.stem), mod_ir.mod_id)
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            key_map = {k: _ingredient_to_java(v, mod_ir.mod_id) for k, v in (rec.get("key") or {}).items()}
            pattern = [str(row) for row in (rec.get("pattern") or [])]
            result = _result_to_java(rec.get("result"), mod_ir.mod_id, adapter)
            mod_ir.recipes.append(
                RecipeIR(
                    id=rec_id,
                    recipe_type="minecraft:crafting_shaped",
                    json_data={
                        "type": "minecraft:crafting_shaped",
                        "pattern": pattern,
                        "key": key_map,
                        "result": result,
                    },
                )
            )

        elif "minecraft:recipe_shapeless" in data:
            rec = data["minecraft:recipe_shapeless"]
            desc = rec.get("description") or {}
            _, rec_id = sanitize_identifier(str(desc.get("identifier") or asset.path.stem), mod_ir.mod_id)
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            ingredients = [_ingredient_to_java(i, mod_ir.mod_id) for i in (rec.get("ingredients") or [])]
            result = _result_to_java(rec.get("result"), mod_ir.mod_id, adapter)
            mod_ir.recipes.append(
                RecipeIR(
                    id=rec_id,
                    recipe_type="minecraft:crafting_shapeless",
                    json_data={
                        "type": "minecraft:crafting_shapeless",
                        "ingredients": ingredients,
                        "result": result,
                    },
                )
            )

        elif "minecraft:recipe_furnace" in data:
            rec = data["minecraft:recipe_furnace"]
            desc = rec.get("description") or {}
            _, base_id = sanitize_identifier(str(desc.get("identifier") or asset.path.stem), mod_ir.mod_id)
            tags = [str(t).lower() for t in (rec.get("tags") or ["furnace"])]
            tag_to_type = {
                "furnace": "minecraft:smelting",
                "blast_furnace": "minecraft:blasting",
                "smoker": "minecraft:smoking",
                "campfire": "minecraft:campfire_cooking",
                "soul_campfire": "minecraft:campfire_cooking",
            }
            chosen_types = [tag_to_type[t] for t in tags if t in tag_to_type] or ["minecraft:smelting"]
            for idx, rtype in enumerate(dict.fromkeys(chosen_types)):
                rec_id = base_id if idx == 0 else f"{base_id}_{rtype.split(':')[-1]}"
                if rec_id in seen_ids:
                    continue
                seen_ids.add(rec_id)
                ing = _ingredient_to_java(rec.get("input"), mod_ir.mod_id)
                out_raw = normalize_item_id(str(rec.get("output") or "minecraft:stone"), mod_ir.mod_id).lstrip("#")
                result_val: Any = {adapter.recipe_result_key: out_raw} if adapter.mc_version.startswith("1.21") else out_raw
                cooking_time = 100 if rtype in ("minecraft:blasting", "minecraft:smoking") else (600 if rtype == "minecraft:campfire_cooking" else 200)
                mod_ir.recipes.append(
                    RecipeIR(
                        id=rec_id,
                        recipe_type=rtype,
                        json_data={
                            "type": rtype,
                            "ingredient": ing,
                            "result": result_val,
                            "experience": 0.35,
                            "cookingtime": cooking_time,
                        },
                    )
                )

        elif "minecraft:recipe_smithing_transform" in data:
            rec = data["minecraft:recipe_smithing_transform"]
            desc = rec.get("description") or {}
            _, rec_id = sanitize_identifier(str(desc.get("identifier") or asset.path.stem), mod_ir.mod_id)
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            mod_ir.recipes.append(
                RecipeIR(
                    id=rec_id,
                    recipe_type="minecraft:smithing_transform",
                    json_data={
                        "type": "minecraft:smithing_transform",
                        "template": _ingredient_to_java(rec.get("template"), mod_ir.mod_id),
                        "base": _ingredient_to_java(rec.get("base"), mod_ir.mod_id),
                        "addition": _ingredient_to_java(rec.get("addition"), mod_ir.mod_id),
                        "result": _result_to_java(rec.get("result"), mod_ir.mod_id, adapter),
                    },
                )
            )

        elif "minecraft:recipe_brewing_mix" in data:
            rec = data["minecraft:recipe_brewing_mix"]
            desc = rec.get("description") or {}
            _, rec_id = sanitize_identifier(str(desc.get("identifier") or asset.path.stem), mod_ir.mod_id)
            inp = normalize_item_id(str(rec.get("input") or "minecraft:awkward"), mod_ir.mod_id).lstrip("#")
            reagent = normalize_item_id(str(rec.get("reagent") or "minecraft:sugar"), mod_ir.mod_id).lstrip("#")
            out = normalize_item_id(str(rec.get("output") or "minecraft:swiftness"), mod_ir.mod_id).lstrip("#")
            # Strip leftover potion_type prefix if present
            inp = inp.replace("potion_type_", "")
            out = out.replace("potion_type_", "")
            mod_ir.brewing_recipes.append(
                BrewingRecipeIR(
                    id=rec_id,
                    input_potion=inp,
                    ingredient_item=reagent,
                    output_potion=out,
                )
            )
        else:
            mod_ir.issues.append(
                ConversionIssue(
                    category="Recipes",
                    feature_id=asset.rel_path,
                    severity="warning",
                    message=f"Unsupported Bedrock recipe format in '{asset.rel_path}'.",
                )
            )


def convert_loot_tables(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Convert Bedrock BP loot tables into Java Edition loot table JSONs."""
    for asset in addon.loot_tables:
        data = asset.data
        if not isinstance(data, dict):
            continue
        rel = asset.rel_path.replace("\\", "/")
        if rel.startswith("loot_tables/"):
            rel = rel[len("loot_tables/"):]
        rel = rel.lower()

        is_block = rel.startswith("blocks/")
        java_pools: List[Dict[str, Any]] = []
        for pool in data.get("pools") or []:
            if not isinstance(pool, dict):
                continue
            entries: List[Dict[str, Any]] = []
            for entry in pool.get("entries") or []:
                if not isinstance(entry, dict):
                    continue
                etype = str(entry.get("type") or "item").lower()
                if etype == "item":
                    item_name = normalize_item_id(str(entry.get("name") or "minecraft:air"), mod_ir.mod_id).lstrip("#")
                    j_entry: Dict[str, Any] = {
                        "type": "minecraft:item",
                        "name": item_name,
                        "weight": int(entry.get("weight") or 1),
                    }
                    funcs = []
                    for fn in entry.get("functions") or []:
                        if isinstance(fn, dict) and str(fn.get("function", "")).endswith("set_count"):
                            cnt = fn.get("count", 1)
                            funcs.append({"function": "minecraft:set_count", "count": cnt})
                    if funcs:
                        j_entry["functions"] = funcs
                    entries.append(j_entry)
                elif etype == "empty":
                    entries.append({"type": "minecraft:empty", "weight": int(entry.get("weight") or 1)})
            if entries:
                j_pool: Dict[str, Any] = {
                    "rolls": pool.get("rolls", 1),
                    "entries": entries,
                }
                if is_block:
                    j_pool["conditions"] = [{"condition": "minecraft:survives_explosion"}]
                java_pools.append(j_pool)

        if java_pools:
            mod_ir.loot_tables.append(
                LootTableIR(
                    rel_path=rel,
                    json_data={
                        "type": "minecraft:block" if is_block else "minecraft:entity",
                        "pools": java_pools,
                    },
                )
            )
