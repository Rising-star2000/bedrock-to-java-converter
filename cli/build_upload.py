"""CI helper to compile a single uploaded mod .zip or raw .mcaddon/.mcpack into a .jar."""

from __future__ import annotations

import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Optional

from converter.bedrock_parser.extractor import safe_extract_zip
from converter.pipeline import convert_addon
from converter.validation.builder import compile_mod_project


SUPPORTED_EXTS = {".zip", ".mcaddon", ".mcpack"}


def _resolve_target_file(
    queue_dir: Path,
    requested_name: str,
    fallback_sample: Path,
) -> Path:
    if requested_name:
        candidate = (queue_dir / Path(requested_name).name).resolve()
        if not candidate.is_file():
            raise FileNotFoundError(f"Requested file not found in {queue_dir}: {candidate.name}")
        return candidate

    uploads = [
        p for p in queue_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    ] if queue_dir.is_dir() else []

    if uploads:
        uploads.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
        return uploads[0]

    if fallback_sample.is_file():
        return fallback_sample

    raise FileNotFoundError(f"No .zip/.mcaddon/.mcpack found in {queue_dir} and no fallback sample present.")


def _zip_contains_gradle_project(archive_path: Path) -> bool:
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            return any(
                name.replace("\\", "/").endswith("build.gradle")
                for name in zf.namelist()
            )
    except zipfile.BadZipFile:
        return False


def _find_gradle_root(extracted_dir: Path) -> Optional[Path]:
    direct = extracted_dir / "build.gradle"
    if direct.is_file():
        return extracted_dir
    matches = sorted(extracted_dir.rglob("build.gradle"), key=lambda p: len(p.parts))
    return matches[0].parent if matches else None


def _patch_duplicate_root_model_part(project_dir: Path) -> int:
    """Repair legacy exported *Model.java files that declare duplicate `ModelPart root;` fields."""
    patched_count = 0
    for mf in sorted(project_dir.rglob("*Model.java")):
        try:
            text = mf.read_text(encoding="utf-8")
        except OSError:
            continue
        if text.count("private final ModelPart root;") < 2:
            continue

        # 1. Rename first (top-level) and second (bone) field declarations.
        updated = text.replace("private final ModelPart root;", "private final ModelPart modelRoot;", 1)
        updated = updated.replace("private final ModelPart root;", "private final ModelPart bone_root;", 1)

        # 2. Constructor parameter & top-level assignment.
        updated = re.sub(r"\(ModelPart\s+root\)", "(ModelPart modelRoot)", updated, count=1)
        updated = updated.replace("this.root = root;", "this.modelRoot = modelRoot;", 1)

        # 3. Child lookups rooted on the top-level modelRoot.
        updated = updated.replace("this.root.getChild(", "this.modelRoot.getChild(")

        # 4. Assignment to the bone named "root"/"Root".
        updated = updated.replace("this.root = this.modelRoot.getChild(", "this.bone_root = this.modelRoot.getChild(")

        # 5. Any remaining bone field accesses (this.root.xRot etc.), preserving this.root().
        updated = updated.replace("this.root.", "this.bone_root.")

        # 6. HierarchicalModel.root() override returns modelRoot.
        updated = re.sub(
            r"public\s+ModelPart\s+root\s*\(\s*\)\s*\{\s*return\s+this\.root;\s*\}",
            "public ModelPart root() { return this.modelRoot; }",
            updated,
        )

        if updated != text:
            mf.write_text(updated, encoding="utf-8")
            patched_count += 1
            print(f"[build-upload] Applied duplicate 'root' ModelPart compatibility patch: {mf.name}")
    return patched_count


def _extract_gradle_errors(log: str, max_lines: int = 80) -> str:
    """Pull compiler/task error lines out before Gradle's verbose stacktrace."""
    if not log:
        return "(no Gradle log captured)"
    lines = log.splitlines()
    hits: list[str] = []
    for i, line in enumerate(lines):
        if any(tok in line for tok in ("error:", "FAILURE:", "What went wrong:", "> Task :compileJava", "BUILD FAILED")):
            start = max(0, i)
            end = min(len(lines), i + 3)
            for snippet_line in lines[start:end]:
                if snippet_line not in hits:
                    hits.append(snippet_line)
        if len(hits) >= max_lines:
            break
    if hits:
        return "\n".join(hits[:max_lines])
    return "\n".join(lines[-max_lines:])


