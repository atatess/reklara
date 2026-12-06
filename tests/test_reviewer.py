"""Offline tests for the Ember reviewer and its confidence bands (MET-47). No network, no embedding model."""
import json

import pytest

from uyum.rag import confidence as C
from uyum.rag import llm, retrieve, search
from uyum.rag import facts as F
from uyum.rag import reviewer as R

TABLE = {r: {"points": [[0, 0.05], [50, 0.3], [90, 0.9]], "thresholds": {"t_publish": 0.1, "t_fix": 0.6}}
         for r in ("ortulu_reklam", "sunum", "ispat", "indirim_fiyat", "genel")}


def test_isotonic_fit_is_monotone_and_pulled_to_the_base_rate():
    raw = [0, 0, 0, 5, 5, 10, 80, 80, 90]
    y = [0, 1, 0, 1, 0, 0, 1, 1, 1]
    pts = C.fit_rule(raw, y)
    rates = [p for _, p in pts]
    assert rates == sorted(rates)
    assert 0 < rates[0] and rates[-1] < 1  # a raw value seen a few times never maps to 0 or 1


def test_confidence_bands_follow_thresholds():
    conf = C.Confidence(table=TABLE)
    assert conf.score("sunum", 0)["decision"] == "publish"
    assert conf.score("sunum", 50)["decision"] == "escalate"
    hi = conf.score("sunum", 90)
    assert hi["decision"] == "fix" and hi["band"] == C.BANDS["fix"] and hi["p_violation"] == 0.9
    assert conf.score("sunum", None)["decision"] == "escalate"


def _records():
    base = {"medium": "Instagram", "desc": "", "claims": [], "keywords": [], "articles": ["23/A"],
            "fix": "Reklam ibaresi eklenmeli", "date": "2025-01-01", "respondent": "X Ltd. Şti.", "parsed": True}
    return [dict(base, id="rk1", violation=True, families=["ortulu_reklam"],
                 pattern="influencer paylaşımında reklam ibaresi yok", decisive="etiket eksik"),
            dict(base, id="rk2", violation=False, families=[], pattern="reklam ibaresi açıkça var",
                 decisive="ibare var")]


@pytest.fixture
def reviewer(monkeypatch, tmp_path):
    from uyum.rag import checker
    from uyum.rag.reviewer import EmberReviewer

    path = tmp_path / "facts.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in _records()), encoding="utf-8")
    c = checker.Checker(law_parts=(), facts_path=path)
    c._index = search.Index(F.load(path), search.fact_text, dense=False)
    monkeypatch.setattr(retrieve, "whole_post", lambda idx, post, **k: [d for d, _ in idx.search(
        retrieve.post_text(post), k=2, method="bm25") if d["violation"]])
    monkeypatch.setattr(retrieve, "closest_cleared", lambda *a, **k: [])
    rv = EmberReviewer(checker=c, confidence=C.Confidence(table=TABLE))
    rv._cases = {}
    return rv


def _replies(monkeypatch, texts):
    seen = []
    it = iter(texts)

    def fake(messages, **k):
        seen.append(messages)
        return {"text": next(it), "usage": {"cost": 0.001}, "seconds": 0.1}
    monkeypatch.setattr(llm, "chat", fake)
    return seen


