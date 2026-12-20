"""FastAPI backend for the Bedrock-to-Java Conversion Web Interface."""

from __future__ import annotations

import shutil
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from converter.models import ConversionResult
from converter.pipeline import analyze_addon, convert_addon
from converter.validation.builder import compile_mod_project
from converter.validation.validator import ProjectValidator
from converter.version_adapters import DEFAULT_MC_VERSION, SUPPORTED_LOADERS, list_supported_mc_versions


REPO_ROOT = Path(__file__).resolve().parent.parent
WORK_ROOT = REPO_ROOT / ".work" / "web_jobs"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
STATIC_DIR = Path(__file__).resolve().parent / "static"

WORK_ROOT.mkdir(parents=True, exist_ok=True)


@dataclass
class JobState:
    job_id: str
    input_path: Path
    source_name: str
    analysis: dict
    conversion: Optional[ConversionResult] = None
    logs: List[str] = field(default_factory=list)


JOBS: Dict[str, JobState] = {}

app = FastAPI(
    title="Bedrock2Java Converter",
    version="0.1.0",
    description="Convert Minecraft Bedrock Edition addons into native Java Edition mods.",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ConvertRequest(BaseModel):
    loader: str = "fabric"
    mc_version: str = DEFAULT_MC_VERSION
    ai_assist: bool = True


class ImportFolderRequest(BaseModel):
    folder_path: str


class LoadSampleRequest(BaseModel):
    sample_name: str = "sample_adventure.mcaddon"


def _get_job(job_id: str) -> JobState:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/meta")
def get_meta() -> dict:
    return {
        "loaders": list(SUPPORTED_LOADERS),
        "mc_versions": list_supported_mc_versions(),
        "default_mc_version": DEFAULT_MC_VERSION,
    }


@app.get("/api/samples")
def list_samples() -> dict:
    samples = []
    if FIXTURES_DIR.is_dir():
        for p in sorted(FIXTURES_DIR.iterdir()):
            if p.suffix.lower() in (".mcaddon", ".mcpack", ".zip"):
                samples.append({"name": p.name, "size_bytes": p.stat().st_size})
    return {"samples": samples}


@app.post("/api/samples/load")
def load_sample(req: LoadSampleRequest) -> dict:
    target = (FIXTURES_DIR / req.sample_name).resolve()
    if not target.is_file() or target.parent != FIXTURES_DIR.resolve():
        raise HTTPException(status_code=404, detail=f"Sample '{req.sample_name}' not found.")
    job_id = uuid.uuid4().hex[:12]
    job_dir = WORK_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    staged = job_dir / target.name
    shutil.copy2(target, staged)
    try:
        _addon, report = analyze_addon(staged, job_dir / "extracted")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = JobState(job_id=job_id, input_path=staged, source_name=target.name, analysis=report.to_dict())
    JOBS[job_id] = state
    return {"job_id": job_id, "source_name": target.name, "analysis": state.analysis}


@app.post("/api/addons/upload")
async def upload_addon(file: UploadFile = File(...)) -> dict:
    filename = Path(file.filename or "addon.mcaddon").name
    ext = Path(filename).suffix.lower()
    if ext not in (".mcaddon", ".mcpack", ".zip"):
        raise HTTPException(status_code=400, detail=f"Unsupported file extension '{ext}'. Use .mcaddon, .mcpack, or .zip.")
    job_id = uuid.uuid4().hex[:12]
    job_dir = WORK_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    staged = job_dir / filename
    with open(staged, "wb") as dst:
        shutil.copyfileobj(file.file, dst)
    try:
        _addon, report = analyze_addon(staged, job_dir / "extracted")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = JobState(job_id=job_id, input_path=staged, source_name=filename, analysis=report.to_dict())
    JOBS[job_id] = state
    return {"job_id": job_id, "source_name": filename, "analysis": state.analysis}


@app.post("/api/addons/import-folder")
def import_folder(req: ImportFolderRequest) -> dict:
    folder = Path(req.folder_path).expanduser().resolve()
    if not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {folder}")
    job_id = uuid.uuid4().hex[:12]
    job_dir = WORK_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        _addon, report = analyze_addon(folder, job_dir / "extracted")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = JobState(job_id=job_id, input_path=folder, source_name=folder.name, analysis=report.to_dict())
    JOBS[job_id] = state
    return {"job_id": job_id, "source_name": folder.name, "analysis": state.analysis}


@app.get("/api/jobs/{job_id}/analysis")
def get_analysis(job_id: str) -> dict:
    job = _get_job(job_id)
    return {"job_id": job.job_id, "source_name": job.source_name, "analysis": job.analysis}


@app.post("/api/jobs/{job_id}/convert")
def run_conversion(job_id: str, req: ConvertRequest) -> dict:
    job = _get_job(job_id)
    if req.loader.lower() not in SUPPORTED_LOADERS:
        raise HTTPException(status_code=400, detail=f"Unsupported loader '{req.loader}'.")
    out_root = WORK_ROOT / job_id / "output" / req.loader.lower()
    out_root.mkdir(parents=True, exist_ok=True)
    try:
        result = convert_addon(
            input_path=job.input_path,
            output_root=out_root,
            loader=req.loader.lower(),
            mc_version=req.mc_version,
            compile_jar=False,
            ai_assist=req.ai_assist,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job.conversion = result
    job.logs = list(result.logs)
    return result.to_dict()


@app.get("/api/jobs/{job_id}/files")
def list_generated_files(job_id: str) -> dict:
    job = _get_job(job_id)
    if not job.conversion or not job.conversion.output_dir.exists():
        raise HTTPException(status_code=400, detail="Run conversion before browsing generated files.")
    root = job.conversion.output_dir
    files = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith(("build/", ".gradle/")):
            continue
        files.append({"path": rel, "size": p.stat().st_size})
    return {"mod_id": job.conversion.mod_id, "files": files}


@app.get("/api/jobs/{job_id}/file")
def read_generated_file(job_id: str, path: str = Query(...)) -> dict:
    job = _get_job(job_id)
    if not job.conversion:
        raise HTTPException(status_code=400, detail="Run conversion first.")
    root = job.conversion.output_dir.resolve()
    target = (root / path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid file path.") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    binary_exts = {".png", ".ogg", ".wav", ".jpg", ".jpeg", ".jar", ".zip"}
    if target.suffix.lower() in binary_exts:
        return {"path": path, "binary": True, "size": target.stat().st_size, "content": f"[Binary asset: {target.stat().st_size} bytes]"}
    return {"path": path, "binary": False, "size": target.stat().st_size, "content": target.read_text(encoding="utf-8", errors="replace")}


@app.get("/api/jobs/{job_id}/export-zip")
def export_project_zip(job_id: str) -> FileResponse:
    job = _get_job(job_id)
    if not job.conversion or not job.conversion.output_dir.exists():
        raise HTTPException(status_code=400, detail="Run conversion before exporting project.")
    root = job.conversion.output_dir
    zip_path = WORK_ROOT / job_id / f"{job.conversion.mod_id}-{job.conversion.loader}-{job.conversion.mc_version}-src.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if rel.startswith(("build/", ".gradle/")):
                continue
            zf.write(p, arcname=f"{job.conversion.mod_id}/{rel}")
    return FileResponse(zip_path, filename=zip_path.name, media_type="application/zip")


@app.post("/api/jobs/{job_id}/build")
def build_mod_jar(job_id: str) -> dict:
    job = _get_job(job_id)
    if not job.conversion or not job.conversion.output_dir.exists():
        raise HTTPException(status_code=400, detail="Run conversion before building the JAR.")
    conv = job.conversion
    if conv.validation and not conv.validation.passed:
        return JSONResponse(
            status_code=400,
            content={"detail": "Pre-build validation failed; fix errors before compiling.", "validation": conv.validation.to_dict()},
        )
    bres = compile_mod_project(conv.output_dir)
    conv.compiled = bres.success
    conv.jar_path = bres.jar_path
    conv.build_log = bres.log
    validator = ProjectValidator()
    conv.validation = validator.validate(
        conv.output_dir, conv.mod_id, conv.loader, conv.mc_version,
        compiled=bres.success, jar_path=bres.jar_path,
    )
    conv.logs.append(f"Gradle build {'SUCCEEDED' if bres.success else 'FAILED'} (exit code {bres.return_code}).")
    return conv.to_dict()


@app.get("/api/jobs/{job_id}/download-jar")
def download_jar(job_id: str) -> FileResponse:
    job = _get_job(job_id)
    if not job.conversion or not job.conversion.compiled or not job.conversion.jar_path or not job.conversion.jar_path.is_file():
        raise HTTPException(status_code=404, detail="No compiled JAR available. Run Build Mod first.")
    return FileResponse(
        job.conversion.jar_path,
        filename=job.conversion.jar_path.name,
        media_type="application/java-archive",
    )
