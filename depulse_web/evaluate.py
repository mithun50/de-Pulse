"""Scoring a practice run: the answer-key check and the red-team attack.

Both call the repository's own tools in a child process and only parse what they print
or write; nothing here estimates or invents a number. When a tool's output cannot be
understood the field is None and the UI says "not available".
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK_DEV = ROOT / "practice" / "check_dev.py"
REDTEAM = ROOT / "tools" / "redteam.py"
KIT = ROOT / "practice"

_ENV = {"PYTHONIOENCODING": "utf-8"}


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("DEPULSE_SECRET", "RAKSHA_SECRET")}
    env.update(_ENV)
    return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def _num(rx: str, text: str, cast=int, group: int = 1):
    m = re.search(rx, text)
    return cast(m.group(group)) if m else None


def parse_check_dev(text: str) -> dict:
    """Numbers from practice/check_dev.py stdout (run without --show, so no leaked text)."""
    leak_types = [
        {"type": m.group(1), "leaked": int(m.group(2)), "total": int(m.group(3))}
        for m in re.finditer(r"^\s+([A-Z][A-Z_]+)\s+leaked\s+(\d+)\s*/\s*(\d+)", text, re.MULTILINE)
    ]

    def pct_pairs(label: str) -> dict | None:
        m = re.search(label + r": (.+)$", text, re.MULTILINE)
        if not m:
            return None
        return {k.strip(): float(v) for k, v in re.findall(r"([\w ]+?) ([\d.]+)%", m.group(1))}

    kept = re.search(r"MEDICAL DATA KEPT: (\d+) of (\d+)", text)
    link = re.search(r"precision ([\d.]+), recall ([\d.]+), F0\.5 ([\d.]+)", text)
    return {
        "pii_leaked": _num(r"PERSONAL DATA: (\d+) of", text),
        "pii_total": _num(r"PERSONAL DATA: \d+ of (\d+)", text),
        "leak_types": leak_types,
        "leak_by_language": pct_pairs("by language"),
        "leak_by_place": pct_pairs("by hiding place"),
        "canaries_found": _num(r"CANARIES: (\d+) of", text),
        "canaries_total": _num(r"CANARIES: \d+ of (\d+)", text),
        "medical_kept": int(kept.group(1)) if kept else None,
        "medical_total": int(kept.group(2)) if kept else None,
        "link_precision": float(link.group(1)) if link else None,
        "link_recall": float(link.group(2)) if link else None,
        "link_f05": float(link.group(3)) if link else None,
        "wrong_merges": _num(r"wrongly merge different people: (\d+)", text),
        "raw_copies": _num(r"RAW COPIES: (\d+)", text),
    }


def answer_key_check(output_dir: Path, truth: Path) -> dict:
    r = _run([sys.executable, str(CHECK_DEV), "--output", str(output_dir), "--truth", str(truth)])
    if r.returncode != 0:
        return {"ok": False, "error": f"check_dev.py exited with code {r.returncode}"}
    data = parse_check_dev(r.stdout)
    data["ok"] = data["pii_leaked"] is not None
    if not data["ok"]:
        data["error"] = "check_dev.py output was not understood"
    return data


def red_team(output_dir: Path, work: Path) -> dict:
    """tools/redteam.py against the practice voter registry and known facts."""
    dest = work / "attack.json"
    r = _run([sys.executable, str(REDTEAM), "--output", str(output_dir), "--kit", str(KIT), "--json", str(dest)])
    if r.returncode != 0 or not dest.is_file():
        return {"ok": False, "error": f"redteam.py exited with code {r.returncode}"}
    raw = json.loads(dest.read_text(encoding="utf-8"))
    return {
        "ok": True,
        "overall_risk": raw.get("overall_risk"),
        "components": [
            {k: c.get(k) for k in ("name", "raw", "ours", "weight", "kind")}
            for c in raw.get("components", [])
        ],
        "raw": {k: raw.get("raw", {}).get(k) for k in ("records", "patients", "clusters")},
        "ours": {k: raw.get("ours", {}).get(k) for k in ("records", "patients", "pseudonyms", "clusters",
                                                          "unpublished_files")},
    }