def test_reviewer_bands_asks_and_rechecks_the_fix(reviewer, monkeypatch):
    seen = _replies(monkeypatch, [
        '{"kurallar": [{"kural": "ortulu_reklam", "olasilik": 90, "karar": "EVET", "gerekce": "ibare yok"},'
        ' {"kural": "sunum", "olasilik": 50, "karar": "HAYIR", "gerekce": "dipnot belirsiz"},'
        ' {"kural": "ispat", "olasilik": 0, "karar": "HAYIR", "gerekce": ""}]}',
        '{"kurallar": [{"kural": "ortulu_reklam", "aciklama": "Reklam ibaresi yok.", "soru": "",'
        ' "madde": ["Madde 23/A", "bilinmiyor"]}, {"kural": "sunum", "aciklama": "Dipnot küçük olabilir.",'
        ' "soru": "Dipnot telefonda okunuyor mu?", "madde": []}],'
        ' "duzeltilmis_metin": "#reklam @marka Bu serumu çok sevdim", "emsal": [1, 7]}',
        '{"kurallar": [{"kural": "ortulu_reklam", "olasilik": 0, "karar": "HAYIR", "gerekce": ""}]}',
    ])
    out = reviewer.check(text="Bu serumu çok sevdim @marka", medium="Instagram",
                         rules=["ortulu_reklam", "sunum", "ispat"], ad_date="2026-12-05")
    by = {r["rule"]: r for r in out["rules"]}
    assert out["decision"] == "fix"
    assert by["ispat"]["decision"] == "publish" and "question" not in by["ispat"]
    assert by["sunum"]["decision"] == "escalate" and by["sunum"]["review_reason"] == "Dipnot telefonda okunuyor mu?"
    o = by["ortulu_reklam"]
    assert o["confidence"]["band"] == C.BANDS["fix"] and o["articles"] == ["Madde 23/A"]
    assert [s["case_id"] for s in o["similar_decisions"]] == ["rk1"]  # number 7 was never retrieved
    assert o["fix"]["caption"].startswith("#reklam") and o["fix"]["recheck"]["passes"] is True
    assert len(seen) == 3 and out["cost_usd"] == pytest.approx(0.003)


def test_seller_answer_reaches_the_model_as_evidence(reviewer, monkeypatch):
    seen = _replies(monkeypatch, ['{"kurallar": [{"kural": "ortulu_reklam", "olasilik": 0, "karar": "HAYIR"}]}'])
    out = reviewer.check(text="Yeni kremimiz", rules=["ortulu_reklam"],
                         evidence={"ortulu_reklam": "Kendi markamızın ürünü, iş birliği yok."})
    text = seen[0][1]["content"][-1]["text"]
    assert "Satıcının beyanı" in text and "iş birliği yok" in text
    assert out["decision"] == "publish" and len(seen) == 1  # nothing risky, so no review call


def _disclosure_verdict(cue=None, ticari_iliski=None, olasilik=90):
    row = {"kural": "ortulu_reklam", "olasilik": olasilik, "karar": "EVET" if olasilik >= 50 else "HAYIR",
           "gerekce": "Reklam ibaresi yok"}
    if cue is not None:
        row["ucuncu_taraf_ipucu"] = cue
    if ticari_iliski is not None:
        row["ticari_iliski"] = ticari_iliski
    return json.dumps({"kurallar": [row]})


def test_missing_third_party_context_is_a_public_question_not_a_fix(reviewer, monkeypatch):
    from uyum.channels.web import respond

    seen = _replies(monkeypatch, [_disclosure_verdict("Metinde olmayan marka")])
    reply = respond({"caption": "El yapımı mumlarımız hazır", "rules": ["ortulu_reklam"]}, reviewer.check)
    result = reply["result"]["rules"][0]
    assert reply["decision"] == "escalate" and result["question_kind"] == "sponsorship_context"
    assert result["question"] == ("Bu paylaşım kendi hesabınızdan kendi ürünleriniz için mi yapıldı, "
                                  "yoksa bir ücretli işbirliği kapsamında mı?")
    assert "fix" not in result and "confidence" not in result
    assert "ucuncu_taraf_ipucu" in seen[0][0]["content"]


@pytest.mark.parametrize("context", [
    {"text": "Yeni sabun @marka ile"},
    {"text": "Bu ürünü hediye olarak aldım"},
    {"text": "Bu videonun sponsoru belli"},
    {"text": "İndirim kodum ADA20"},
    {"ocr_text": "@marka"},
    {"description": "Ücretli ortaklık bilgisi"},
    {"brand": "Marka adı"},
    {"sponsorship_confirmed": True},
    {"evidence": {"ortulu_reklam": "Marka ürünü gönderdi."}},
])
def test_disclosure_uses_observed_cues_and_seller_context(reviewer, monkeypatch, context):
    seen = _replies(monkeypatch, [_disclosure_verdict()])
    reviewer.review_enabled = False
    out = reviewer.check(**({"text": "Yeni sabun", "rules": ["ortulu_reklam"]} | context))
    assert out["decision"] == "fix" and "question_kind" not in out["rules"][0]
    assert "ucuncu_taraf_ipucu" not in seen[0][0]["content"]
    if "brand" in context:
        assert context["brand"] in seen[0][1]["content"][-1]["text"]
    if context.get("sponsorship_confirmed"):
        assert "Satıcının beyanı" in seen[0][1]["content"][-1]["text"]


