"""Adaptador HTTP de Viral Clip.

Cloud Run puede servir este módulo tal cual. El trabajo pesado vive en
`app.pipeline.jobs.run_job`, que no depende de la petición.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from contextlib import asynccontextmanager

import re
import secrets

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app import __version__, demo
from app.config import REPO_ROOT, access_pin, analyze_config, data_dir, default_quality, ephemeral_storage, max_duration_sec, output_size, project_days, tunnel_log
from app.models import ClipStatus, CreateJobRequest, DemoJobRequest, Job
from app.pipeline.errors import PipelineError
from app.pipeline.jobs import clip_file, create_job, get_job, run_job
from app import store
from app.store import ensure_data_dir

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    ensure_data_dir()
    try:
        store.cleanup_old(project_days())
    except Exception:
        logging.getLogger(__name__).exception("cleanup failed")
    demo.warm_up_in_background()
    yield


app = FastAPI(
    title="RD Viral Studio",
    version=__version__,
    summary="RD Viral Studio: de un video a clips verticales 9:16.",
    lifespan=_lifespan,
)

# POC local: la app Android y cualquier origen pueden llamar a la API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


_OPEN_PATHS = {"/", "/web.html", "/health", "/public-url", "/favicon.ico", "/demo/sample.mp4", "/demo/source.mp4"}


@app.middleware("http")
async def _pin_guard(request: Request, call_next):
    pin = access_pin()
    if pin and request.method != "OPTIONS" and request.url.path not in _OPEN_PATHS:
        given = request.headers.get("x-viralclip-pin") or request.query_params.get("pin") or ""
        if not secrets.compare_digest(given.strip(), pin):
            return JSONResponse({"detail": "PIN incorrecto o falta el PIN. Escríbelo arriba; este celular lo recuerda."}, status_code=401)
    return await call_next(request)


_TUNNEL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


@app.get("/public-url")
def public_url() -> dict[str, object]:
    url = None
    saved = tunnel_log().with_name("public-url.txt")
    try:
        text = saved.read_text(encoding="utf-8-sig", errors="replace") if saved.is_file() else ""
        found = _TUNNEL.findall(text)
        if found:
            return {"url": found[-1], "web": f"{found[-1]}/web.html"}
    except OSError:
        pass
    try:
        found = _TUNNEL.findall(tunnel_log().read_text(encoding="utf-8", errors="replace"))
        url = found[-1] if found else None
    except OSError:
        pass
    return {"url": url, "web": f"{url}/web.html" if url else None}


def _project_summary(job: Job) -> dict[str, object]:
    ready = [clip for clip in job.clips if clip.status == ClipStatus.ready]
    best = max((clip.virality or 0 for clip in ready), default=None)
    return {
        "id": job.id,
        "title": job.title or job.url.rsplit("/", 1)[-1],
        "url": job.url,
        "status": job.status.value,
        "created_at": job.created_at,
        "duration_sec": job.duration_sec,
        "clips_ready": len(ready),
        "clips_total": len(job.clips),
        "best_virality": best,
    }


@app.get("/probe")
def probe(url: str) -> dict[str, object]:
    """¿Es un directo? La UI lo usa para mostrar «Grabar últimos X minutos»."""
    from app.pipeline.download import probe_live

    try:
        return probe_live(url)
    except Exception as exc:
        return {"is_live": False, "error": str(exc)[:200]}


@app.get("/projects")
def list_projects() -> dict[str, object]:
    jobs = store.list_jobs()
    return {
        "projects": [_project_summary(job) for job in jobs],
        "disk_used_bytes": store.dir_size(data_dir()),
        "auto_delete_days": project_days(),
    }


@app.get("/projects/{job_id}", response_model=Job)
def read_project(job_id: str) -> Job:
    return read_job(job_id)


@app.delete("/projects/{job_id}")
def delete_project(job_id: str) -> dict[str, object]:
    try:
        removed = store.delete_job(job_id)
    except PipelineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="No existe ese proyecto.")
    return {"deleted": job_id}


@app.get("/")
def root():
    return RedirectResponse(url="/web.html", status_code=307)


@app.get("/web.html")
def web_ui() -> FileResponse:
    page = REPO_ROOT / "web.html"
    if not page.is_file():
        raise HTTPException(status_code=404, detail="No está web.html.")
    return FileResponse(page, media_type="text/html; charset=utf-8")


@app.get("/health")
def health(request: Request) -> dict[str, object]:
    pin = access_pin()
    given = request.headers.get("x-viralclip-pin") or request.query_params.get("pin") or ""
    config = analyze_config()
    width, height = output_size()
    return {
        "status": "ok",
        "service": "RD Viral Studio",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "mock_analyze": config.mock,
        "gemini_configured": config.gemini_configured,
        "analyze_error": config.error,
        "max_duration_sec": max_duration_sec(),
        "output_width": width,
        "output_height": height,
        "default_quality": default_quality(),
        "ephemeral_storage": ephemeral_storage(),
        "pin_required": bool(pin),
        "pin_ok": (not pin) or secrets.compare_digest(given.strip(), pin),
    }


@app.post("/jobs/demo", response_model=Job, status_code=202)
def post_demo_job(background: BackgroundTasks, body: DemoJobRequest | None = None) -> Job:
    """Crea clips desde el video de muestra del servidor (sin YouTube)."""
    body = body or DemoJobRequest()
    try:
        source = demo.ensure_source()
        job = create_job(str(source), body.max_clips, body.subtitle_style, body.quality)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HTTPException(status_code=500, detail="Falta el video de muestra en el servidor.") from exc
    except PipelineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    background.add_task(run_job, job.id)
    return job


@app.get("/demo/sample.mp4")
def demo_sample() -> FileResponse:
    """Clip 9:16 ya renderizado, incluido en la imagen: nunca depende de un job."""
    path = demo.ensure_sample_clip()
    if path is None:
        raise HTTPException(status_code=503, detail="El clip de muestra no se pudo preparar. Prueba en unos segundos.")
    return FileResponse(path, media_type="video/mp4", filename="viral-clip-muestra.mp4")


@app.get("/demo/source.mp4")
def demo_source() -> FileResponse:
    try:
        source = demo.ensure_source()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HTTPException(status_code=404, detail="No está el video de muestra.") from exc
    return FileResponse(source, media_type="video/mp4", filename="muestra_45s.mp4")


@app.post("/jobs", response_model=Job, status_code=202)
def post_job(body: CreateJobRequest, background: BackgroundTasks) -> Job:
    try:
        job = create_job(body.resolved_source(), body.max_clips, body.subtitle_style, body.quality, body.live_minutes, body.mode)
    except PipelineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    background.add_task(run_job, job.id)
    return job


@app.get("/jobs/{job_id}", response_model=Job)
def read_job(job_id: str) -> Job:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No existe ese job.")
    return job


@app.get("/jobs/{job_id}/clips/{clip_id}")
def download_clip(job_id: str, clip_id: str) -> FileResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No existe ese job.")
    clip = next((item for item in job.clips if item.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="No existe ese clip.")
    if clip.status != ClipStatus.ready:
        raise HTTPException(status_code=409, detail="El clip todavía no está listo.")
    try:
        path = clip_file(job_id, clip_id)
    except PipelineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo del clip no está.")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"viral-clip-{clip_id}.mp4",
    )
