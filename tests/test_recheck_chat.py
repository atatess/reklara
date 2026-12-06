"""The chat flow's own test (MET-65): `tests/js/recheck_chat.mjs`, run with Node.

The web app has no build step, so its flow is exercised as the browser loads it. Node is the only
requirement; the test needs no browser and no model, and is skipped when Node is not installed.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "js" / "recheck_chat.mjs"

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def test_recheck_chat():
    run = subprocess.run([NODE, str(SCRIPT)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "cases pass" in run.stdout