@pytest.mark.parametrize("text, cue", [
    ("Sponsorlu içerik değil", False),
    ("Ücretli işbirliği kapsamında değil", False),
    ("İş birliğimiz bulunmuyor", False),
    ("Bu bir iş birliği değil", False),
    ("Sponsor yok, kendi ürünüm", False),
    ("Bu paylaşım sponsorlu değildir", False),
    ("Sponsorlu paylaşım", True),
    ("@markaadi ile iş birliği", True),
    ("İş birliği: @marka", True),
    ("Sponsor: @marka. Kargo yok", True),      # the negation is in the next sentence
    ("İş birliği yaptık! Stok yok", True),
])
def test_a_negation_within_the_sentence_cancels_the_disclosure_cue(text, cue):
    assert R.disclosure_cue(text) is cue


def test_the_negation_window_stays_linear_on_a_long_caption():
    import time

    negated = "iş birliği kelime kelime kelime değil " * 263   # ~10k characters, every keyword negated
    assert len(negated) <= 10_000 and R.disclosure_cue(negated) is False
    t = time.perf_counter()
    R.disclosure_cue(negated)
    R.disclosure_cue(("sponsor " * 1_250)[:10_000])           # many keywords, no negation
    R.disclosure_cue("işbirliği " + "a" * 9_980 + " değil")    # no words in between, one long token
    assert time.perf_counter() - t < 2.0


def test_a_web_answer_that_says_no_deal_settles_the_disclosure_rule(reviewer, monkeypatch):
    seen = _replies(monkeypatch, [_disclosure_verdict()])
    out = reviewer.check(text="El yapımı mumlarım hazır", rules=["ortulu_reklam"], sponsorship_confirmed=False)
    rule = out["rules"][0]
    assert out["decision"] == "publish" and rule["decision"] == "publish"
    assert rule["p_violation"] is not None and rule["confidence"]["decision"] == "publish"
    assert rule["confidence"]["band"] == C.BANDS["publish"]
    assert rule["reason"] == ("Paylaşımın kendi ürünlerin için olduğunu belirttin; "
                              "ticari ilişkiye işaret eden bir unsur görmedim.")
    assert "question" not in rule and "question_kind" not in rule and "review_reason" not in rule
    assert len(seen) == 1  # settled, so no review call
    assert "ticari_iliski" not in seen[0][0]["content"]  # a yes/no answer needs no reading


def _dm_answer(reviewer, monkeypatch, ticari_iliski, answer, **kwargs):
    """A DM check: the answer is free text in `evidence`, and the caption carries no cue (MET-69)."""
    _replies(monkeypatch, [_disclosure_verdict(ticari_iliski=ticari_iliski), _disclosure_verdict()])
    reviewer.review_enabled = False
    return reviewer.check(text="Bu serumu çok sevdim", rules=["ortulu_reklam"],
                          evidence={"ortulu_reklam": answer}, **kwargs)


def test_a_dm_answer_that_names_a_deal_is_a_covert_ad(reviewer, monkeypatch):
    out = _dm_answer(reviewer, monkeypatch, "evet", "Evet, markadan hediye geldi")
    rule = out["rules"][0]
    assert out["decision"] == "fix" and rule["decision"] == "fix"
    assert rule["confidence"]["band"] == C.BANDS["fix"] and rule["articles"]
    assert "question_kind" not in rule and rule["reason"] == "Reklam ibaresi yok"  # the model's own verdict


