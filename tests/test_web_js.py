"""The JavaScript the pages decide with, run in Node: tests/js/*.test.mjs import the real modules.
No model is loaded."""

import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
JS_TESTS = Path(__file__).resolve().parent / "js"


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_yes_no_answer_replies_match_the_question():
    """The Evet/Hayır quick replies appear only for a question they can answer."""
    done = subprocess.run([NODE, str(JS_TESTS / "yes_no.test.mjs")], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    report = (done.stdout or "") + (done.stderr or "")
    assert done.returncode == 0, report
    assert "cases pass" in report


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_the_memory_store_hands_back_a_copy():
    """A "?bellek" check must not read its own round in flight back as another tab's (MET-69)."""
    done = subprocess.run([NODE, str(JS_TESTS / "memory_store.test.mjs")], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    report = (done.stdout or "") + (done.stderr or "")
    assert done.returncode == 0, report
    assert "cases pass" in report and "3 cases pass" in report


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_every_check_id_is_thirteen_characters():
    """uid() must not go short: /kontrol/<id> serves the app only for a 13-character ID."""
    done = subprocess.run([NODE, str(JS_TESTS / "uid.test.mjs")], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    report = (done.stdout or "") + (done.stderr or "")
    assert done.returncode == 0, report
    assert "cases pass" in report and "13-13 characters" in report
