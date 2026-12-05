"""de-Pulse web UI: a local console for running the pipeline and reviewing what it did.

Bind it to 127.0.0.1 only (python -m depulse_web does). It serves its own static files and
loads nothing from the network, so it works on an offline hospital machine.

Access control (the console shows original patient files):
* Host allowlist: requests must name 127.0.0.1 or localhost, which defeats DNS rebinding.
* Access token: python -m depulse_web prints a one-time link with a random token. Opening it
  sets an HttpOnly, SameSite=Strict cookie; every /api call needs that cookie. Other websites
  and other user accounts on the machine cannot use the API without the link.
* Unsafe methods (POST, DELETE) are refused when the browser says they come from another site.
"""
from __future__ import annotations

import hmac
import io
import json
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from depulse import __version__
from depulse.policy import load as load_policy

from . import analysis
from .jobs import MAX_TOTAL_BYTES, PRACTICE_INPUT, ROOT, Job, JobStore, UploadError, _folder_size

STATIC = Path(__file__).resolve().parent / "static"
POLICY = ROOT / "config" / "policy.yaml"
COOKIE = "depulse_session"
LOCAL_HOSTS = ("127.0.0.1", "localhost")
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cache-Control": "no-store",
}


async def _read_all(ups: list[UploadFile]) -> list[bytes]:
    """Read uploads in chunks and stop as soon as the total passes the limit."""
    out, total = [], 0
    for u in ups:
        buf = bytearray()
        while chunk := await u.read(1 << 20):
            total += len(chunk)
            if total > MAX_TOTAL_BYTES:
                raise UploadError("upload too large (limit 500 MB)")
            buf += chunk
        out.append(bytes(buf))
    return out


def _host_name(host_header: str) -> str:
    return urlsplit("//" + host_header).hostname or ""