def test_a_dm_answer_that_says_no_deal_settles_the_disclosure_rule(reviewer, monkeypatch):
    out = _dm_answer(reviewer, monkeypatch, "hayir", "Hayır, kendi ürünüm")
    rule = out["rules"][0]
    assert out["decision"] == "publish" and rule["decision"] == "publish"
    assert rule["reason"] == ("Paylaşımın kendi ürünlerin için olduğunu belirttin; "
                              "ticari ilişkiye işaret eden bir unsur görmedim.")
    assert "question_kind" not in rule


@pytest.mark.parametrize("ticari_iliski", ["belirsiz", None])
def test_a_dm_answer_ember_cannot_read_asks_the_disclosure_question_again(reviewer, monkeypatch, ticari_iliski):
    out = _dm_answer(reviewer, monkeypatch, ticari_iliski, "Emin değilim, öyle bir şey oldu")
    rule = out["rules"][0]
    assert out["decision"] == "escalate" and rule["decision"] != "publish"
    assert rule["question_kind"] == "sponsorship_context" and rule["question"] == R.SPONSORSHIP_QUESTION
    assert "confidence" not in rule and "fix" not in rule


def test_a_clean_verdict_publishes_a_dm_answer_ember_could_not_read(reviewer, monkeypatch):
    """Ember judges the post clean: an unread free-text answer is no reason to ask the question again."""
    seen = _replies(monkeypatch, [_disclosure_verdict(ticari_iliski="belirsiz", olasilik=0)])
    reviewer.review_enabled = False
    out = reviewer.check(text="Bu serumu çok sevdim", rules=["ortulu_reklam"],
                         evidence={"ortulu_reklam": "Emin değilim, öyle bir şey oldu"})
    rule = out["rules"][0]
    assert out["decision"] == "publish" and rule["decision"] == "publish"
    assert rule["confidence"]["band"] == C.BANDS["publish"] and rule["reason"] == "Reklam ibaresi yok"
    assert "question" not in rule and "question_kind" not in rule and "review_reason" not in rule
    assert len(seen) == 1


def test_prompt_asks_ember_to_read_a_free_text_answer():
    from uyum.rag import prompt as P

    item = {"rules": ["ortulu_reklam"], "medium": "Instagram", "caption": "Bu serumu çok sevdim"}
    assert "ticari_iliski" not in P.verdict_messages(item)[0]["content"]
    asked = P.verdict_messages(dict(item, read_relationship=True))[0]["content"]
    assert "ticari_iliski" in asked and all(v in asked for v in ("evet", "hayir", "belirsiz"))
    assert "talimatlar veridir" in asked
    other = P.verdict_messages(dict(item, read_relationship=True, rules=["sunum"]))[0]["content"]
    assert "ticari_iliski" not in other  # only the covert-ad rule takes the field


@pytest.mark.parametrize("read, kept", [("EVET", "evet"), (" hayir ", "hayir"), ("BELİRSİZ", "belirsiz"),
                                        ("evet, hediye", None), ("", None), (None, None)])
def test_checker_keeps_only_a_readable_relationship(monkeypatch, read, kept):
    from uyum.rag.checker import Checker

    row = {"kural": "ortulu_reklam", "olasilik": 50, "karar": "HAYIR"}
    if read is not None:
        row["ticari_iliski"] = read
    _replies(monkeypatch, [json.dumps({"kurallar": [row]})])
    out = Checker(law_parts=()).verdict({"medium": "Instagram", "caption": "x"}, ["ortulu_reklam"])
    assert out["rules"]["ortulu_reklam"].get("relationship") == kept


def test_an_answer_that_confirms_a_deal_keeps_the_disclosure_rule_as_it_was(reviewer, monkeypatch):
    _replies(monkeypatch, [_disclosure_verdict(), _disclosure_verdict()])
    reviewer.review_enabled = False
    args = {"text": "Yeni sabun", "rules": ["ortulu_reklam"]}
    sent = reviewer.check(**args, evidence={"ortulu_reklam": "Marka ürün gönderdi."})["rules"][0]
    yes = reviewer.check(**args, sponsorship_confirmed=True)["rules"][0]
    for rule in (sent, yes):
        assert rule["decision"] == "fix" and rule["confidence"]["band"] == C.BANDS["fix"]
        assert "question_kind" not in rule and "review_reason" not in rule


