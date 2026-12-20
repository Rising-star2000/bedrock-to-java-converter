"""End-to-end Bedrock-to-Java conversion pipeline orchestrator."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable, List, Optional

from converter.ai_assistant.translator import AIAssistantTranslator
from converter.animation_converter.converter import convert_animations
from converter.asset_converter.converter import convert_assets
from converter.bedrock_parser.manifest import to_pascal_case
from converter.bedrock_parser.pack_loader import BedrockAddon, load_bedrock_addon
from converter.block_converter.converter import convert_blocks
from converter.entity_converter.converter import convert_entities
from converter.feature_detector.detector import FeatureReport, detect_features
from converter.item_converter.converter import convert_items
from converter.java_generator.fabric_generator import generate_fabric_project
from converter.java_generator.forge_generator import generate_forge_project
from converter.java_generator.neoforge_generator import generate_neoforge_project
from converter.models import (
    ConversionResult,
    FeatureConversionStatus,
    JavaModIR,
    ValidationReport,
)
from converter.recipe_converter.converter import convert_loot_tables, convert_recipes
from converter.script_converter.converter import convert_scripts
from converter.validation.builder import compile_mod_project
from converter.validation.validator import ProjectValidator
from converter.version_adapters import DEFAULT_MC_VERSION, SUPPORTED_LOADERS, get_version_adapter


def _compute_honest_summary(
    mod_ir: JavaModIR,
    validation: ValidationReport,
) -> List[FeatureConversionStatus]:
    """Build the Conversion Summary table strictly without fake successes."""
    summary: List[FeatureConversionStatus] = []
    val_failed = not validation.passed

    def check_failed(name_substr: str) -> bool:
        return any(name_substr.lower() in c.name.lower() and not c.passed for c in validation.checks)

    # Textures
    if mod_ir.textures_total == 0:
        summary.append(FeatureConversionStatus("Textures", "Not present", details="No texture files found"))
    elif mod_ir.textures_failed > 0 or check_failed("texture"):
        status = "Failed validation" if mod_ir.textures_converted == 0 else "Partially converted"
        summary.append(
            FeatureConversionStatus(
                "Textures",
                status,
                total=mod_ir.textures_total,
                converted=mod_ir.textures_converted,
                unsupported=mod_ir.textures_failed,
                details=f"{mod_ir.textures_converted}/{mod_ir.textures_total} converted, {mod_ir.textures_failed} failed",
            )
        )
    else:
        summary.append(
            FeatureConversionStatus(
                "Textures",
                "Converted",
                total=mod_ir.textures_total,
                converted=mod_ir.textures_converted,
                details=f"{mod_ir.textures_converted}/{mod_ir.textures_total} PNG textures processed",
            )
        )

    # Items
    if not mod_ir.items:
        summary.append(FeatureConversionStatus("Items", "Not present", details="No custom items defined"))
    else:
        sup = sum(1 for i in mod_ir.items if i.support_level == "supported")
        par = sum(1 for i in mod_ir.items if i.support_level == "partial")
        status = "Failed validation" if val_failed else ("Converted" if par == 0 else "Partially converted")
        summary.append(
            FeatureConversionStatus(
                "Items",
                status,
                total=len(mod_ir.items),
                converted=sup,
                partial=par,
                details=f"{sup} full, {par} partial",
            )
        )

    # Blocks
    if not mod_ir.blocks:
        summary.append(FeatureConversionStatus("Blocks", "Not present", details="No custom blocks defined"))
    else:
        sup = sum(1 for b in mod_ir.blocks if b.support_level == "supported")
        par = sum(1 for b in mod_ir.blocks if b.support_level == "partial")
        status = "Failed validation" if val_failed else ("Converted" if par == 0 else "Partially converted")
        summary.append(
            FeatureConversionStatus(
                "Blocks",
                status,
                total=len(mod_ir.blocks),
                converted=sup,
                partial=par,
                details=f"{sup} full, {par} partial",
            )
        )

    # Entities
    if not mod_ir.entities:
        summary.append(FeatureConversionStatus("Entities", "Not present", details="No custom entities defined"))
    else:
        sup = sum(1 for e in mod_ir.entities if e.support_level == "supported")
        par = sum(1 for e in mod_ir.entities if e.support_level == "partial")
        ent_failed = check_failed("entity") or val_failed
        status = "Failed validation" if ent_failed else ("Converted" if par == 0 else "Partially converted")
        summary.append(
            FeatureConversionStatus(
                "Entities",
                status,
                total=len(mod_ir.entities),
                converted=sup,
                partial=par,
                details=f"{sup} full, {par} partial",
            )
        )

    # Recipes & Loot tables
    total_rec = len(mod_ir.recipes) + len(mod_ir.brewing_recipes)
    if total_rec == 0:
        summary.append(FeatureConversionStatus("Recipes", "Not present", details="No recipes defined"))
    else:
        rec_failed = check_failed("recipe")
        status = "Failed validation" if rec_failed else "Converted"
        summary.append(
            FeatureConversionStatus(
                "Recipes",
                status,
                total=total_rec,
                converted=total_rec if not rec_failed else 0,
                details=f"{len(mod_ir.recipes)} JSON + {len(mod_ir.brewing_recipes)} brewing",
            )
        )

    # Animations
    total_anim = len(mod_ir.animations) + len(mod_ir.animation_controllers)
    if total_anim == 0:
        summary.append(FeatureConversionStatus("Animations", "Not present", details="No animations found"))
    else:
        needs_review = any(a.requires_review for a in mod_ir.animations) or bool(mod_ir.animation_controllers)
        sup_a = sum(1 for a in mod_ir.animations if not a.requires_review)
        par_a = total_anim - sup_a
        summary.append(
            FeatureConversionStatus(
                "Animations",
                "Partially converted" if needs_review else "Converted",
                total=total_anim,
                converted=sup_a,
                partial=par_a,
                details=f"{sup_a} full, {par_a} partial/GeckoLib template",
            )
        )

    # Sounds
    if mod_ir.sound_files_total == 0 and not mod_ir.sounds:
        summary.append(FeatureConversionStatus("Sounds", "Not present", details="No audio files found"))
    else:
        status = "Converted" if mod_ir.sound_files_unsupported == 0 else "Partially converted"
        summary.append(
            FeatureConversionStatus(
                "Sounds",
                status,
                total=mod_ir.sound_files_total,
                converted=mod_ir.sound_files_converted,
                unsupported=mod_ir.sound_files_unsupported,
                details=f"{mod_ir.sound_files_converted} OGG copied, {mod_ir.sound_files_unsupported} need transcode",
            )
        )

    # Scripts
    if not mod_ir.script_handlers:
        summary.append(FeatureConversionStatus("Scripts", "Not present", details="No JS/TS scripts found"))
    else:
        review_count = sum(1 for h in mod_ir.script_handlers if h.requires_review)
        summary.append(
            FeatureConversionStatus(
                "Scripts",
                "Requires review" if review_count > 0 else "Converted",
                total=len(mod_ir.script_handlers),
                converted=len(mod_ir.script_handlers) - review_count,
                partial=review_count,
                details=f"{len(mod_ir.script_handlers)} handler(s), {review_count} require manual review",
            )
        )

    # Particles & UI (include only when present for clarity)
    if mod_ir.particles_total > 0:
        summary.append(
            FeatureConversionStatus(
                "Particles",
                "Partially converted",
                total=mod_ir.particles_total,
                partial=mod_ir.particles_total,
                details="Texture metadata exported; custom ParticleProvider required",
            )
        )
    if mod_ir.ui_definitions_total > 0:
        summary.append(
            FeatureConversionStatus(
                "UI definitions",
                "Requires review",
                total=mod_ir.ui_definitions_total,
                unsupported=mod_ir.ui_definitions_total,
                details="Bedrock JSON UI requires manual Java Screen implementation",
            )
        )

    return summary


def analyze_addon(input_path: Path | str, work_dir: Optional[Path] = None) -> tuple[BedrockAddon, FeatureReport]:
    """Extract, parse, and analyze a Bedrock addon."""
    if work_dir is None:
        work_dir = Path(tempfile.mkdtemp(prefix="b2j_analyze_"))
    addon = load_bedrock_addon(input_path, work_dir)
    report = detect_features(addon)
    return addon, report


def convert_addon(
    input_path: Path | str,
    output_root: Path | str,
    loader: str = "fabric",
    mc_version: str = DEFAULT_MC_VERSION,
    compile_jar: bool = False,
    ai_assist: bool = True,
    on_log: Optional[Callable[[str], None]] = None,
) -> ConversionResult:
    """Run the full Bedrock-to-Java conversion pipeline."""
    loader_low = loader.lower()
    if loader_low not in SUPPORTED_LOADERS:
        raise ValueError(f"Unsupported loader '{loader}'. Expected one of: {', '.join(SUPPORTED_LOADERS)}")
    adapter = get_version_adapter(mc_version)

    logs: List[str] = []

    def log(msg: str) -> None:
        logs.append(msg)
        if on_log:
            on_log(msg)

    with tempfile.TemporaryDirectory(prefix="b2j_work_") as tmp_dir:
        log(f"Extracting and parsing '{Path(input_path).name}'...")
        addon = load_bedrock_addon(input_path, Path(tmp_dir))
        log(f"Detected mod '{addon.display_name}' (id={addon.mod_id}, version={addon.version}).")
        log(
            f"Packs: {len(addon.behavior_packs)} BP, {len(addon.resource_packs)} RP, "
            f"{len(addon.script_packs)} Script."
        )

        mod_ir = JavaModIR(
            mod_id=addon.mod_id,
            display_name=addon.display_name,
            version=addon.version,
            description=addon.description,
            authors=addon.authors,
            package_name=f"com.bedrock2java.{addon.mod_id}",
            main_class_name=f"{to_pascal_case(addon.mod_id)}Mod",
            mc_version=mc_version,
            loader=loader_low,  # type: ignore[arg-type]
        )

        log("Converting assets, textures, geometries, sounds, and translations...")
        convert_assets(addon, mod_ir)

        log(f"Converting {len(addon.bp_items)} item(s)...")
        convert_items(addon, mod_ir)

        log(f"Converting {len(addon.bp_blocks)} block(s)...")
        convert_blocks(addon, mod_ir)

        log(f"Converting {len(addon.recipes)} recipe(s) and {len(addon.loot_tables)} loot table(s)...")
        convert_recipes(addon, mod_ir, adapter)
        convert_loot_tables(addon, mod_ir)

        log(f"Converting {len(addon.animations)} animation file(s) and {len(addon.animation_controllers)} controller(s)...")
        convert_animations(addon, mod_ir)

        log(f"Converting {len(addon.bp_entities)} entity definition(s)...")
        convert_entities(addon, mod_ir)

        log(f"Analyzing {len(addon.scripts)} script file(s)...")
        convert_scripts(addon, mod_ir)

        if ai_assist:
            ai = AIAssistantTranslator(enabled=True)
            enriched = ai.enrich_issues(mod_ir)
            log(f"AI Assistant enriched {enriched} unsupported/partial issue(s) with validated suggestions.")

        project_dir = Path(output_root) / mod_ir.mod_id
        log(f"Generating {loader_low.upper()} Gradle project for Minecraft {mc_version} -> {project_dir}...")
        if loader_low == "fabric":
            generate_fabric_project(mod_ir, project_dir, adapter)
        elif loader_low == "neoforge":
            generate_neoforge_project(mod_ir, project_dir, adapter)
        else:
            generate_forge_project(mod_ir, project_dir, adapter)

        validator = ProjectValidator()
        pre_report = validator.validate(project_dir, mod_ir.mod_id, loader_low, mc_version)
        log(
            f"Pre-build validation: {'PASSED' if pre_report.passed else 'FAILED'} "
            f"({pre_report.error_count} error(s), {pre_report.warning_count} warning(s))."
        )

        compiled: Optional[bool] = None
        jar_path: Optional[Path] = None
        build_log = ""

        if compile_jar:
            if not pre_report.passed:
                log("Skipping Gradle build because pre-build validation failed.")
                compiled = False
                build_log = "Pre-build validation failed; fix errors before compiling."
            else:
                log(f"Running Gradle build in {project_dir}...")
                bres = compile_mod_project(project_dir)
                compiled = bres.success
                jar_path = bres.jar_path
                build_log = bres.log
                log(f"Gradle build {'SUCCEEDED' if bres.success else 'FAILED'} (exit code {bres.return_code}).")
                if jar_path:
                    log(f"Distributable JAR created: {jar_path}")

        final_report = validator.validate(
            project_dir,
            mod_ir.mod_id,
            loader_low,
            mc_version,
            compiled=compiled,
            jar_path=jar_path,
        )
        summary = _compute_honest_summary(mod_ir, final_report)

        return ConversionResult(
            mod_id=mod_ir.mod_id,
            display_name=mod_ir.display_name,
            loader=loader_low,
            mc_version=mc_version,
            output_dir=project_dir,
            summary=summary,
            issues=mod_ir.issues,
            validation=final_report,
            compiled=bool(compiled),
            jar_path=jar_path,
            build_log=build_log,
            logs=logs,
        )
