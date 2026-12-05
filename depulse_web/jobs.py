"""Runs of the de-Pulse pipeline started from the web UI.

Each run lives in runs/ui/<id>/ (git-ignored): job.json (metadata, never the secret),
input/ (uploaded files only; the practice set is read in place), output/ (what main.py
writes) and eval.json (practice runs: the answer-key check and the red-team attack).

The pipeline runs as a child process: it blocks sockets and pops the secret from its own
environment, which must not touch the web server. The secret is passed only in that
child's environment and is never written anywhere.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import evaluate

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "ui"
PRACTICE_INPUT = ROOT / "practice" / "dev" / "input"
PRACTICE_TRUTH = ROOT / "practice" / "dev" / "truth" / "truth.json"

PIPELINE_STAGES = ["ingest", "learn", "detect", "link", "privacy", "rewrite", "report"]
EVAL_STAGES = ["evaluate", "attack"]

MAX_FILES = 5000
MAX_TOTAL_BYTES = 500 * 1024 * 1024
JOB_ID = re.compile(r"^[0-9a-f]{12}$")


class UploadError(ValueError):
    """The upload cannot be accepted (bad path, too large, broken archive)."""


@dataclass
class Job:
    id: str
    created: float
    source: str                      # "practice" or "upload"
    label: str
    status: str = "queued"           # queued, running, done, failed
    stage: str | None = None
    stages: list[str] = field(default_factory=list)
    error: str | None = None
    started: float | None = None
    finished: float | None = None
    input_files: int = 0
    input_bytes: int = 0
    stdout: str | None = None
    originals_deleted: bool = False

    @property
    def dir(self) -> Path:
        return RUNS / self.id

    @property
    def input_dir(self) -> Path:
        return PRACTICE_INPUT if self.source == "practice" else self.dir / "input"

    @property
    def output_dir(self) -> Path:
        return self.dir / "output"

    @property
    def index_file(self) -> Path:
        return self.dir / "index.json"

    @property
    def has_truth(self) -> bool:
        return self.source == "practice" and PRACTICE_TRUTH.is_file()

    def save(self) -> None:
        tmp = self.dir / "job.json.tmp"
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(tmp, self.dir / "job.json")

    def public(self) -> dict:
        d = asdict(self)
        d["has_truth"] = self.has_truth
        d["elapsed"] = round((self.finished or time.time()) - self.started, 2) if self.started else None
        return d


def safe_rel(name: str) -> str:
    """A safe relative POSIX path for an uploaded file, or UploadError."""
    p = name.replace("\\", "/").strip()
    parts = [x for x in p.split("/") if x not in ("",)]
    if not parts or p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        raise UploadError(f"refused path: {name!r}")
    for x in parts:
        if x in (".", "..") or any(ord(c) < 32 for c in x) or len(x) > 255:
            raise UploadError(f"refused path: {name!r}")
    return "/".join(parts)


def _strip_common_root(rels: list[str]) -> list[str]:
    """A folder upload names every file 'chosen_folder/...': drop that shared first part."""
    if len(rels) > 1 and all("/" in r for r in rels):
        first = {r.split("/", 1)[0] for r in rels}
        if len(first) == 1:
            return [r.split("/", 1)[1] for r in rels]
    return rels


def _folder_size(p: Path) -> tuple[int, int]:
    n = b = 0
    for f in p.rglob("*"):
        if f.is_file():
            n += 1
            b += f.stat().st_size
    return n, b


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        RUNS.mkdir(parents=True, exist_ok=True)
        for meta in sorted(RUNS.glob("*/job.json")):
            try:
                job = Job(**json.loads(meta.read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001 - a broken leftover run is skipped, not fatal
                continue
            if job.status in ("queued", "running"):
                job.status, job.error = "failed", "the server stopped during this run"
                job.save()
            self._jobs[job.id] = job

    # -- lookup ---------------------------------------------------------------------
    def get(self, job_id: str) -> Job | None:
        if not JOB_ID.match(job_id or ""):
            return None
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    # -- create ---------------------------------------------------------------------
    def _new(self, source: str, label: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], created=time.time(), source=source, label=label)
        job.stages = PIPELINE_STAGES + (EVAL_STAGES if job.has_truth else [])
        job.dir.mkdir(parents=True)
        return job

    def create_practice(self) -> Job:
        if not PRACTICE_INPUT.is_dir():
            raise UploadError("the practice data set is not in this checkout (practice/dev/input)")
        job = self._new("practice", "Practice data set (synthetic)")
        job.input_files, job.input_bytes = _folder_size(PRACTICE_INPUT)
        return self._register(job)

    def create_upload(self, files: list[tuple[str, bytes]], label: str | None = None) -> Job:
        """files: (relative path as sent by the browser, content)."""
        if not files:
            raise UploadError("no files were uploaded")
        if len(files) > MAX_FILES:
            raise UploadError(f"too many files (limit {MAX_FILES})")
        total = sum(len(b) for _, b in files)
        if total > MAX_TOTAL_BYTES:
            raise UploadError("upload too large (limit 500 MB)")
        rels = _strip_common_root([safe_rel(n) for n, _ in files])
        if len(set(rels)) != len(rels):
            raise UploadError("two uploaded files have the same path")
        job = self._new("upload", label or f"{len(rels)} uploaded file{'s' if len(rels) != 1 else ''}")
        try:
            for rel, (_, data) in zip(rels, files):
                dest = job.input_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        except Exception:
            shutil.rmtree(job.dir, ignore_errors=True)
            raise
        job.input_files, job.input_bytes = len(rels), total
        return self._register(job)

    def create_archive(self, name: str, data: bytes) -> Job:
        """A .zip upload: extract its regular files (no links, no paths outside it)."""
        import io
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise UploadError("the archive is not a valid ZIP file") from None
        files: list[tuple[str, bytes]] = []
        total = 0
        with zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                mode = (info.external_attr >> 16) & 0o170000
                if mode and mode != 0o100000:          # symlinks and other special entries
                    continue
                total += info.file_size
                if total > MAX_TOTAL_BYTES:
                    raise UploadError("archive expands past the 500 MB limit")
                if len(files) >= MAX_FILES:
                    raise UploadError(f"archive holds more than {MAX_FILES} files")
                files.append((info.filename, zf.read(info)))
        if not files:
            raise UploadError("the archive holds no files")
        stem = Path(name).stem or "archive"
        return self.create_upload(files, label=f"{stem}.zip ({len(files)} files)")

    def _register(self, job: Job) -> Job:
        job.save()
        with self._lock:
            self._jobs[job.id] = job
        return job

    # -- run ------------------------------------------------------------------------
    def start(self, job: Job, secret: str) -> None:
        if not secret:
            raise UploadError("a secret is required")
        job.status, job.started = "running", time.time()
        job.save()
        threading.Thread(target=self._run, args=(job, secret), daemon=True).start()

    def _run(self, job: Job, secret: str) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("DEPULSE_SECRET", "RAKSHA_SECRET")}
        env.update(DEPULSE_SECRET=secret, PYTHONIOENCODING="utf-8")
        del secret
        try:
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), "--progress",
                 "--input", str(job.input_dir), "--output", str(job.output_dir)],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace")
            env.clear()
            other = []
            assert proc.stderr is not None
            for line in proc.stderr:
                line = line.strip()
                if line.startswith("stage: "):
                    job.stage = line[7:]
                    job.save()
                elif line:
                    other.append(line)
            out = proc.stdout.read() if proc.stdout else ""
            rc = proc.wait()
            job.stdout = out.strip() or None
            if rc != 0:
                # stderr carries exception class names and fixed messages only (guard.py)
                raise RuntimeError("; ".join(other[-3:]) or f"pipeline exited with code {rc}")
            # path, size and hash of each input (no content): the results stay readable
            # after the uploaded originals are deleted
            from .analysis import input_index
            job.index_file.write_text(json.dumps(input_index(job.input_dir)), encoding="utf-8")
            if job.has_truth:
                job.stage = "evaluate"
                job.save()
                result = {"check": evaluate.answer_key_check(job.output_dir, PRACTICE_TRUTH)}
                job.stage = "attack"
                job.save()
                result["attack"] = evaluate.red_team(job.output_dir, job.dir)
                (job.dir / "eval.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            job.status = "done"
        except Exception as exc:  # noqa: BLE001 - shown to the operator, the run is marked failed
            job.status, job.error = "failed", str(exc) or exc.__class__.__name__
        finally:
            job.stage = None if job.status == "done" else job.stage
            job.finished = time.time()
            job.save()

    # -- delete ---------------------------------------------------------------------
    def delete_originals(self, job: Job) -> None:
        """Remove the uploaded copy and keep the clean output (uploads only)."""
        if job.source != "upload":
            raise UploadError("the sample data is not a copy and cannot be deleted here")
        if job.status != "done" or not job.index_file.is_file():
            raise UploadError("originals can be deleted once the run has finished")
        # Original file names often hold patient names (Discharge_Summary_<name>.txt), so
        # they go too: each file is listed under its cleaned name, which the pipeline
        # already stripped of personal details, or a neutral name if it was held back.
        from .analysis import load_run
        run = load_run(job.output_dir, job.input_dir, job.index_file)
        index = json.loads(job.index_file.read_text(encoding="utf-8"))
        for i, (entry, f) in enumerate(zip(index, run["files"])):
            if f.get("output"):
                entry["input"] = f["output"].removeprefix("sanitized/")
            else:
                ext = Path(entry["input"]).suffix.lower()
                entry["input"] = f"held-back/file-{i + 1}{ext if len(ext) <= 8 else ''}"
        tmp = job.index_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(index), encoding="utf-8")
        os.replace(tmp, job.index_file)
        shutil.rmtree(job.input_dir, ignore_errors=True)
        job.originals_deleted = True
        job.label = f"{job.input_files} uploaded files (originals deleted)"
        job.save()

    def delete(self, job: Job) -> None:
        if job.status == "running":
            raise UploadError("this run is still in progress")
        with self._lock:
            self._jobs.pop(job.id, None)
        shutil.rmtree(job.dir, ignore_errors=True)