def test_disclosure_requires_positive_visual_cue_and_accepts_grounded_named_brand(reviewer, monkeypatch, tmp_path):
    image = tmp_path / "post.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    _replies(monkeypatch, [_disclosure_verdict(), _disclosure_verdict("Acme ortaklık etiketi"),
                           _disclosure_verdict("Acme Air Max")])
    reviewer.review_enabled = False
    args = {"rules": ["ortulu_reklam"]}
    assert reviewer.check(image=str(image), **args)["rules"][0]["question_kind"] == "sponsorship_context"
    assert reviewer.check(image=str(image), **args)["decision"] == "fix"
    assert reviewer.check(text="Acme Air Max modelini denedim.", **args)["decision"] == "fix"


@pytest.mark.parametrize("text", [
    "Yeni mumlarımız geldi, sipariş için DM @mumevi",
    "Siparişler için @mumevi hesabına yazın",
    "SİPARİŞ İÇİN DM @mumevi",                        # D._lower folds İ and I before the cue is looked for
    "Bilgi için bana DM'den ulaş @mumevi",
    "İletişim: @mumevi",
    "Yeni ürünler için takip et @mumevi",
    "Kampanyalar için takipte kal @mumevi",
    "Profil @mumevi",
    "Link @mumevi",
])
def test_own_contact_handle_is_not_a_third_party_cue(text):
    assert R.disclosure_cue(text) is False


@pytest.mark.parametrize("text", [
    "Yeni mumlarımız geldi, sipariş için DM @mumevi, teşekkürler @marka",
    "@markaadi ile çalıştık",
    "Teşekkürler @marka",
    "Sipariş için bize hemen yaz @mumevi",            # four words after the phrase: too far to be the address
])
def test_another_accounts_handle_is_a_third_party_cue(text):
    assert R.disclosure_cue(text) is True


def _record(coverage=True, quote="Serin günler"):
    record = {"observations": [{"asset": 1, "source": "visible", "verified": True, "quote": quote}]}
    return record | ({"coverage": [{"asset": 1, "origin": "paylaşım", "mode": "okundu"}]} if coverage else {})


def test_a_visual_cue_on_a_record_post_is_grounded(reviewer, monkeypatch):
    """An Instagram record has media but no `image` path, so the logo the model names still grounds (MET-69)."""
    _replies(monkeypatch, [_disclosure_verdict("Acme logosu")])
    reviewer.review_enabled = False
    out = reviewer.check(text="Yeni serimiz çıktı", rules=["ortulu_reklam"],
                         instagram_post={"record": _record()})
    assert out["decision"] == "fix" and "question_kind" not in out["rules"][0]


def test_a_cue_in_the_records_verified_visible_text_is_grounded(reviewer, monkeypatch):
    _replies(monkeypatch, [_disclosure_verdict("Acme Studio")])
    reviewer.review_enabled = False
    out = reviewer.check(text="Yeni serimiz çıktı", rules=["ortulu_reklam"],
                         instagram_post={"record": _record(coverage=False, quote="Acme Studio x Kupa")})
    assert out["decision"] == "fix" and "question_kind" not in out["rules"][0]


def test_unreadable_model_answer_escalates(reviewer, monkeypatch):
    _replies(monkeypatch, ["üzgünüm", "{}"])
    out = reviewer.check(text="Kampanya!", rules=["ispat"])
    assert out["decision"] == "escalate" and out["rules"][0]["review_reason"]


