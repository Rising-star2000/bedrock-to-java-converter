"""Safe extractor for .mcaddon, .mcpack, .zip, and extracted Bedrock directories."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from typing import List


SUPPORTED_ARCHIVE_EXTENSIONS = {".mcaddon", ".mcpack", ".zip"}
NESTED_ARCHIVE_EXTENSIONS = {".mcpack", ".zip"}


class ExtractionError(ValueError):
    """Raised when an input addon cannot be extracted or contains unsafe paths."""


def _is_within(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    """Extract a zip-compatible archive while blocking zip-slip path traversal."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                member_name = member.filename
                if not member_name or member_name.endswith("/"):
                    continue
                normalized = member_name.replace("\\", "/")
                if normalized.startswith("/") or ".." in Path(normalized).parts:
                    raise ExtractionError(
                        f"Unsafe archive entry rejected (path traversal): {member_name}"
                    )
                target_path = (dest_resolved / normalized).resolve()
                if not _is_within(dest_resolved, target_path):
                    raise ExtractionError(
                        f"Unsafe archive entry rejected (escapes root): {member_name}"
                    )
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, open(target_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile as exc:
        raise ExtractionError(f"Invalid zip/mcaddon archive: {archive_path} ({exc})") from exc


def extract_addon(input_path: Path | str, work_dir: Path | str) -> Path:
    """Extract an addon archive or copy/reference an extracted directory.

    Recursively extracts nested .mcpack / .zip files inside .mcaddon bundles.
    Returns the root directory containing the extracted pack tree.
    """
    src = Path(input_path)
    if not src.exists():
        raise ExtractionError(f"Addon path does not exist: {src}")

    dest = Path(work_dir)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    if src.is_dir():
        # Copy directory contents into working directory so original is never mutated.
        for item in src.iterdir():
            if item.name in {"__MACOSX", ".DS_Store"}:
                continue
            target = dest / item.name
            if item.is_dir():
                shutil.copytree(item, target, ignore=shutil.ignore_patterns("__MACOSX", ".DS_Store"))
            else:
                shutil.copy2(item, target)
    elif src.suffix.lower() in SUPPORTED_ARCHIVE_EXTENSIONS:
        safe_extract_zip(src, dest)
    else:
        raise ExtractionError(
            f"Unsupported input format '{src.suffix}'. Expected one of: "
            f".mcaddon, .mcpack, .zip, or a directory."
        )

    # Recursively unpack nested .mcpack / .zip archives (common in .mcaddon bundles).
    # Bound recursion depth to prevent zip bombs.
    for _depth in range(3):
        nested_archives = [
            p for p in dest.rglob("*")
            if p.is_file()
            and p.suffix.lower() in NESTED_ARCHIVE_EXTENSIONS
            and "__MACOSX" not in p.parts
        ]
        if not nested_archives:
            break
        for archive in nested_archives:
            sub_dir = archive.parent / f"{archive.stem}_unpacked"
            counter = 1
            while sub_dir.exists():
                sub_dir = archive.parent / f"{archive.stem}_unpacked_{counter}"
                counter += 1
            safe_extract_zip(archive, sub_dir)
            archive.unlink()

    return dest


def discover_pack_roots(extracted_root: Path) -> List[Path]:
    """Locate all directories containing a manifest.json file."""
    roots: List[Path] = []
    for manifest in sorted(extracted_root.rglob("manifest.json")):
        if "__MACOSX" in manifest.parts:
            continue
        roots.append(manifest.parent)
    return roots
