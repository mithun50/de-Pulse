import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KIT = ROOT / "practice"


@pytest.fixture
def kit():
    if not (KIT / "dev" / "input").is_dir():
        pytest.skip("practice/ data not found in the repo")
    return KIT