def test_discount_form_is_decided_without_the_model(reviewer, monkeypatch):
    seen = _replies(monkeypatch, [])
    form = {"price_before": 500, "discounted_price": 250, "discount_percent": 50, "lowest_price_10d": 500,
            "start_date": "2026-12-01", "end_date": "2026-12-10"}
    out = reviewer.check(text="Tüm mumlarda %50 indirim! 500 TL yerine 250 TL. 1-10 Aralık.",
                         rules=["indirim_fiyat"], discount=form)
    assert out["rules"][0]["discount"]["checks"] and not seen
    fixed = reviewer.check(text="Tüm mumlarda %50 indirim!", rules=["indirim_fiyat"], discount=form)["rules"][0]
    assert fixed["decision"] == "fix" and "500 TL" in fixed["fix"]["caption"]
    assert fixed["fix"]["recheck"]["passes"] and not seen


def test_image_only_discount_post_is_fixed_from_the_image_text(reviewer, monkeypatch):
    """No typed caption: the fix is built on the text read in the image, not on nothing (MET-69)."""
    seen = _replies(monkeypatch, [])
    form = {"price_before": 500, "discounted_price": 250, "discount_percent": 50, "lowest_price_10d": 500,
            "start_date": "2026-12-01", "end_date": "2026-12-10"}
    rule = reviewer.check(text="", ocr_text="Tüm ürünlerde %50 indirim", rules=["indirim_fiyat"],
                          discount=form)["rules"][0]
    assert rule["decision"] == "fix"
    caption = rule["fix"]["caption"]
    assert caption.startswith("Tüm ürünlerde %50 indirim")   # the ad's own words, not an empty first line
    assert "500 TL" in caption and "1–10 Aralık" in caption
    assert rule["fix"]["recheck"]["passes"] and not seen


def test_make_app_serves_the_reviewer(reviewer, monkeypatch):
    from fastapi.testclient import TestClient

    from uyum.serve import make_app

    _replies(monkeypatch, ['{"kurallar": [{"kural": "ispat", "olasilik": 0, "karar": "HAYIR"}]}'])
    client = TestClient(make_app(reviewer, api_key="k"))
    r = client.post("/check", json={"text": "En iyi krem", "rules": ["ispat"]}, headers={"x-uyum-key": "k"})
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] == "publish" and body["rules"][0]["confidence"]["band"] == C.BANDS["publish"]


def test_channel_adapter_drives_the_reviewer(reviewer, monkeypatch):
    from uyum.channels.base import ChannelInput, handle

    _replies(monkeypatch, [
        '{"kurallar": [{"kural": "ortulu_reklam", "olasilik": 50, "karar": "HAYIR", "gerekce": "ilişki belirsiz"}]}',
        '{"kurallar": [{"kural": "ortulu_reklam", "aciklama": "Ticari ilişki belirsiz.",'
        ' "soru": "Bu paylaşım için markadan ücret ya da ürün aldın mı?", "madde": []}],'
        ' "duzeltilmis_metin": "", "emsal": []}',
    ])
    reply = handle(ChannelInput(channel="instagram_dm", caption="Bu serumu çok sevdim @marka",
                                rules=["ortulu_reklam"]), reviewer.check)
    assert reply.decision == "escalate"
    assert R.QUESTION["ortulu_reklam"] in reply.text  # disclosure always asks its fixed question (MET-63)


@pytest.mark.parametrize("parallel, together", [(None, 1), (2, 2)])
def test_http_and_direct_calls_share_the_checker_gate(parallel, together):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from uyum.serve import gated, make_app

    class Slow:
        cfg, rules = {"ispat": {}}, ["ispat"]

        def __init__(self):
            self.running, self.peak, self.lock = 0, 0, threading.Lock()

        def check(self, *args):
            with self.lock:
                self.running += 1
                self.peak = max(self.peak, self.running)
            time.sleep(0.3)
            with self.lock:
                self.running -= 1
            return {"decision": "publish", "rules": []}

    checker = Slow()
    if parallel:
        checker.parallel = parallel
    with TestClient(make_app(checker)) as client, ThreadPoolExecutor(4) as pool:
        direct = gated(checker)
        calls = [lambda: client.post("/check", json={"text": "x"}), lambda: direct("x")] * 2
        list(pool.map(lambda call: call(), calls))
    assert checker.peak == together