def _write_summary(lines: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    text = "\n".join(lines) + "\n"
    print(text)
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(text)


def build_from_upload(
    queue_dir: Path,
    out_dir: Path,
    work_dir: Path,
    requested_name: str = "",
    loader: str = "fabric",
    mc_version: str = "1.21.1",
    fallback_sample: Optional[Path] = None,
) -> Path:
    repo_root = Path(__file__).resolve().parent.parent
    sample = fallback_sample or (repo_root / "tests" / "fixtures" / "sample_adventure.mcaddon")

    target = _resolve_target_file(queue_dir, requested_name, sample)
    print(f"[build-upload] Selected input: {target}")

    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if _zip_contains_gradle_project(target):
        mode = "Exported Java Mod ZIP"
        extract_dir = work_dir / "extracted_project"
        safe_extract_zip(target, extract_dir)
        project_dir = _find_gradle_root(extract_dir)
        if not project_dir:
            raise RuntimeError("Archive looked like a Gradle project, but build.gradle was not found after extraction.")
        print(f"[build-upload] Detected exported Gradle project at: {project_dir}")

        patched = _patch_duplicate_root_model_part(project_dir)
        if patched:
            print(f"[build-upload] Patched {patched} legacy *Model.java file(s) for duplicate 'root' bone collision.")

        bres = compile_mod_project(project_dir)
        if not bres.success or not bres.jar_path or not bres.jar_path.is_file():
            err_summary = _extract_gradle_errors(bres.log)
            print("\n=== Extracted Gradle / javac Errors ===")
            print(err_summary)
            print("=======================================\n")
            _write_summary([
                "## Mod JAR Build Failed",
                f"- **Input**: `{target.name}` ({mode})",
                f"- **Exit code**: `{bres.return_code}`",
                "",
                "```text",
                err_summary[:3500],
                "```",
            ])
            raise RuntimeError(f"Gradle build failed (exit code {bres.return_code}).")

        print(bres.log[-2000:])
        jar_dest = out_dir / bres.jar_path.name
        shutil.copy2(bres.jar_path, jar_dest)
        report_src = project_dir / "CONVERSION_REPORT.md"
        if report_src.is_file():
            shutil.copy2(report_src, out_dir / "CONVERSION_REPORT.md")

        _write_summary([
            "## Mod JAR Build Succeeded",
            f"- **Input**: `{target.name}` ({mode})",
            f"- **Built JAR**: `{jar_dest.name}` ({jar_dest.stat().st_size:,} bytes)",
            "- Download **`compiled-mod-jar`** under **Artifacts** below and unzip once to get your `.jar`.",
        ])
        return jar_dest

    # Raw Bedrock .mcaddon / .mcpack / .zip
    mode = "Raw Bedrock Addon"
    res = convert_addon(
        input_path=target,
        output_root=work_dir / "converted",
        loader=loader,
        mc_version=mc_version,
        compile_jar=True,
        ai_assist=True,
        on_log=lambda m: print(f"[b2j] {m}"),
    )
    if not res.compiled or not res.jar_path or not res.jar_path.is_file():
        err_summary = _extract_gradle_errors(res.build_log)
        print("\n=== Extracted Gradle / javac Errors ===")
        print(err_summary)
        print("=======================================\n")
        _write_summary([
            "## Mod JAR Build Failed",
            f"- **Input**: `{target.name}` ({mode})",
            f"- **Loader / MC**: `{loader}` / `{mc_version}`",
            f"- **Validation passed**: `{res.validation.passed if res.validation else False}`",
            "",
            "```text",
            err_summary[:3500],
            "```",
        ])
        raise RuntimeError("Conversion/compilation did not produce a distributable JAR.")

    jar_dest = out_dir / res.jar_path.name
    shutil.copy2(res.jar_path, jar_dest)
    report_src = res.output_dir / "CONVERSION_REPORT.md"
    if report_src.is_file():
        shutil.copy2(report_src, out_dir / "CONVERSION_REPORT.md")

    summary_rows = [
        f"| {r.feature} | {r.status} | {r.details} |"
        for r in res.summary
    ]
    _write_summary([
        "## Mod JAR Build Succeeded",
        f"- **Input**: `{target.name}` ({mode})",
        f"- **Mod ID**: `{res.mod_id}` (`{loader}` / Minecraft `{mc_version}`)",
        f"- **Built JAR**: `{jar_dest.name}` ({jar_dest.stat().st_size:,} bytes)",
        "",
        "| Feature | Status | Details |",
        "|---------|--------|---------|",
        *summary_rows,
        "",
        "Download **`compiled-mod-jar`** under **Artifacts** below and unzip once to get your `.jar`.",
    ])
    return jar_dest


def main() -> int:
    queue_dir = Path(os.environ.get("B2J_QUEUE_DIR", "build-queue"))
    out_dir = Path(os.environ.get("B2J_OUT_DIR", "/tmp/b2j_ci_out"))
    work_dir = Path(os.environ.get("B2J_WORK_DIR", "/tmp/b2j_ci_build"))
    requested_name = os.environ.get("B2J_INPUT_FILE", "").strip()
    loader = os.environ.get("B2J_LOADER", "fabric").strip().lower()
    mc_version = os.environ.get("B2J_MC_VERSION", "1.21.1").strip()

    try:
        jar_path = build_from_upload(
            queue_dir=queue_dir,
            out_dir=out_dir,
            work_dir=work_dir,
            requested_name=requested_name,
            loader=loader,
            mc_version=mc_version,
        )
        print(f"[build-upload] SUCCESS: {jar_path}")
        return 0
    except Exception as exc:
        print(f"[build-upload] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
