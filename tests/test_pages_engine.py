"""Parity tests verifying the browser JS converter (pages/js/) passes Python's ProjectValidator."""

import json
import subprocess
from pathlib import Path

import pytest

from converter.validation.validator import ProjectValidator


REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"
VERIFY_SCRIPT = REPO_ROOT / "tests" / "verify_pages_engine.mjs"


@pytest.mark.parametrize("loader", ["fabric", "neoforge", "forge"])
def test_pages_js_engine_passes_python_validator(tmp_path, loader):
    proc = subprocess.run(
        ["node", str(VERIFY_SCRIPT), str(FIXTURES / "sample_adventure.mcaddon"), str(tmp_path / loader), loader, "1.21.1"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["validation"]["passed"] is True, payload["validation"]

    proj_dir = Path(payload["projectDir"])
    assert (proj_dir / ".github" / "workflows" / "build-mod.yml").is_file()
    assert (proj_dir / "CONVERSION_REPORT.md").is_file()
    assert any(proj_dir.rglob("RubyGolemEntity.java"))
    assert any(proj_dir.rglob("RubyGolemModel.java"))
    assert any(proj_dir.rglob("ModScriptEvents.java"))
    assert any(proj_dir.rglob("*.png"))

    report = ProjectValidator().validate(proj_dir, payload["modId"], loader, "1.21.1")
    assert report.passed is True, report.to_dict()
    assert report.error_count == 0