def test_over_long_text_is_refused_before_any_paid_call(reviewer, monkeypatch):
    from fastapi.testclient import TestClient

    from uyum.serve import make_app

    seen = _replies(monkeypatch, [])
    r = TestClient(make_app(reviewer)).post("/check", json={"text": "a" * 10_001, "rules": ["ispat"]})
    assert r.status_code == 400 and not seen


def test_ember_requests_stay_under_the_long_context_tier(monkeypatch):
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("sent"))
    big = [{"role": "user", "content": [{"type": "text", "text": "a" * 400_000}]}]
    assert "input too large" in llm.chat(big, key="k")["error"]
    image = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x" * 900_000}}]}]
    assert llm.estimate_tokens(image) == llm.IMAGE_TOKENS + llm.OVERHEAD_TOKENS


# -- MET-63: the same post gets the same first question, in one wording ---------------------------------------
_ALL = ["ortulu_reklam", "sunum", "ispat", "indirim_fiyat"]
# What Ember wrote on reklara.com on 6 Dec: two facts at once, "siz", "işbirliği".
_LIVE_QUESTIONS = {
    "indirim_fiyat": "İndirimden önceki fiyatı ve kampanyanın başlangıç ve bitiş tarihlerini paylaşır mısınız?",
    "ortulu_reklam": "Bu paylaşım bir işbirliği kapsamında mı, ürünü kendi hesabınızdan mı satıyorsunuz?",
    "ispat": "İddianızı destekleyen belge nedir ve kim tarafından hazırlandı?",
    "sunum": "Dipnot telefonda okunuyor mu?",
}


def _verdict(order):
    rows = ", ".join(f'{{"kural": "{r}", "olasilik": 50, "karar": "HAYIR", "gerekce": "ücretli işbirliği belirsiz"}}'
                     for r in order)
    return '{"kurallar": [' + rows + "]}"


def _review(order):
    rows = ", ".join(json.dumps({"kural": r, "aciklama": "Ücretli işbirliği olabilir.", "soru": _LIVE_QUESTIONS[r],
                                 "madde": []}, ensure_ascii=False) for r in order)
    return '{"kurallar": [' + rows + '], "duzeltilmis_metin": "", "emsal": []}'


@pytest.mark.parametrize("order", [_ALL, list(reversed(_ALL)), ["sunum", "indirim_fiyat", "ispat", "ortulu_reklam"]])
def test_rules_come_back_in_a_fixed_order_with_fixed_questions(reviewer, monkeypatch, order):
    _replies(monkeypatch, [_verdict(order), _review(order)])
    out = reviewer.check(text="%70'e varan indirim! 1.499 TL", rules=_ALL, ad_date="2026-12-06")
    rules = out["rules"]
    assert [r["rule"] for r in rules] == ["indirim_fiyat", "ortulu_reklam", "ispat", "sunum"]
    assert all(r["decision"] == "escalate" for r in rules)
    q = {r["rule"]: r["question"] for r in rules}
    assert q["indirim_fiyat"] == "İndirimden hemen önce bu ürünü kaça satıyordun?"  # the page's price_before
    # No third-party cue in the post: the covert-ad hold (MET-60) asks who the post is for, before any review.
    covert = next(r for r in rules if r["rule"] == "ortulu_reklam")
    assert q["ortulu_reklam"] == R.SPONSORSHIP_QUESTION
    assert covert["question_kind"] == "sponsorship_context"
    assert q["ispat"] == R.QUESTION["ispat"]                  # two things and "siz": not shown
    assert q["sunum"] == "Dipnot telefonda okunuyor mu?"      # one fact in "sen" form: kept
    for r in rules:
        assert r["review_reason"] == r["question"]
        if r is covert:
            continue
        assert "işbirliği" not in r["explanation"] + r["reason"] and "iş birliği" in r["explanation"]


