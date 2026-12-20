"""Real Gradle builder for compiling generated Java mods into distributable JARs."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class BuildResult:
    success: bool
    jar_path: Optional[Path]
    log: str
    return_code: int


def find_distributable_jar(project_dir: Path) -> Optional[Path]:
    """Locate the main distributable mod JAR in build/libs/ (ignoring sources/dev/javadoc jars)."""
    libs_dir = project_dir / "build" / "libs"
    if not libs_dir.is_dir():
        return None
    candidates = [
        p for p in sorted(libs_dir.glob("*.jar"))
        if not any(p.name.endswith(sfx) for sfx in ("-sources.jar", "-dev.jar", "-javadoc.jar", "-all.jar"))
        and p.stat().st_size > 0
    ]
    if not candidates:
        return None
    # Prefer the largest valid jar (remapped Fabric jar)
    candidates.sort(key=lambda p: p.stat().st_size, reverse=True)
    return candidates[0]


def compile_mod_project(
    project_dir: Path,
    task: str = "build",
    timeout_seconds: int = 600,
) -> BuildResult:
    """Invoke Gradle inside project_dir to compile the generated mod and produce a .jar."""
    gradle_bin = shutil.which("gradle")
    if not gradle_bin:
        gradlew = project_dir / "gradlew"
        if gradlew.is_file():
            gradle_bin = str(gradlew)
        else:
            return BuildResult(
                success=False,
                jar_path=None,
                log="Gradle executable not found on PATH and no gradlew wrapper present.",
                return_code=-1,
            )

    cmd = [gradle_bin, task, "--no-daemon", "--stacktrace"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout_seconds,
        )
        jar_path = find_distributable_jar(project_dir) if proc.returncode == 0 else None
        return BuildResult(
            success=proc.returncode == 0 and (task != "build" or jar_path is not None),
            jar_path=jar_path,
            log=proc.stdout or "",
            return_code=proc.returncode,
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return BuildResult(
            success=False,
            jar_path=None,
            log=f"{partial}\n\n[ERROR] Gradle build timed out after {timeout_seconds} seconds.",
            return_code=-2,
        )
    except Exception as exc:
        return BuildResult(
            success=False,
            jar_path=None,
            log=f"[ERROR] Failed to execute Gradle: {exc}",
            return_code=-3,
        )