def create_app(store: JobStore | None = None, token: str | None = None,
               allowed_hosts: tuple[str, ...] = LOCAL_HOSTS) -> FastAPI:
    """token=None turns the access token off (tests, scripted use); the CLI always sets one."""
    app = FastAPI(title="de-Pulse", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    jobs = store or JobStore()
    app.state.jobs = jobs

    def deny(status: int, detail: str) -> JSONResponse:
        return JSONResponse({"detail": detail}, status_code=status)

    @app.middleware("http")
    async def guard(request, call_next):
        resp = await _guarded(request, call_next)
        for k, v in SECURITY_HEADERS.items():
            resp.headers[k] = v
        return resp

    async def _guarded(request, call_next):
        # 1. DNS rebinding: the browser must be talking to this machine by a local name
        if _host_name(request.headers.get("host", "")) not in allowed_hosts:
            return deny(400, "invalid host")
        # 2. cross-site writes (CSRF): refuse unsafe methods from another site
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            site = request.headers.get("sec-fetch-site")
            if site == "cross-site" or (origin and _host_name(urlsplit(origin).netloc) not in allowed_hosts):
                return deny(403, "cross-site request refused")
        if token is not None:
            # 3. the one-time link: /?token=... sets the session cookie, then drops the token from the URL
            given = request.query_params.get("token")
            if request.url.path == "/" and given is not None:
                if not hmac.compare_digest(given, token):
                    return deny(401, "this link is not valid; use the link printed when the console started")
                resp = RedirectResponse("/", status_code=303)
                resp.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/")
                return resp
            # 4. every API call needs the session cookie
            if request.url.path.startswith("/api/"):
                if not hmac.compare_digest(request.cookies.get(COOKIE, ""), token):
                    return deny(401, "locked: open the console with the link printed when it started")
        return await call_next(request)

    def need(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "run not found")
        return job

    def need_done(job_id: str) -> tuple[Job, dict]:
        job = need(job_id)
        if job.status != "done":
            raise HTTPException(409, "this run has not finished")
        try:
            return job, analysis.load_run(job.output_dir, job.input_dir, job.index_file)
        except analysis.RunMissing:
            raise HTTPException(410, "the output of this run is gone") from None

    @app.exception_handler(UploadError)
    async def upload_error(_request, exc: UploadError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    # -- static -------------------------------------------------------------------------
    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    # -- info ---------------------------------------------------------------------------
    @app.get("/api/info")
    def info():
        n, b = _folder_size(PRACTICE_INPUT) if PRACTICE_INPUT.is_dir() else (0, 0)
        return {"version": __version__, "practice": {"available": n > 0, "files": n, "bytes": b}}

    @app.get("/api/policy")
    def policy():
        text = POLICY.read_text(encoding="utf-8") if POLICY.is_file() else ""
        parsed = load_policy(POLICY)
        return {"path": "config/policy.yaml", "text": text,
                "values": {k: v for k, v in parsed.items() if not k.startswith("_")}}

    # -- runs ---------------------------------------------------------------------------
    @app.get("/api/runs")
    def list_runs():
        return [j.public() for j in jobs.list()]

    @app.post("/api/runs")
    async def create_run(
        secret: str = Form(...),
        source: str = Form(...),
        files: list[UploadFile] | None = File(None),
        paths: list[str] | None = Form(None),
    ):
        secret = secret.strip()
        if len(secret) < 8:
            raise HTTPException(400, "the secret must be at least 8 characters")
        if source == "practice":
            job = jobs.create_practice()
        elif source == "upload":
            ups = files or []
            if not ups:
                raise HTTPException(400, "no files were uploaded")
            datas = await _read_all(ups)
            if len(ups) == 1 and (ups[0].filename or "").lower().endswith(".zip") and not paths:
                job = jobs.create_archive(ups[0].filename or "archive.zip", datas[0])
            else:
                names = paths if paths and len(paths) == len(ups) else [u.filename or "" for u in ups]
                job = jobs.create_upload(list(zip(names, datas)))
        else:
            raise HTTPException(400, "unknown source")
        jobs.start(job, secret)
        del secret
        return job.public()

    @app.get("/api/runs/{job_id}")
    def get_run(job_id: str):
        job = need(job_id)
        data = job.public()
        if job.status == "done":
            try:
                run = analysis.load_run(job.output_dir, job.input_dir, job.index_file)
                data["summary"] = analysis.summary(run)
                data["summary"]["unlinked_records"] = analysis.unlinked_records(run)
            except analysis.RunMissing:
                data["summary"] = None
            ev = job.dir / "eval.json"
            data["evaluation"] = json.loads(ev.read_text(encoding="utf-8")) if ev.is_file() else None
        return data

    @app.delete("/api/runs/{job_id}")
    def delete_run(job_id: str):
        jobs.delete(need(job_id))
        return {"deleted": job_id}

    @app.delete("/api/runs/{job_id}/originals")
    def delete_originals(job_id: str):
        jobs.delete_originals(need(job_id))
        return {"originals_deleted": True}

    @app.get("/api/runs/{job_id}/files")
    def run_files(job_id: str):
        _, run = need_done(job_id)
        return run["files"]

    @app.get("/api/runs/{job_id}/files/{i}")
    def run_file(job_id: str, i: int):
        job, run = need_done(job_id)
        try:
            return analysis.file_detail(run, job.output_dir, job.input_dir, i)
        except IndexError:
            raise HTTPException(404, "file not found") from None

    @app.get("/api/runs/{job_id}/patients")
    def run_patients(job_id: str):
        _, run = need_done(job_id)
        return {"patients": analysis.patients(run), "unlinked_records": analysis.unlinked_records(run)}

    @app.get("/api/runs/{job_id}/report")
    def run_report(job_id: str):
        job, _ = need_done(job_id)
        return Response((job.output_dir / "report.json").read_bytes(), media_type="application/json")

    @app.get("/api/runs/{job_id}/sanitized/{i}")
    def download_one(job_id: str, i: int):
        job, run = need_done(job_id)
        if not 0 <= i < len(run["files"]) or not run["files"][i]["output"]:
            raise HTTPException(404, "no sanitized output for this file")
        rel = run["files"][i]["output"]
        path = (job.output_dir / rel).resolve()
        if job.output_dir.resolve() not in path.parents:
            raise HTTPException(404, "file not found")
        return FileResponse(path, filename=rel.rsplit("/", 1)[-1])

    @app.get("/api/runs/{job_id}/download")
    def download_release(job_id: str):
        """The shareable release: sanitized/, report.json, records.jsonl (no quarantine vault)."""
        job, _ = need_done(job_id)
        out = job.output_dir
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in ("report.json", "records.jsonl"):
                if (out / name).is_file():
                    zf.write(out / name, name)
            for p in sorted((out / "sanitized").rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(out).as_posix())
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/zip",
                                 headers={"Content-Disposition": f'attachment; filename="depulse-release-{job.id}.zip"'})

    return app
