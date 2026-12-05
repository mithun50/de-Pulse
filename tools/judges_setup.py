#!/usr/bin/env python3
"""Pre-load a running console with the two runs judges should see.

    python -m depulse_web --runs-dir runs/judges          (in another terminal, prints a link)
    python tools/judges_setup.py --link "<the printed link>"

Starts, through the console's own API: (1) the 200-file practice set, which is scored and
attacked, and (2) samples/judges_demo.zip. Both use the same key, so a patient who appears in
both keeps one code. Prints the run links when both have finished.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--link", required=True, help="the one-time link the console printed")
    ap.add_argument("--key", default="hackbites-2026-demo", help="secret key for both runs")
    a = ap.parse_args()
    u = urlsplit(a.link)
    base = f"{u.scheme}://{u.netloc}"
    with httpx.Client(base_url=base, follow_redirects=False, timeout=120) as c:
        r = c.get("/?" + u.query)                       # sets the session cookie
        if r.status_code != 303:
            print("the link was not accepted:", r.status_code, r.text[:200])
            return 1
        ids = []
        r = c.post("/api/runs", data={"secret": a.key, "source": "practice"})
        r.raise_for_status()
        ids.append(("Practice data set (200 files, scored)", r.json()["id"]))
        z = (ROOT / "samples" / "judges_demo.zip").read_bytes()
        r = c.post("/api/runs", data={"secret": a.key, "source": "upload"},
                   files=[("files", ("judges_demo.zip", z, "application/zip"))])
        r.raise_for_status()
        ids.append(("Judges demo set (13 files, 2 hospitals)", r.json()["id"]))
        for label, rid in ids:
            while True:
                j = c.get(f"/api/runs/{rid}").json()
                if j["status"] in ("done", "failed"):
                    break
                time.sleep(0.5)
            c_ = j.get("summary", {}).get("counts", {}) if j["status"] == "done" else {}
            print(f"{label}: {j['status']}  cleaned {c_.get('files_sanitized')} of {c_.get('files_total')}, "
                  f"held back {c_.get('files_quarantined')}, patients {j.get('summary', {}).get('patients')}")
            print(f"  {base}/#/run/{rid}/overview")
    return 0


if __name__ == "__main__":
    sys.exit(main())