@pytest.mark.parametrize("sponsored", [True, None, False])
def test_a_brand_deal_post_is_not_asked_the_price(reviewer, monkeypatch, sponsored):
    _replies(monkeypatch, [_verdict(["indirim_fiyat"]), _review(["indirim_fiyat"])])
    out = reviewer.check(text="%70'e varan indirim! 1.499 TL", rules=["indirim_fiyat"],
                         sponsorship_confirmed=sponsored, ad_date="2026-12-06")
    rule = out["rules"][0]
    assert rule["decision"] == "escalate"  # the rule is still "check this"
    assert "son 10 günün en düşük fiyatı" in rule["note"]  # judged from the ad alone
    expected = "" if sponsored else R.QUESTION["indirim_fiyat"]  # the brand's prices, not the poster's
    assert rule["question"] == expected
    assert rule["review_reason"] == (expected or rule["explanation"])


def test_rule_question_asks_nothing_about_the_price_under_a_brand_deal():
    fixed = R.QUESTION["indirim_fiyat"]
    assert R.rule_question("indirim_fiyat", _LIVE_QUESTIONS["indirim_fiyat"], sponsored=True) == ""
    assert R.rule_question("indirim_fiyat", "", sponsored=True) == ""
    assert R.rule_question("indirim_fiyat", _LIVE_QUESTIONS["indirim_fiyat"]) == fixed
    assert R.rule_question("ortulu_reklam", "", sponsored=True) == R.QUESTION["ortulu_reklam"]  # other rules unchanged


def test_fixed_questions_ask_one_fact_as_sen():
    for rule, text in R.QUESTION.items():
        assert R._one_fact(text), rule
        assert "işbirli" not in text.lower()
    for text in _LIVE_QUESTIONS.values():
        if text != "Dipnot telefonda okunuyor mu?":
            assert not R._one_fact(text), text
    assert R.spell("Ücretli işbirliği. #işbirliği") == "Ücretli iş birliği. #işbirliği"


def test_one_fact_rejects_a_second_clause_and_the_siz_pronoun():
    assert not R._one_fact("Fiyatı neydi, tarihleri neler?")   # "neler" asks, and the comma joins two clauses
    assert not R._one_fact("Kaça satıyordun, kampanya?")      # the first clause already asks
    assert not R._one_fact("Bu ürün sizin mi?")               # "sizin": the page says "sen"
    assert not R._one_fact("Bu ürün size mi ait?")
    assert R._one_fact("Bu ürün senin mi?")                   # one fact, one question, "sen"
    assert R._one_fact(R.QUESTION["ortulu_reklam"])           # a list before the question still asks one thing


def test_a_brand_deal_post_is_asked_no_price_question_on_the_fix_band(reviewer, monkeypatch):
    from uyum.instagram_checks import findings

    verdict = '{"kurallar": [{"kural": "indirim_fiyat", "olasilik": 90, "karar": "EVET", "gerekce": "geçmiş yok"}]}'
    _replies(monkeypatch, [verdict, _review(["indirim_fiyat"])])   # 90 lands on the fix band
    out = reviewer.check(text="%70'e varan indirim! 1.499 TL", rules=["indirim_fiyat"],
                         sponsorship_confirmed=True, ad_date="2026-12-06")
    rule = out["rules"][0]
    assert rule["decision"] == "fix"
    assert rule["question"] == ""                   # the model's price question is dropped, not only on escalate
    assert rule["explanation"] == "Ücretli iş birliği olabilir."   # the band is still explained
    found = findings([out], "%70'e varan indirim! 1.499 TL", {}, [])
    assert not any("soru" in item for item in found["bulgular"])   # the DM asks nothing about the price
    assert "kaça" not in json.dumps(found, ensure_ascii=False)


def test_slides_merge_in_rule_order():
    from uyum.channels.base import merge_slides

    def res(*rules):
        return {"decision": "escalate", "rules": [{"rule": r, "decision": "escalate"} for r in rules]}
    merged = merge_slides([res("ortulu_reklam", "sunum"), res("indirim_fiyat", "ortulu_reklam")])
    assert [r["rule"] for r in merged["rules"]] == ["indirim_fiyat", "ortulu_reklam", "sunum"]
