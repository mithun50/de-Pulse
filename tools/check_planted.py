#!/usr/bin/env python3
"""Check a de-Pulse release against a list of planted personal details.

    python tools/check_planted.py --output <release folder> --key samples/judges_demo_key.json

Searches every cleaned file and every file name in <output>/sanitized for each planted detail
(phone and Aadhaar numbers by their digits, ignoring spaces and dashes) and reports what is still
visible, plus which listed medical values survived. Exit code 1 if anything leaked.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True, help="the folder de-Pulse wrote (holds sanitized/)")
    ap.add_argument("--key", required=True, help="JSON with personal_details and medical_values")
    a = ap.parse_args()
    key = json.loads(Path(a.key).read_text(encoding="utf-8"))
    san = Path(a.output) / "sanitized"
    files = [p for p in san.rglob("*") if p.is_file()]
    blob = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in files)
    blob += "\n" + "\n".join(p.relative_to(san).as_posix() for p in files)
    low, digits = blob.lower(), re.sub(r"\D", "", blob)
    total = left = 0
    for kind, items in key["personal_details"].items():
        for s in items:
            total += 1
            hit = s in digits if kind.endswith("digits") else s.lower() in low
            if hit:
                left += 1
                print(f"LEFT   {kind:26s} {s}")
    kept = [m for m in key.get("medical_values", []) if m in blob]
    print(f"Personal details still visible: {left} of {total}")
    print(f"Medical values kept: {len(kept)} of {len(key.get('medical_values', []))}")
    for m in key.get("medical_values", []):
        if m not in kept:
            print(f"  not kept as written: {m}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
