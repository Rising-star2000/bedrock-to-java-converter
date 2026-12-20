"""Asset converter: textures, geometry JSON, lang files, sounds, and particles."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from converter.bedrock_parser.manifest import sanitize_identifier
from converter.bedrock_parser.pack_loader import BedrockAddon, LoadedFileAsset
from converter.models import (
    ConversionIssue,
    GeometryBoneIR,
    GeometryCubeIR,
    GeometryIR,
    JavaModIR,
    SoundIR,
)


def _sanitize_asset_path(rel_path: str) -> str:
    """Ensure asset file paths are lowercase, underscore-safe, and Minecraft-valid."""
    parts = rel_path.replace("\\", "/").split("/")
    safe_parts = []
    for part in parts:
        if "." in part:
            stem, ext = part.rsplit(".", 1)
            stem_clean = re.sub(r"[^a-z0-9_.-]+", "_", stem.lower()).strip("_") or "asset"
            safe_parts.append(f"{stem_clean}.{ext.lower()}")
        else:
            safe_parts.append(re.sub(r"[^a-z0-9_-]+", "_", part.lower()).strip("_") or "dir")
    return "/".join(safe_parts)


def _parse_vec3(raw: Any, default: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> tuple[float, float, float]:
    if isinstance(raw, list) and len(raw) >= 3:
        try:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
        except (TypeError, ValueError):
            return default
    return default


def parse_geometry_json(data: Dict[str, Any]) -> Dict[str, GeometryIR]:
    """Parse Bedrock geometry JSON (1.12+ minecraft:geometry and legacy 1.8.0)."""
    result: Dict[str, GeometryIR] = {}
    if not isinstance(data, dict):
        return result

    # Format 1.12.0+
    geoms = data.get("minecraft:geometry")
    if isinstance(geoms, list):
        for g in geoms:
            if not isinstance(g, dict):
                continue
            desc = g.get("description") or {}
            ident = str(desc.get("identifier") or "geometry.unknown")
            tex_w = int(desc.get("texture_width") or 64)
            tex_h = int(desc.get("texture_height") or 64)
            bones: List[GeometryBoneIR] = []
            for b in g.get("bones") or []:
                if not isinstance(b, dict):
                    continue
                cubes: List[GeometryCubeIR] = []
                for c in b.get("cubes") or []:
                    if not isinstance(c, dict):
                        continue
                    raw_uv = c.get("uv", [0, 0])
                    if isinstance(raw_uv, list) and len(raw_uv) >= 2:
                        uv = (float(raw_uv[0]), float(raw_uv[1]))
                    else:
                        uv = (0.0, 0.0)
                    cubes.append(
                        GeometryCubeIR(
                            origin=_parse_vec3(c.get("origin")),
                            size=_parse_vec3(c.get("size"), (1.0, 1.0, 1.0)),
                            uv=uv,
                            inflate=float(c.get("inflate") or 0.0),
                            rotation=_parse_vec3(c.get("rotation")),
                            pivot=_parse_vec3(c["pivot"]) if "pivot" in c else None,
                            mirror=bool(c.get("mirror", False)),
                        )
                    )
                bones.append(
                    GeometryBoneIR(
                        name=str(b.get("name") or "bone"),
                        parent=str(b["parent"]) if b.get("parent") else None,
                        pivot=_parse_vec3(b.get("pivot")),
                        rotation=_parse_vec3(b.get("rotation")),
                        cubes=cubes,
                    )
                )
            result[ident] = GeometryIR(
                identifier=ident,
                texture_width=tex_w,
                texture_height=tex_h,
                bones=bones,
                raw=g,
            )
        return result

    # Legacy 1.8.0 format
    for key, val in data.items():
        if key.startswith("geometry.") and isinstance(val, dict):
            tex_w = int(val.get("texturewidth") or val.get("texture_width") or 64)
            tex_h = int(val.get("textureheight") or val.get("texture_height") or 64)
            bones = []
            for b in val.get("bones") or []:
                if not isinstance(b, dict):
                    continue
                cubes = []
                for c in b.get("cubes") or []:
                    if not isinstance(c, dict):
                        continue
                    raw_uv = c.get("uv", [0, 0])
                    uv = (float(raw_uv[0]), float(raw_uv[1])) if isinstance(raw_uv, list) and len(raw_uv) >= 2 else (0.0, 0.0)
                    cubes.append(
                        GeometryCubeIR(
                            origin=_parse_vec3(c.get("origin")),
                            size=_parse_vec3(c.get("size"), (1.0, 1.0, 1.0)),
                            uv=uv,
                            inflate=float(c.get("inflate") or 0.0),
                            rotation=_parse_vec3(c.get("rotation")),
                            mirror=bool(c.get("mirror", False)),
                        )
                    )
                bones.append(
                    GeometryBoneIR(
                        name=str(b.get("name") or "bone"),
                        parent=str(b["parent"]) if b.get("parent") else None,
                        pivot=_parse_vec3(b.get("pivot")),
                        rotation=_parse_vec3(b.get("rotation")),
                        cubes=cubes,
                    )
                )
            result[key] = GeometryIR(
                identifier=key,
                texture_width=tex_w,
                texture_height=tex_h,
                bones=bones,
                raw={"description": {"identifier": key, "texture_width": tex_w, "texture_height": tex_h}, "bones": val.get("bones") or []},
            )
    return result


def bedrock_geometry_to_java_block_model(
    geom: GeometryIR,
    texture_ref: str,
    issues: List[ConversionIssue],
    block_id: str,
) -> Dict[str, Any]:
    """Convert a Bedrock block geometry JSON to a Java Edition JSON block model."""
    elements: List[Dict[str, Any]] = []
    clamped_warned = False

    def clamp_coord(val: float) -> float:
        nonlocal clamped_warned
        if val < -16.0 or val > 32.0:
            clamped_warned = True
            return max(-16.0, min(32.0, val))
        return round(val, 4)

    for bone in geom.bones:
        for cube in bone.cubes:
            ox, oy, oz = cube.origin
            sx, sy, sz = cube.size
            # Convert Bedrock center-X/center-Z space to Java [0,16] block space.
            fx = clamp_coord(ox + 8.0)
            fy = clamp_coord(oy)
            fz = clamp_coord(oz + 8.0)
            tx = clamp_coord(ox + sx + 8.0)
            ty = clamp_coord(oy + sy)
            tz = clamp_coord(oz + sz + 8.0)

            elem: Dict[str, Any] = {
                "from": [min(fx, tx), min(fy, ty), min(fz, tz)],
                "to": [max(fx, tx), max(fy, ty), max(fz, tz)],
                "faces": {
                    face: {"texture": "#all"}
                    for face in ("north", "east", "south", "west", "up", "down")
                },
            }
            # Java block model rotation supports a single axis snapped to -45..45 in 22.5° steps.
            rx, ry, rz = cube.rotation
            nonzero = [(axis, ang) for axis, ang in (("x", rx), ("y", ry), ("z", rz)) if abs(ang) > 0.01]
            if len(nonzero) == 1:
                axis, angle = nonzero[0]
                snapped = max(-45.0, min(45.0, round(angle / 22.5) * 22.5))
                piv = cube.pivot or bone.pivot
                elem["rotation"] = {
                    "origin": [round(piv[0] + 8.0, 4), round(piv[1], 4), round(piv[2] + 8.0, 4)],
                    "axis": axis,
                    "angle": snapped,
                }
            elif len(nonzero) > 1:
                issues.append(
                    ConversionIssue(
                        category="Models",
                        feature_id=block_id,
                        severity="warning",
                        bedrock_component="minecraft:geometry",
                        message=f"Multi-axis cube rotation ({rx}, {ry}, {rz}) in bone '{bone.name}' cannot be represented in vanilla Java block JSON.",
                        suggestion="Use a BlockEntityRenderer or bake the rotation into vertices.",
                    )
                )
            elements.append(elem)

    if clamped_warned:
        issues.append(
            ConversionIssue(
                category="Models",
                feature_id=block_id,
                severity="warning",
                bedrock_component="minecraft:geometry",
                message=f"Geometry '{geom.identifier}' exceeded Java's [-16, 32] block model bounds and was clamped.",
                suggestion="Consider splitting oversized blocks into multi-block structures or a BlockEntityRenderer.",
            )
        )

    if not elements:
        return {
            "parent": "minecraft:block/cube_all",
            "textures": {"all": texture_ref},
        }

    return {
        "parent": "minecraft:block/block",
        "textures": {"all": texture_ref, "particle": texture_ref},
        "elements": elements,
    }


def resolve_texture_key(
    key: str,
    texture_map: Dict[str, Any],
    fallback_subdir: str,
) -> Optional[str]:
    """Resolve a Bedrock short texture key (e.g. 'ruby_ore') via terrain/item_texture.json."""
    if not key:
        return None
    entry = texture_map.get(key)
    tex_val: Optional[str] = None
    if isinstance(entry, dict):
        raw = entry.get("textures")
        if isinstance(raw, str):
            tex_val = raw
        elif isinstance(raw, list) and raw:
            first = raw[0]
            tex_val = first.get("path") if isinstance(first, dict) else str(first)
    elif isinstance(entry, str):
        tex_val = entry
    if tex_val:
        norm = tex_val.replace("\\", "/")
        if norm.startswith("textures/"):
            norm = norm[len("textures/"):]
        if norm.startswith("blocks/"):
            norm = "block/" + norm[len("blocks/"):]
        elif norm.startswith("items/"):
            norm = "item/" + norm[len("items/"):]
        if norm.endswith(".png"):
            norm = norm[:-4]
        return _sanitize_asset_path(norm)
    return _sanitize_asset_path(f"{fallback_subdir}/{key}")


def _map_lang_key(bedrock_key: str, mod_id: str) -> Optional[Tuple[str, str]]:
    """Map a Bedrock .lang key to its Java en_us.json key."""
    k = bedrock_key.strip()
    if k.startswith("tile.") and k.endswith(".name"):
        inner = k[len("tile.") : -len(".name")]
        _, path = sanitize_identifier(inner, mod_id)
        return (f"block.{mod_id}.{path}", path)
    if k.startswith("item.") and k.endswith(".name"):
        inner = k[len("item.") : -len(".name")]
        if inner.endswith(".name"):
            inner = inner[:-5]
        _, path = sanitize_identifier(inner, mod_id)
        return (f"item.{mod_id}.{path}", path)
    if k.startswith("entity.") and k.endswith(".name"):
        inner = k[len("entity.") : -len(".name")]
        _, path = sanitize_identifier(inner, mod_id)
        return (f"entity.{mod_id}.{path}", path)
    if k.startswith("itemGroup."):
        return (k, k)
    return None


def convert_assets(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Convert textures, geometries, sounds, particles, and lang files into mod_ir."""
    # 1. Geometry models
    for model_asset in addon.models:
        if isinstance(model_asset.data, dict):
            parsed = parse_geometry_json(model_asset.data)
            mod_ir.geometries.update(parsed)

    # 2. Textures
    for tex in addon.textures:
        mod_ir.textures_total += 1
        rel = tex.rel_path.replace("\\", "/")
        if not rel.startswith("textures/"):
            continue
        sub = rel[len("textures/"):]
        # Remap Bedrock's plural 'blocks/' -> 'block/' and 'items/' -> 'item/'
        if sub.startswith("blocks/"):
            sub = "block/" + sub[len("blocks/"):]
        elif sub.startswith("items/"):
            sub = "item/" + sub[len("items/"):]
        elif sub.startswith("entity/"):
            sub = "entity/" + sub[len("entity/"):]
        elif sub.startswith("particle/"):
            sub = "particle/" + sub[len("particle/"):]

        sanitized_sub = _sanitize_asset_path(sub)
        ext = tex.path.suffix.lower()

        if ext == ".png":
            # Verify PNG integrity without altering original bytes
            try:
                with Image.open(tex.path) as img:
                    img.verify()
                dest = f"assets/{mod_ir.mod_id}/textures/{sanitized_sub}"
                mod_ir.asset_copies.append((tex.path, dest))
                mod_ir.textures_converted += 1
            except Exception as exc:
                mod_ir.textures_failed += 1
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Textures",
                        feature_id=tex.rel_path,
                        severity="error",
                        message=f"Invalid PNG texture file: {exc}",
                    )
                )
        elif ext in (".tga", ".jpg", ".jpeg"):
            try:
                png_sub = sanitized_sub.rsplit(".", 1)[0] + ".png"
                with Image.open(tex.path) as img:
                    buf = io.BytesIO()
                    img.convert("RGBA").save(buf, format="PNG")
                dest = f"assets/{mod_ir.mod_id}/textures/{png_sub}"
                mod_ir.generated_pngs.append((dest, buf.getvalue()))
                mod_ir.textures_converted += 1
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Textures",
                        feature_id=tex.rel_path,
                        severity="info",
                        message=f"Converted {ext.upper()} texture to PNG ({png_sub}).",
                    )
                )
            except Exception as exc:
                mod_ir.textures_failed += 1
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Textures",
                        feature_id=tex.rel_path,
                        severity="error",
                        message=f"Failed to convert texture {tex.rel_path} to PNG: {exc}",
                    )
                )
        else:
            mod_ir.textures_failed += 1

    # Pack icon
    if addon.pack_icon and addon.pack_icon.is_file():
        mod_ir.pack_icon_path = addon.pack_icon

    # 3. Sounds
    for snd_file in addon.sound_files:
        mod_ir.sound_files_total += 1
        rel = snd_file.rel_path.replace("\\", "/")
        sub = rel[len("sounds/"):] if rel.startswith("sounds/") else rel
        sanitized_sub = _sanitize_asset_path(sub)
        if snd_file.path.suffix.lower() == ".ogg":
            dest = f"assets/{mod_ir.mod_id}/sounds/{sanitized_sub}"
            mod_ir.asset_copies.append((snd_file.path, dest))
            mod_ir.sound_files_converted += 1
        else:
            mod_ir.sound_files_unsupported += 1
            mod_ir.issues.append(
                ConversionIssue(
                    category="Sounds",
                    feature_id=snd_file.rel_path,
                    severity="warning",
                    message=f"Audio format '{snd_file.path.suffix}' is not natively supported by Java Edition.",
                    suggestion="Transcode to mono OGG Vorbis (.ogg) using ffmpeg: ffmpeg -i input -ac 1 -c:a libvorbis output.ogg",
                )
            )

    for event_name, defn in addon.sound_definitions.items():
        if not isinstance(defn, dict):
            continue
        raw_sounds = defn.get("sounds") or []
        sound_names: List[str] = []
        for s in raw_sounds:
            s_path = s.get("name") if isinstance(s, dict) else str(s)
            if not s_path:
                continue
            s_norm = s_path.replace("\\", "/")
            if s_norm.startswith("sounds/"):
                s_norm = s_norm[len("sounds/"):]
            sound_names.append(f"{mod_ir.mod_id}:{_sanitize_asset_path(s_norm)}")
        clean_event = _sanitize_asset_path(event_name).replace("/", ".")
        mod_ir.sounds.append(
            SoundIR(
                event_name=clean_event,
                sounds=sound_names,
                category=str(defn.get("category") or "neutral"),
            )
        )

    # 4. Particles (copy metadata & texture reference as partial conversion)
    for part_asset in addon.particles:
        mod_ir.particles_total += 1
        data = part_asset.data if isinstance(part_asset.data, dict) else {}
        pe = data.get("particle_effect") or {}
        desc = pe.get("description") or {}
        ident = str(desc.get("identifier") or part_asset.path.stem)
        _, p_path = sanitize_identifier(ident, mod_ir.mod_id)
        basic_render = desc.get("basic_render_parameters") or {}
        raw_tex = str(basic_render.get("texture") or "")
        tex_ref = f"{mod_ir.mod_id}:{_sanitize_asset_path(raw_tex.replace('textures/', ''))}" if raw_tex else f"{mod_ir.mod_id}:particle/{p_path}"
        mod_ir.particle_jsons[p_path] = {"textures": [tex_ref]}
        mod_ir.issues.append(
            ConversionIssue(
                category="Particles",
                feature_id=ident,
                severity="warning",
                bedrock_component="particle_effect",
                message=f"Particle '{ident}' JSON exported as minimal texture list; Bedrock Molang curves/emitters require a custom Java ParticleProvider.",
                suggestion="Implement a custom TextureSheetParticle & ParticleProvider on the client.",
            )
        )

    # 5. Translations (.lang -> en_us.json)
    mod_ir.lang_entries[f"itemGroup.{mod_ir.mod_id}"] = mod_ir.display_name
    for lang_file in addon.lang_files:
        if "en_us" not in lang_file.path.name.lower() and addon.lang_files:
            # Prefer en_US.lang first; still load others only if en_US not present
            if any("en_us" in lf.path.name.lower() for lf in addon.lang_files):
                continue
        try:
            text = lang_file.path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            raw_key, raw_val = line.split("=", 1)
            value = raw_val.split("\t#")[0].strip()
            mapped = _map_lang_key(raw_key, mod_ir.mod_id)
            if mapped:
                mod_ir.lang_entries[mapped[0]] = value

    # 6. UI definitions & functions (tracked honestly)
    for ui_asset in addon.ui_definitions:
        mod_ir.ui_definitions_total += 1
        mod_ir.issues.append(
            ConversionIssue(
                category="UI definitions",
                feature_id=ui_asset.rel_path,
                severity="warning",
                bedrock_component="bedrock_json_ui",
                message=f"Bedrock JSON UI '{ui_asset.rel_path}' cannot be auto-converted to Java Edition.",
                suggestion="Recreate UI layouts using Minecraft's Screen / AbstractContainerScreen Java API.",
            )
        )

    for fn_asset in addon.functions:
        mod_ir.functions_total += 1
        rel = fn_asset.rel_path.replace("\\", "/")
        dest = f"data/{mod_ir.mod_id}/function/{_sanitize_asset_path(rel[len('functions/'):] if rel.startswith('functions/') else rel)}"
        mod_ir.asset_copies.append((fn_asset.path, dest))
        mod_ir.issues.append(
            ConversionIssue(
                category="Functions",
                feature_id=fn_asset.rel_path,
                severity="warning",
                bedrock_component="mcfunction",
                message=f"Function '{fn_asset.rel_path}' copied to data pack; review Bedrock-only command selectors/syntax.",
            )
        )
