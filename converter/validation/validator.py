"""Pre-build and post-build validation system for converted Java mod projects."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from converter.models import ValidationCheck, ValidationReport
from converter.version_adapters import get_version_adapter


_VALID_MOD_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_VALID_RES_PATH = re.compile(r"^[a-z0-9_./-]+$")


def _strip_comments_and_strings(code: str) -> str:
    """Remove Java comments and string literals before checking brace balance."""
    out: List[str] = []
    i = 0
    n = len(code)
    in_str = False
    in_char = False
    esc = False
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
        elif in_char:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == "'":
                in_char = False
            i += 1
        elif ch == "/" and nxt == "/":
            while i < n and code[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
        elif ch == '"':
            in_str = True
            i += 1
        elif ch == "'":
            in_char = True
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


class ProjectValidator:
    """Runs 9 validation checks against a generated Java mod project."""

    def validate(
        self,
        project_dir: Path,
        mod_id: str,
        loader: str,
        mc_version: str,
        compiled: bool | None = None,
        jar_path: Path | None = None,
    ) -> ValidationReport:
        adapter = get_version_adapter(mc_version)
        res_root = project_dir / "src" / "main" / "resources"
        java_root = project_dir / "src" / "main" / "java"
        checks: List[ValidationCheck] = []

        # 1. JSON validation
        json_errors: List[str] = []
        json_files = sorted(res_root.rglob("*.json")) if res_root.exists() else []
        for jf in json_files:
            try:
                json.loads(jf.read_text(encoding="utf-8"))
            except Exception as exc:
                json_errors.append(f"{jf.relative_to(project_dir).as_posix()}: {exc}")
        checks.append(ValidationCheck("JSON files", len(json_errors) == 0, errors=json_errors))

        # 2. Resource path validation
        path_errors: List[str] = []
        if res_root.exists():
            for fp in sorted(res_root.rglob("*")):
                if not fp.is_file():
                    continue
                rel = fp.relative_to(res_root).as_posix()
                if rel.startswith("META-INF/"):
                    continue
                if rel.startswith("assets/") or rel.startswith("data/"):
                    parts = rel.split("/")
                    if len(parts) < 3 or not _VALID_RES_PATH.match(rel.lower()) or rel != rel.lower():
                        path_errors.append(f"Invalid resource path (must be lowercase [a-z0-9_./-]): {rel}")
        checks.append(ValidationCheck("Resource paths", len(path_errors) == 0, errors=path_errors))

        # 3. Mod metadata validation
        meta_errors: List[str] = []
        if not _VALID_MOD_ID.match(mod_id):
            meta_errors.append(f"Invalid mod_id '{mod_id}' (expected ^[a-z][a-z0-9_]{{1,63}}$)")
        if loader == "fabric":
            fmj = res_root / "fabric.mod.json"
            if not fmj.is_file():
                meta_errors.append("Missing src/main/resources/fabric.mod.json")
            else:
                try:
                    data = json.loads(fmj.read_text(encoding="utf-8"))
                    for req_key in ("schemaVersion", "id", "version", "name", "entrypoints", "depends"):
                        if req_key not in data:
                            meta_errors.append(f"fabric.mod.json missing required field '{req_key}'")
                    if data.get("id") != mod_id:
                        meta_errors.append(f"fabric.mod.json id '{data.get('id')}' != '{mod_id}'")
                except Exception as exc:
                    meta_errors.append(f"fabric.mod.json invalid JSON: {exc}")
        elif loader == "neoforge":
            toml = res_root / "META-INF" / "neoforge.mods.toml"
            if not toml.is_file():
                meta_errors.append("Missing META-INF/neoforge.mods.toml")
            else:
                text = toml.read_text(encoding="utf-8")
                if f'modId="{mod_id}"' not in text:
                    meta_errors.append(f"neoforge.mods.toml missing modId=\"{mod_id}\"")
        elif loader == "forge":
            toml = res_root / "META-INF" / "mods.toml"
            if not toml.is_file():
                meta_errors.append("Missing META-INF/mods.toml")
            else:
                text = toml.read_text(encoding="utf-8")
                if f'modId="{mod_id}"' not in text:
                    meta_errors.append(f"mods.toml missing modId=\"{mod_id}\"")
        else:
            meta_errors.append(f"Unknown loader '{loader}'")
        checks.append(ValidationCheck("Mod metadata", len(meta_errors) == 0, errors=meta_errors))

        # 4. Dependencies & target Minecraft compatibility
        dep_errors: List[str] = []
        build_gradle = project_dir / "build.gradle"
        props_file = project_dir / "gradle.properties"
        if not build_gradle.is_file():
            dep_errors.append("Missing build.gradle")
        else:
            bg_text = build_gradle.read_text(encoding="utf-8")
            props_text = props_file.read_text(encoding="utf-8") if props_file.is_file() else ""
            if loader == "fabric":
                if f"minecraft_version={mc_version}" not in props_text:
                    dep_errors.append(f"gradle.properties missing minecraft_version={mc_version}")
                if "fabric-loom" not in bg_text:
                    dep_errors.append("build.gradle missing fabric-loom plugin")
            elif loader == "neoforge":
                if "net.neoforged.moddev" not in bg_text:
                    dep_errors.append("build.gradle missing net.neoforged.moddev plugin")
            elif loader == "forge":
                if "net.minecraftforge.gradle" not in bg_text:
                    dep_errors.append("build.gradle missing net.minecraftforge.gradle plugin")
                if mc_version not in bg_text:
                    dep_errors.append(f"build.gradle does not reference Minecraft {mc_version}")
        checks.append(ValidationCheck("Dependencies & MC compatibility", len(dep_errors) == 0, errors=dep_errors))

        # 5. Missing textures check
        tex_warnings: List[str] = []
        tex_errors: List[str] = []
        models_dir = res_root / "assets" / mod_id / "models"
        if models_dir.exists():
            for mf in sorted(models_dir.rglob("*.json")):
                try:
                    mdata = json.loads(mf.read_text(encoding="utf-8"))
                except Exception:
                    continue
                textures = mdata.get("textures") or {}
                if not isinstance(textures, dict):
                    continue
                for _slot, ref in textures.items():
                    if not isinstance(ref, str) or ref.startswith("#") or ref.startswith("minecraft:"):
                        continue
                    if ":" in ref:
                        ns, tpath = ref.split(":", 1)
                        if ns == mod_id:
                            expected = res_root / "assets" / mod_id / "textures" / f"{tpath}.png"
                            if not expected.is_file():
                                tex_warnings.append(
                                    f"Model {mf.relative_to(res_root).as_posix()} references missing texture: {expected.relative_to(res_root).as_posix()}"
                                )
        checks.append(ValidationCheck("Texture references", len(tex_errors) == 0, errors=tex_errors, warnings=tex_warnings))

        # 6. Entity registrations check
        ent_errors: List[str] = []
        ent_dir_files = list(java_root.rglob("*Entity.java")) if java_root.exists() else []
        all_java_text = "\n".join(
            jf.read_text(encoding="utf-8", errors="replace") for jf in java_root.rglob("*.java")
        ) if java_root.exists() else ""
        for ef in ent_dir_files:
            cls = ef.stem
            if "createAttributes" not in all_java_text or cls not in all_java_text:
                ent_errors.append(f"Entity class '{cls}' missing registration or attributes.")
            base = cls[:-len("Entity")]
            if not any(p.stem == f"{base}Model" for p in java_root.rglob("*Model.java")):
                ent_errors.append(f"Entity '{cls}' missing companion Model class.")
            if not any(p.stem == f"{base}Renderer" for p in java_root.rglob("*Renderer.java")):
                ent_errors.append(f"Entity '{cls}' missing companion Renderer class.")
        checks.append(ValidationCheck("Entity registrations", len(ent_errors) == 0, errors=ent_errors))

        # 7. Recipe definition check
        rec_errors: List[str] = []
        rec_dir = res_root / "data" / mod_id / adapter.recipe_dir
        if rec_dir.exists():
            for rf in sorted(rec_dir.rglob("*.json")):
                try:
                    rdata = json.loads(rf.read_text(encoding="utf-8"))
                except Exception as exc:
                    rec_errors.append(f"{rf.name}: invalid JSON ({exc})")
                    continue
                rtype = rdata.get("type")
                if not rtype:
                    rec_errors.append(f"{rf.name}: missing 'type'")
                if "result" not in rdata:
                    rec_errors.append(f"{rf.name}: missing 'result'")
                elif adapter.mc_version.startswith("1.21") and isinstance(rdata["result"], dict):
                    if "id" not in rdata["result"]:
                        rec_errors.append(f"{rf.name}: 1.21 recipe result must use 'id' key, not 'item'")
                if rtype == "minecraft:crafting_shaped" and (not rdata.get("pattern") or not rdata.get("key")):
                    rec_errors.append(f"{rf.name}: shaped recipe missing 'pattern' or 'key'")
                if rtype == "minecraft:crafting_shapeless" and not rdata.get("ingredients"):
                    rec_errors.append(f"{rf.name}: shapeless recipe missing 'ingredients'")
        checks.append(ValidationCheck("Recipe definitions", len(rec_errors) == 0, errors=rec_errors))

        # 8. Java structural syntax check
        java_errors: List[str] = []
        for jf in sorted(java_root.rglob("*.java")) if java_root.exists() else []:
            raw = jf.read_text(encoding="utf-8", errors="replace")
            stripped = _strip_comments_and_strings(raw)
            if stripped.count("{") != stripped.count("}"):
                java_errors.append(f"{jf.relative_to(project_dir).as_posix()}: unbalanced curly braces")
            if stripped.count("(") != stripped.count(")"):
                java_errors.append(f"{jf.relative_to(project_dir).as_posix()}: unbalanced parentheses")
            if f"class {jf.stem}" not in raw and f"interface {jf.stem}" not in raw:
                java_errors.append(f"{jf.relative_to(project_dir).as_posix()}: class name does not match filename")
            mp_fields = re.findall(r"\bprivate\s+final\s+ModelPart\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*;", stripped)
            seen_mp: set[str] = set()
            for mf in mp_fields:
                if mf in seen_mp:
                    java_errors.append(f"{jf.relative_to(project_dir).as_posix()}: duplicate ModelPart field '{mf}'")
                seen_mp.add(mf)
        checks.append(ValidationCheck("Java source structure", len(java_errors) == 0, errors=java_errors))

        # 9. Java compilation check (when compilation was attempted)
        if compiled is True:
            if jar_path and jar_path.is_file() and jar_path.stat().st_size > 0:
                checks.append(ValidationCheck("Java compilation & JAR", True))
            else:
                checks.append(ValidationCheck("Java compilation & JAR", False, errors=["Build reported success but no distributable JAR was found."]))
        elif compiled is False:
            checks.append(ValidationCheck("Java compilation & JAR", False, errors=["Gradle build failed; inspect build logs."]))
        else:
            checks.append(ValidationCheck("Java compilation & JAR", True, warnings=["Compilation not yet executed (run Build Mod or pass --compile)."]))

        overall_passed = all(c.passed for c in checks)
        return ValidationReport(passed=overall_passed, checks=checks)
