"""Full loader for extracted Bedrock Behavior Packs, Resource Packs, and Script Packs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .extractor import discover_pack_roots, extract_addon
from .jsonc import JsoncParseError, load_jsonc_file
from .manifest import (
    PACK_TYPE_BEHAVIOR,
    PACK_TYPE_RESOURCE,
    PACK_TYPE_SCRIPT,
    PackManifest,
    parse_manifest,
    sanitize_mod_id,
)


@dataclass
class LoadedJsonAsset:
    """A parsed JSON file from a Bedrock pack with its relative path and pack origin."""

    path: Path
    rel_path: str
    pack_type: str
    data: Any


@dataclass
class LoadedFileAsset:
    """A raw file asset (PNG, OGG, JS, mcfunction, lang, etc.)."""

    path: Path
    rel_path: str
    pack_type: str


@dataclass
class BedrockAddon:
    """Unified parsed representation of a complete Bedrock addon bundle."""

    source_name: str
    extracted_root: Path
    mod_id: str
    display_name: str
    description: str
    version: str
    authors: List[str]
    behavior_packs: List[PackManifest] = field(default_factory=list)
    resource_packs: List[PackManifest] = field(default_factory=list)
    script_packs: List[PackManifest] = field(default_factory=list)
    unknown_packs: List[PackManifest] = field(default_factory=list)

    # Behavior pack assets
    bp_entities: List[LoadedJsonAsset] = field(default_factory=list)
    bp_blocks: List[LoadedJsonAsset] = field(default_factory=list)
    bp_items: List[LoadedJsonAsset] = field(default_factory=list)
    recipes: List[LoadedJsonAsset] = field(default_factory=list)
    loot_tables: List[LoadedJsonAsset] = field(default_factory=list)
    spawn_rules: List[LoadedJsonAsset] = field(default_factory=list)
    functions: List[LoadedFileAsset] = field(default_factory=list)
    scripts: List[LoadedFileAsset] = field(default_factory=list)

    # Resource pack assets
    rp_entities: List[LoadedJsonAsset] = field(default_factory=list)
    rp_blocks_json: List[LoadedJsonAsset] = field(default_factory=list)
    rp_items: List[LoadedJsonAsset] = field(default_factory=list)
    animations: List[LoadedJsonAsset] = field(default_factory=list)
    animation_controllers: List[LoadedJsonAsset] = field(default_factory=list)
    models: List[LoadedJsonAsset] = field(default_factory=list)
    textures: List[LoadedFileAsset] = field(default_factory=list)
    terrain_texture_map: Dict[str, Any] = field(default_factory=dict)
    item_texture_map: Dict[str, Any] = field(default_factory=dict)
    sound_definitions: Dict[str, Any] = field(default_factory=dict)
    sound_files: List[LoadedFileAsset] = field(default_factory=list)
    particles: List[LoadedJsonAsset] = field(default_factory=list)
    ui_definitions: List[LoadedJsonAsset] = field(default_factory=list)
    lang_files: List[LoadedFileAsset] = field(default_factory=list)
    pack_icon: Path | None = None

    # Parse diagnostics
    parse_errors: List[str] = field(default_factory=list)


def _load_json_dir(
    pack_root: Path,
    subdir: str,
    pack_type: str,
    target: List[LoadedJsonAsset],
    errors: List[str],
) -> None:
    folder = pack_root / subdir
    if not folder.is_dir():
        return
    for file_path in sorted(folder.rglob("*.json")):
        if "__MACOSX" in file_path.parts:
            continue
        rel = file_path.relative_to(pack_root).as_posix()
        try:
            data = load_jsonc_file(file_path)
            target.append(LoadedJsonAsset(path=file_path, rel_path=rel, pack_type=pack_type, data=data))
        except (JsoncParseError, OSError) as exc:
            errors.append(f"Failed to parse {rel}: {exc}")


def _load_file_dir(
    pack_root: Path,
    subdir: str,
    extensions: tuple[str, ...],
    pack_type: str,
    target: List[LoadedFileAsset],
) -> None:
    folder = pack_root / subdir
    if not folder.is_dir():
        return
    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file() or "__MACOSX" in file_path.parts:
            continue
        if file_path.suffix.lower() in extensions:
            rel = file_path.relative_to(pack_root).as_posix()
            target.append(LoadedFileAsset(path=file_path, rel_path=rel, pack_type=pack_type))


def load_bedrock_addon(input_path: Path | str, work_dir: Path | str) -> BedrockAddon:
    """Extract and parse a Bedrock .mcaddon, .mcpack, .zip, or directory."""
    src = Path(input_path)
    extracted = extract_addon(src, work_dir)
    pack_roots = discover_pack_roots(extracted)
    errors: List[str] = []

    if not pack_roots:
        raise ValueError(
            f"No Bedrock manifest.json found inside '{src.name}'. "
            "Ensure the archive or folder is a valid .mcaddon or .mcpack."
        )

    manifests: List[PackManifest] = []
    for root in pack_roots:
        try:
            manifests.append(parse_manifest(root))
        except Exception as exc:
            errors.append(f"Invalid manifest at {root / 'manifest.json'}: {exc}")

    if not manifests:
        raise ValueError(f"Found manifest.json files, but none could be parsed: {'; '.join(errors)}")

    # Choose primary manifest for mod metadata (prefer BP over RP)
    primary = next(
        (m for m in manifests if m.pack_type == PACK_TYPE_BEHAVIOR),
        manifests[0],
    )
    all_authors: List[str] = []
    for m in manifests:
        for a in m.authors:
            if a not in all_authors:
                all_authors.append(a)

    clean_name = primary.name
    for suffix in (" BP", " RP", " Behavior Pack", " Resource Pack", "_BP", "_RP"):
        if clean_name.endswith(suffix):
            clean_name = clean_name[: -len(suffix)].strip()

    addon = BedrockAddon(
        source_name=src.name,
        extracted_root=extracted,
        mod_id=sanitize_mod_id(clean_name or src.stem),
        display_name=clean_name or src.stem,
        description=primary.description,
        version=primary.version_string,
        authors=all_authors or ["Bedrock2Java Converter"],
        parse_errors=errors,
    )

    for manifest in manifests:
        root = manifest.root_dir
        ptype = manifest.pack_type
        if ptype == PACK_TYPE_BEHAVIOR:
            addon.behavior_packs.append(manifest)
        elif ptype == PACK_TYPE_RESOURCE:
            addon.resource_packs.append(manifest)
        elif ptype == PACK_TYPE_SCRIPT:
            addon.script_packs.append(manifest)
        else:
            addon.unknown_packs.append(manifest)

        # Behavior-style directories (check across all packs in case of mixed packs)
        _load_json_dir(root, "entities", ptype, addon.bp_entities, addon.parse_errors)
        _load_json_dir(root, "blocks", ptype, addon.bp_blocks, addon.parse_errors)
        _load_json_dir(root, "items", ptype, addon.bp_items, addon.parse_errors)
        _load_json_dir(root, "recipes", ptype, addon.recipes, addon.parse_errors)
        _load_json_dir(root, "loot_tables", ptype, addon.loot_tables, addon.parse_errors)
        _load_json_dir(root, "spawn_rules", ptype, addon.spawn_rules, addon.parse_errors)
        _load_file_dir(root, "functions", (".mcfunction",), ptype, addon.functions)
        _load_file_dir(root, "scripts", (".js", ".mjs", ".ts"), ptype, addon.scripts)

        # Resource-style directories
        _load_json_dir(root, "entity", ptype, addon.rp_entities, addon.parse_errors)
        _load_json_dir(root, "animations", ptype, addon.animations, addon.parse_errors)
        _load_json_dir(root, "animation_controllers", ptype, addon.animation_controllers, addon.parse_errors)
        _load_json_dir(root, "models", ptype, addon.models, addon.parse_errors)
        _load_file_dir(root, "textures", (".png", ".tga", ".jpg", ".jpeg"), ptype, addon.textures)
        _load_file_dir(root, "sounds", (".ogg", ".wav", ".fsb"), ptype, addon.sound_files)
        _load_json_dir(root, "particles", ptype, addon.particles, addon.parse_errors)
        _load_json_dir(root, "ui", ptype, addon.ui_definitions, addon.parse_errors)
        _load_file_dir(root, "texts", (".lang",), ptype, addon.lang_files)

        # Single-file maps
        blocks_json = root / "blocks.json"
        if blocks_json.is_file():
            try:
                addon.rp_blocks_json.append(
                    LoadedJsonAsset(
                        path=blocks_json,
                        rel_path="blocks.json",
                        pack_type=ptype,
                        data=load_jsonc_file(blocks_json),
                    )
                )
            except (JsoncParseError, OSError) as exc:
                addon.parse_errors.append(f"Failed to parse blocks.json: {exc}")

        terrain_map = root / "textures" / "terrain_texture.json"
        if terrain_map.is_file():
            try:
                data = load_jsonc_file(terrain_map)
                if isinstance(data, dict):
                    tdata = data.get("texture_data") or {}
                    if isinstance(tdata, dict):
                        addon.terrain_texture_map.update(tdata)
            except (JsoncParseError, OSError) as exc:
                addon.parse_errors.append(f"Failed to parse terrain_texture.json: {exc}")

        item_map = root / "textures" / "item_texture.json"
        if item_map.is_file():
            try:
                data = load_jsonc_file(item_map)
                if isinstance(data, dict):
                    tdata = data.get("texture_data") or {}
                    if isinstance(tdata, dict):
                        addon.item_texture_map.update(tdata)
            except (JsoncParseError, OSError) as exc:
                addon.parse_errors.append(f"Failed to parse item_texture.json: {exc}")

        sound_defs = root / "sounds" / "sound_definitions.json"
        if sound_defs.is_file():
            try:
                data = load_jsonc_file(sound_defs)
                if isinstance(data, dict):
                    sdefs = data.get("sound_definitions") or {}
                    if isinstance(sdefs, dict):
                        addon.sound_definitions.update(sdefs)
            except (JsoncParseError, OSError) as exc:
                addon.parse_errors.append(f"Failed to parse sound_definitions.json: {exc}")

        icon_path = root / "pack_icon.png"
        if icon_path.is_file() and (addon.pack_icon is None or ptype == PACK_TYPE_RESOURCE):
            addon.pack_icon = icon_path

        # Separate RP item definitions (format minecraft:item in RP vs BP)
        if ptype == PACK_TYPE_RESOURCE:
            rp_item_dir = root / "items"
            if rp_item_dir.is_dir():
                for fp in sorted(rp_item_dir.rglob("*.json")):
                    try:
                        data = load_jsonc_file(fp)
                        addon.rp_items.append(
                            LoadedJsonAsset(
                                path=fp,
                                rel_path=fp.relative_to(root).as_posix(),
                                pack_type=ptype,
                                data=data,
                            )
                        )
                    except (JsoncParseError, OSError):
                        pass

    return addon
