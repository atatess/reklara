"""MET-61: an answer settles its rule for the rest of a check on /kontrol.

Drives web/assets/js/app/flow.js in Node with a fake /api/chat: four rounds of an image-only check
(`tests/js/recheck_rounds.mjs`), then the merge of a settled rule with a later round on its own
(`tests/js/settled_rules.mjs`).
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
FLOW = str(ROOT / "web/assets/js/app/flow.js")


def run_node(script):
    if not NODE:
        pytest.skip("node is not installed")
    out = subprocess.run([NODE, str(ROOT / "tests/js" / script), FLOW],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def run():
    return run_node("recheck_rounds.mjs")


@pytest.fixture(scope="module")
def merge():
    return run_node("settled_rules.mjs")


def test_every_earlier_answer_is_sent_again(run):
    evidence = [r["evidence"] for r in run["requests"]]
    assert len(evidence) == 4
    assert evidence[0] == {}
    for later in evidence[1:]:
        assert later["ortulu_reklam"] == "Hayır"
    assert "indirim_fiyat" in evidence[2] and "indirim_fiyat" in evidence[3]
    assert evidence[3]["sunum"] == "Hayır"


def test_a_rule_is_asked_once(run):
    rules = [q["rule"] for q in run["asked"]]
    assert rules == ["ortulu_reklam", "indirim_fiyat", "sunum", "ispat"]


def test_a_settled_rule_does_not_flip_or_get_a_new_question(run):
    first, *later = run["rounds"]
    # Round 2 settled the collaboration rule at "Bulgu yok"; round 4's review flipped it on the server.
    for rnd in later:
        assert rnd["ortulu_reklam"]["decision"] == "publish"
    # The discount rule may end at "Kontrol et", but it keeps the question that was asked.
    for rnd in later[1:]:
        assert rnd["indirim_fiyat"] == {"decision": "escalate", "question": first["indirim_fiyat"]["question"]}


def test_an_answered_rule_that_comes_back_fix_gets_through(merge):
    worse = merge["worse"]
    assert worse["rules"][0]["decision"] == "fix"
    assert worse["band"] == "fix"
    # The rule holds at "Düzelt" from then on.
    assert worse["settled"] == {"sunum": "fix"}


def test_a_settled_fix_rule_takes_the_newest_fix_text(merge):
    rule = merge["fresh"]["rules"][0]
    assert rule["decision"] == "fix"
    assert (rule["caption"], rule["passes"]) == ("Yeni metin", True)
    # The question and the reason stay the ones it was settled with.
    assert rule["question"] == rule["reason"] == "İndirimden önceki fiyat kaç TL?"
    # The settled map keeps the newest caption too, not just the copy that is shown.
    assert merge["freshStored"] == "Yeni metin"


def test_an_answer_saved_before_this_change_still_settles_its_rule(merge):
    # Older checks store `asked[rule] = true`; the question they asked is in the thread.
    old = merge["oldAsked"]["rules"][0]
    assert old["question"] == old["reason"] == "Dipnot telefonda okunur mu?"
    assert merge["oldAsked"]["settled"] == {"sunum": "escalate"}


def test_a_stored_true_with_no_question_for_that_rule_settles_nothing(merge):
    # Another rule's question in the thread is not this rule's answer.
    plain = merge["oldNoQuestion"]
    assert plain["rules"][0]["question"] == "Sunucunun sorusu?"
    assert plain["settled"] == {}


def test_merging_is_pure(merge):
    # Two calls on one fixture give the same answer and leave the check alone.
    assert merge["pure"] == {"equal": True, "unchanged": True}


def test_a_skip_survives_a_recheck(merge):
    after = merge["afterSkip"]
    assert after["settled"] == "escalate"
    assert after["pending"] is None                     # a skipped rule is not asked again
    again = merge["skip"]["rules"][0]
    assert again["decision"] == "escalate"
    assert again["question"] == after["asked"]           # not the question the recheck would ask


def test_a_settled_rule_the_server_skips_is_still_shown(merge):
    missing = merge["missing"]
    # The server moved the answered rule to `skipped`: it stays in the file with its settled verdict.
    assert [r["rule"] for r in missing["rules"]] == ["sunum", "ispat"]
    answered = missing["rules"][1]
    assert answered["decision"] == "escalate"
    assert answered["question"] == "Belgen var mı?"
    # The overall band and the scope include the rule that was re-added.
    assert missing["band"] == "escalate"
    assert missing["scope"] == ["sunum", "ispat"]
    # No rule is both in `rules` and in `skipped`.
    assert missing["skipped"] == []
    assert missing["settled"] == {"ispat": "escalate"}


def test_the_asked_question_reads_from_both_shapes(merge):
    # MET-57 stores {question, answer}; this branch stores the question alone.
    stored = merge["objectShape"]["rules"][0]
    assert stored["question"] == "Marka anlaşması kapsamında mı?"
    assert stored["reason"] == "Marka anlaşması kapsamında mı?"
    # An object with no question falls back to the server's, and settles nothing.
    plain = merge["noQuestion"]
    assert plain["rules"][0]["question"] == "Sunucunun sorusu?"
    assert plain["settled"] == {}
