"""End-to-end API tests for the FastAPI conversion web backend."""

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from web.app import app


FIXTURES = Path(__file__).parent / "fixtures"
client = TestClient(app)


def test_web_ui_and_full_conversion_flow():
    # Index page loads
    r = client.get("/")
    assert r.status_code == 200
    assert "Bedrock2Java Converter" in r.text

    # Samples list
    r = client.get("/api/samples")
    assert r.status_code == 200
    names = [s["name"] for s in r.json()["samples"]]
    assert "sample_adventure.mcaddon" in names

    # Upload addon
    addon_bytes = (FIXTURES / "sample_adventure.mcaddon").read_bytes()
    r = client.post(
        "/api/addons/upload",
        files={"file": ("sample_adventure.mcaddon", addon_bytes, "application/octet-stream")},
    )
    assert r.status_code == 200
    job_id = r.json()["job_id"]
    assert r.json()["analysis"]["mod_id"] == "ruby_adventure"

    # Convert to Fabric 1.21.1
    r = client.post(
        f"/api/jobs/{job_id}/convert",
        json={"loader": "fabric", "mc_version": "1.21.1", "ai_assist": True},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["validation"]["passed"] is True
    assert any(s["feature"] == "Scripts" and s["status"] == "Requires review" for s in data["summary"])

    # List & read generated Java file
    r = client.get(f"/api/jobs/{job_id}/files")
    assert r.status_code == 200
    file_paths = [f["path"] for f in r.json()["files"]]
    assert any(p.endswith("RubyGolemEntity.java") for p in file_paths)
    java_path = next(p for p in file_paths if p.endswith("RubyGolemEntity.java"))

    r = client.get(f"/api/jobs/{job_id}/file", params={"path": java_path})
    assert r.status_code == 200
    assert "class RubyGolemEntity" in r.json()["content"]

    # Export editable Gradle project ZIP
    r = client.get(f"/api/jobs/{job_id}/export-zip")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content), "r") as zf:
        zip_names = zf.namelist()
        assert any(n.endswith("build.gradle") for n in zip_names)
        assert any(n.endswith("fabric.mod.json") for n in zip_names)

    # Download JAR before building should return 404
    r = client.get(f"/api/jobs/{job_id}/download-jar")
    assert r.status_code == 404
