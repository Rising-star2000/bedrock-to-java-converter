"""Bedrock manifest.json parser and pack classifier."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

from .jsonc import load_jsonc_file


PACK_TYPE_BEHAVIOR = "behavior"
PACK_TYPE_RESOURCE = "resource"
PACK_TYPE_SCRIPT = "script"
PACK_TYPE_UNKNOWN = "unknown"


@dataclass
class PackManifest:
    """Parsed representation of a Bedrock pack manifest.json."""

    root_dir: Path
    manifest_path: Path
    format_version: int
    name: str
    description: str
    uuid: str
    version: tuple[int, int, int]
    min_engine_version: tuple[int, int, int] | None
    pack_type: str
    module_types: List[str] = field(default_factory=list)
    script_entry: str | None = None
    dependencies: List[dict[str, Any]] = field(default_factory=list)
    authors: List[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def version_string(self) -> str:
        return ".".join(str(v) for v in self.version)


def _parse_version_tuple(raw_ver: Any) -> tuple[int, int, int]:
    if isinstance(raw_ver, list) and len(raw_ver) >= 1:
        parts = [int(x) for x in raw_ver[:3]]
        while len(parts) < 3:
            parts.append(0)
        return (parts[0], parts[1], parts[2])
    if isinstance(raw_ver, str):
        nums = [int(n) for n in re.findall(r"\d+", raw_ver)[:3]]
        while len(nums) < 3:
            nums.append(0)
        return (nums[0], nums[1], nums[2])
    return (1, 0, 0)


def sanitize_mod_id(name: str, fallback: str = "converted_addon") -> str:
    """Convert an arbitrary Bedrock pack name to a valid Java mod ID.

    Valid format: ^[a-z][a-z0-9_]{1,63}$
    """
    cleaned = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    if not cleaned:
        cleaned = fallback
    if not cleaned[0].isalpha():
        cleaned = f"mod_{cleaned}"
    cleaned = cleaned[:63].rstrip("_")
    if len(cleaned) < 2:
        cleaned = f"{cleaned}_mod"
    return cleaned


def sanitize_identifier(raw_id: str, mod_id: str) -> tuple[str, str]:
    """Split a Bedrock identifier (namespace:path) into (namespace, path).

    Non-minecraft namespaces are mapped to `mod_id`. Path is lowercased and
    restricted to [a-z0-9_./-].
    """
    if ":" in raw_id:
        ns, path = raw_id.split(":", 1)
    else:
        ns, path = mod_id, raw_id
    ns_clean = ns.strip().lower()
    if ns_clean != "minecraft":
        ns_clean = mod_id
    path_clean = re.sub(r"[^a-z0-9_./-]+", "_", path.strip().lower()).strip("_")
    if not path_clean:
        path_clean = "unnamed"
    return ns_clean, path_clean


def to_pascal_case(value: str) -> str:
    """Convert snake_case or path-like identifier to a valid Java class name prefix."""
    tokens = [t for t in re.split(r"[^a-zA-Z0-9]+", value) if t]
    result = "".join(t[:1].upper() + t[1:] for t in tokens)
    if not result:
        return "Converted"
    if result[0].isdigit():
        result = f"Mod{result}"
    return result


def parse_manifest(pack_root: Path) -> PackManifest:
    """Parse manifest.json inside a Bedrock pack directory."""
    manifest_path = pack_root / "manifest.json"
    data = load_jsonc_file(manifest_path)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest.json (expected object): {manifest_path}")

    header = data.get("header") or {}
    modules = data.get("modules") or []
    metadata = data.get("metadata") or {}

    module_types: List[str] = []
    script_entry: str | None = None
    for mod in modules:
        if isinstance(mod, dict):
            mtype = str(mod.get("type", "")).lower()
            if mtype:
                module_types.append(mtype)
            if mtype == "script" and mod.get("entry"):
                script_entry = str(mod["entry"])

    if "resources" in module_types:
        pack_type = PACK_TYPE_RESOURCE
    elif "data" in module_types or "client_data" in module_types:
        pack_type = PACK_TYPE_BEHAVIOR
    elif "script" in module_types:
        pack_type = PACK_TYPE_SCRIPT
    else:
        # Fallback heuristic from directory layout
        if (pack_root / "textures").exists() or (pack_root / "models").exists():
            pack_type = PACK_TYPE_RESOURCE
        elif (pack_root / "entities").exists() or (pack_root / "blocks").exists() or (pack_root / "items").exists():
            pack_type = PACK_TYPE_BEHAVIOR
        else:
            pack_type = PACK_TYPE_UNKNOWN

    authors_raw = metadata.get("authors") or []
    authors = [str(a) for a in authors_raw if str(a).strip()]
    min_eng = header.get("min_engine_version")

    return PackManifest(
        root_dir=pack_root,
        manifest_path=manifest_path,
        format_version=int(data.get("format_version", 2)),
        name=str(header.get("name") or pack_root.name).strip(),
        description=str(header.get("description") or "Converted from Minecraft Bedrock Addon").strip(),
        uuid=str(header.get("uuid") or ""),
        version=_parse_version_tuple(header.get("version")),
        min_engine_version=_parse_version_tuple(min_eng) if min_eng else None,
        pack_type=pack_type,
        module_types=module_types,
        script_entry=script_entry,
        dependencies=list(data.get("dependencies") or []),
        authors=authors,
        raw=data,
    )
