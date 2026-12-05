"""Read a finished run back for the UI: file index, before/after view, patients.

Every value comes from the run's own files: the input folder, report.json, records.jsonl
and sanitized/. report.json lists files in the pipeline's input order (relative POSIX path,
sorted), so input i pairs with report entry i; the SHA-256 of each pair is checked.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from depulse.ingest import decode
from depulse.model import Quarantine

TOKEN = re.compile(r"\s+|[0-9A-Za-zऀ-ॿ_]+|[^\s0-9A-Za-zऀ-ॿ_]")
MAX_VIEW_BYTES = 2 * 1024 * 1024        # larger files are offered as a download only
MAX_DIFF_TOKENS = 60000                 # above this the texts are shown without highlights
TEXT_EXT = {"csv", "tsv", "json", "txt", "md", "log", "note", "xml", "html", "jsonl", "ndjson", "psv"}


class RunMissing(FileNotFoundError):
    pass


def input_entries(inp: Path) -> list[Path]:
    """Same walk and order as depulse.cli.main."""
    entries = []
    for root, dirs, fnames in os.walk(inp, followlinks=False):
        dirs.sort()
        for n in fnames:
            entries.append(Path(root) / n)
    entries.sort(key=lambda p: p.relative_to(inp).as_posix())
    return entries


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _kind(rel: str) -> str:
    ext = rel.rsplit(".", 1)[-1].lower() if "." in rel.rsplit("/", 1)[-1] else ""
    return ext or "none"


def input_index(inp: Path) -> list[dict]:
    """Path, size and SHA-256 of every input file, in pipeline order (no content)."""
    return [{"input": p.relative_to(inp).as_posix(), "size": p.stat().st_size, "sha256": _sha(p)}
            for p in input_entries(inp)]


@lru_cache(maxsize=32)
def _load(out_dir: str, inp_dir: str, stamp: float, index_file: str | None = None) -> dict:
    out, inp = Path(out_dir), Path(inp_dir)
    rep_path = out / "report.json"
    if not rep_path.is_file():
        raise RunMissing("report.json not found")
    report = json.loads(rep_path.read_text(encoding="utf-8"))
    records = []
    rec_path = out / "records.jsonl"
    if rec_path.is_file():
        for line in rec_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    if index_file and Path(index_file).is_file():
        entries = json.loads(Path(index_file).read_text(encoding="utf-8"))   # saved at the end of the run
    else:
        entries = input_index(inp)
    rfiles = report.get("files", [])
    per_out = defaultdict(list)
    for r in records:
        per_out[r["file"]].append(r)
    files = []
    paired = len(entries) == len(rfiles)
    for i, e in enumerate(entries):
        rel, size, sha = e["input"], e["size"], e["sha256"]
        rf = rfiles[i] if paired else {}
        if paired and rf.get("input_sha256") != sha:
            paired = False
            rf = {}
        recs = per_out.get(rf.get("output") or "", [])
        files.append({
            "i": i, "input": rel, "folder": rel.split("/", 1)[0] if "/" in rel else "(top level)",
            "kind": _kind(rel), "size": size, "sha256": sha,
            "status": rf.get("status"), "reason": rf.get("reason"), "output": rf.get("output"),
            "records": len(recs), "linked": sum(1 for r in recs if r.get("patient")),
            "patients": len({r["patient"] for r in recs if r.get("patient")}),
        })
    return {"report": report, "records": records, "files": files, "paired": paired}


def load_run(out: Path, inp: Path, index_file: Path | None = None) -> dict:
    rep = out / "report.json"
    stamp = rep.stat().st_mtime if rep.is_file() else 0.0
    if index_file and index_file.is_file():
        stamp += index_file.stat().st_mtime_ns / 1e18 + index_file.stat().st_size   # re-read after a rewrite
    return _load(str(out), str(inp), stamp, str(index_file) if index_file else None)


def summary(run: dict) -> dict:
    rep = run["report"]
    files = run["files"]
    patients = {r["patient"] for r in run["records"] if r.get("patient")}
    reasons = Counter(f["reason"] or "unknown" for f in files if f["status"] == "quarantined")
    folders = defaultdict(lambda: {"files": 0, "sanitized": 0, "quarantined": 0, "records": 0})
    for f in files:
        b = folders[f["folder"]]
        b["files"] += 1
        b[f["status"] or "quarantined"] = b.get(f["status"] or "quarantined", 0) + 1
        b["records"] += f["records"]
    return {
        "counts": rep.get("counts", {}),
        "entities": rep.get("entities", {}),
        "timing": rep.get("timing", {}),
        "resources": rep.get("resources", {}),
        "schema": rep.get("schema"),
        "patients": len(patients),
        "quarantine_reasons": dict(reasons.most_common()),
        "folders": [{"folder": k, **v} for k, v in sorted(folders.items())],
        "paired": run["paired"],
    }


def _tokens(s: str) -> list[str]:
    return TOKEN.findall(s)


def diff_segments(a: str, b: str) -> dict:
    """Side-by-side segments: left keeps equal and removed text, right equal and added."""
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) + len(tb) > MAX_DIFF_TOKENS:
        return {"left": [["eq", a]], "right": [["eq", b]], "highlighted": False, "changes": None}
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    left: list[list[str]] = []
    right: list[list[str]] = []

    def push(side, op, text):
        if not text:
            return
        if side and side[-1][0] == op:
            side[-1][1] += text
        else:
            side.append([op, text])

    changes = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        A, B = "".join(ta[i1:i2]), "".join(tb[j1:j2])
        if op == "equal":
            push(left, "eq", A)
            push(right, "eq", B)
            continue
        if A.strip() or B.strip():
            changes += 1
        push(left, "del", A)
        push(right, "ins", B)
    return {"left": left, "right": right, "highlighted": True, "changes": changes}


def _read_text(p: Path, original: bool) -> tuple[str | None, str | None, str | None]:
    """(text, encoding, why not shown)."""
    if not p.is_file():
        return None, None, "deleted after the run" if original else "missing"
    if p.stat().st_size > MAX_VIEW_BYTES:
        return None, None, "too large to preview"
    raw = p.read_bytes()
    if original:
        try:
            text, enc = decode(raw)
        except Quarantine:
            return None, None, "not decodable as text"
    else:
        text, enc = raw.decode("utf-8", errors="replace"), "utf-8"
    if "\x00" in text:
        return None, enc, "binary content"
    return text, enc, None


def file_detail(run: dict, out: Path, inp: Path, i: int) -> dict:
    if not 0 <= i < len(run["files"]):
        raise IndexError(i)
    f = run["files"][i]
    orig, enc, why_orig = _read_text(inp / f["input"], original=True)
    detail = {**f, "encoding": enc, "original_note": why_orig, "sanitized_note": None, "diff": None,
              "records_detail": [r for r in run["records"] if r["file"] == f["output"]] if f["output"] else []}
    if f["output"]:
        san, _, why_san = _read_text(out / f["output"], original=False)
        detail["sanitized_note"] = why_san
        if orig is not None and san is not None:
            detail["diff"] = diff_segments(orig, san)
        elif san is not None:
            detail["diff"] = {"left": [], "right": [["eq", san]], "highlighted": False, "changes": None}
    elif orig is not None:
        detail["diff"] = {"left": [["eq", orig]], "right": [], "highlighted": False, "changes": None}
    return detail


def patients(run: dict) -> list[dict]:
    by_out = {f["output"]: f for f in run["files"] if f["output"]}
    groups: dict[str, list] = defaultdict(list)
    for r in run["records"]:
        if r.get("patient"):
            groups[r["patient"]].append(r)
    result = []
    for psn, recs in groups.items():
        files = sorted({r["file"] for r in recs})
        result.append({
            "pseudonym": psn,
            "records": [{"file": r["file"], "loc": r["loc"], "i": by_out[r["file"]]["i"] if r["file"] in by_out else None,
                         "folder": by_out[r["file"]]["folder"] if r["file"] in by_out else None} for r in recs],
            "n_records": len(recs),
            "n_files": len(files),
            "folders": sorted({by_out[f]["folder"] for f in files if f in by_out}),
        })
    result.sort(key=lambda p: (-p["n_records"], p["pseudonym"]))
    return result


def unlinked_records(run: dict) -> int:
    return sum(1 for r in run["records"] if not r.get("patient"))
