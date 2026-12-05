"""The judges' demo set must release none of its 71 planted personal details."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "samples" / "judges_demo"
KEY = ROOT / "samples" / "judges_demo_key.json"


@pytest.mark.skipif(not DATA.is_dir(), reason="samples/judges_demo not in this checkout")
def test_judges_demo_releases_no_planted_detail(tmp_path):
    env = dict(os.environ, DEPULSE_SECRET="judges-test-key", PYTHONIOENCODING="utf-8")
    run = subprocess.run([sys.executable, "main.py", "--input", str(DATA), "--output", str(tmp_path / "out")],
                         cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert "quarantined 2" in run.stdout                      # the scanned PDF and the broken JSON
    chk = subprocess.run([sys.executable, "tools/check_planted.py", "--output", str(tmp_path / "out"), "--key", str(KEY)],
                         cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    assert "Personal details still visible: 0 of 71" in chk.stdout, chk.stdout
    assert "Medical values kept: 12 of 12" in chk.stdout, chk.stdout


DATA2 = ROOT / "data"
KEY2 = ROOT / "samples" / "data_key.json"


@pytest.mark.skipif(not DATA2.is_dir(), reason="data/ not in this checkout")
def test_data_csvs_release_no_planted_detail(tmp_path):
    env = dict(os.environ, DEPULSE_SECRET="judges-test-key", PYTHONIOENCODING="utf-8")
    run = subprocess.run([sys.executable, "main.py", "--input", str(DATA2), "--output", str(tmp_path / "out")],
                         cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    chk = subprocess.run([sys.executable, "tools/check_planted.py", "--output", str(tmp_path / "out"), "--key", str(KEY2)],
                         cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    assert "Personal details still visible: 0 of 89" in chk.stdout, chk.stdout
    assert "Medical values kept: 15 of 15" in chk.stdout, chk.stdout
