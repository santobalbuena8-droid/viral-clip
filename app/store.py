"""Persistencia local de jobs. Un archivo JSON por job, dentro de data/.

En Cloud Run este módulo se sustituye por Firestore o el payload de Pub/Sub.
El resto del pipeline habla con Job, no con el disco.
"""

from __future__ import annotations

import re
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import data_dir
from app.models import Job
from app.pipeline.errors import PipelineError

_LOCK = threading.Lock()
_JOB_ID = re.compile(r"^[a-f0-9]{12}$")
_CLIP_ID = re.compile(r"^clip-\d+$")


def ensure_data_dir() -> Path:
    root = data_dir()
    (root / "jobs").mkdir(parents=True, exist_ok=True)
    return root


def validate_job_id(job_id: str) -> str:
    if not _JOB_ID.fullmatch(job_id):
        raise PipelineError("Identificador de job no válido.")
    return job_id


def validate_clip_id(clip_id: str) -> str:
    if not _CLIP_ID.fullmatch(clip_id):
        raise PipelineError("Identificador de clip no válido.")
    return clip_id


def job_dir(job_id: str) -> Path:
    return ensure_data_dir() / "jobs" / validate_job_id(job_id)


def job_file(job_id: str) -> Path:
    return job_dir(job_id) / "job.json"


def clip_path(job_id: str, clip_id: str) -> Path:
    path = (job_dir(job_id) / "clips" / f"{validate_clip_id(clip_id)}.mp4").resolve()
    root = job_dir(job_id).resolve()
    if not path.is_relative_to(root):
        raise PipelineError("La ruta del clip se sale del job.")
    return path


def save(job: Job) -> Job:
    job.updated_at = datetime.now(timezone.utc)
    payload = job.model_dump_json(indent=2)
    path = job_file(job.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    with _LOCK:
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(path)
    return job


def load(job_id: str) -> Job | None:
    try:
        path = job_file(job_id)
    except PipelineError:
        return None
    if not path.is_file():
        return None
    with _LOCK:
        raw = path.read_text(encoding="utf-8")
    return Job.model_validate_json(raw)


def purge_sources(job_id: str) -> int:
    """Borra el video descargado y temporales; deja job.json y clips/."""
    root = job_dir(job_id)
    freed = 0
    if not root.is_dir():
        return 0
    for item in root.iterdir():
        if item.name in {"job.json", "clips"}:
            continue
        try:
            if item.is_dir():
                freed += dir_size(item)
                shutil.rmtree(item, ignore_errors=True)
            else:
                freed += item.stat().st_size
                item.unlink()
        except OSError:
            pass
    return freed


def dir_size(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            pass
    return total


def list_jobs() -> list[Job]:
    jobs: list[Job] = []
    for folder in (ensure_data_dir() / "jobs").iterdir():
        if not _JOB_ID.fullmatch(folder.name):
            continue
        try:
            job = load(folder.name)
        except Exception:
            continue
        if job is not None:
            jobs.append(job)
    jobs.sort(key=lambda job: job.created_at, reverse=True)
    return jobs


def delete_job(job_id: str) -> bool:
    root = job_dir(job_id)
    if not root.is_dir():
        return False
    shutil.rmtree(root, ignore_errors=True)
    return True


def cleanup_old(days: int) -> int:
    if days <= 0:
        return 0
    limit = time.time() - days * 86400
    removed = 0
    for job in list_jobs():
        if job.created_at.timestamp() < limit and job.status.value in {"completed", "failed"}:
            if delete_job(job.id):
                removed += 1
    return removed
