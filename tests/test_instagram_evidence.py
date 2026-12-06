"""Replay a synthetic seller's two-slide post through the normal checker and conversation."""
import io
import json

import httpx
from PIL import Image, ImageDraw

from uyum import instagram as ig
from uyum.app.server import LocalChecker
from uyum.channels import voice
from uyum.instagram_checks import InstagramChecks
from uyum.instagram_login import PublishedPost
from uyum.instagram_media import Asset, Inspector
from uyum.rag import llm
from uyum.rag.checker import Checker
from uyum.rag.reviewer import EmberReviewer

CAPTION = "Kupa günleri"
QUESTION = "İkinci slayttaki koşul yeterince açık mı?"
TEXT = ["Tüm kupalarda %50 indirim", "Önce 400 TL", "Şimdi 200 TL", "Yalnızca mavi kupalar", "1–18 Aralık"]
OBS = [dict(asset=1 if i == 0 else 2, source="visible", quote=t, second=None,
            field={1: "price_before", 2: "discounted_price"}.get(i),
            box=[0, 0, 1, 1] if i == 4 else None) for i, t in enumerate(TEXT)]


def picture(text):
    image = Image.new("RGB", (480, 320), "white")
    ImageDraw.Draw(image).text((15, 70), text, fill="black")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_native_share_and_upload_have_identical_evidence_and_a_scoped_correction(monkeypatch):
    payloads = []
    def read(messages, **kwargs):
        parts = messages[1]["content"]
        if 'observations' in messages[0]["content"]:
            payloads.append(parts)
            assert len([p for p in parts if p["type"] == "image_url"]) == 2
            return {"text": json.dumps({"observations": OBS, "relationship": "Koşul ikinci slaytta.", "gaps": []})}
        return {"text": json.dumps({"text": "\n".join(TEXT)})}

    verdicts = []
    def verdict(messages, **kwargs):
        verdicts.append(messages)
        rows = [dict(kural=r, olasilik=0, gerekce="Alıntıya bakıldı.", evidence_ids=[0])
                for r in ("ortulu_reklam", "sunum", "ispat")]
        return {"text": json.dumps({"kurallar": rows})}
    monkeypatch.setattr(llm, "chat", verdict)
    reviewer = EmberReviewer(Checker(law_parts=()), review=False)
    checked = []
    def run(*args, **kwargs):
        result = reviewer.check(*args, **kwargs)
        checked.append(result)
        return result

    files = [ig.Attachment("image", "https://lookaside.fbsbx.com/"+str(i)) for i in (1, 2)]
    class Login:
        def resolve(self, key, share):
            return PublishedPost(CAPTION, files, [])
    def ember(message, names, history, found, state):
        if found:
            return {"eylem": "cevapla", "mesajlar": ["Koşul ikinci görselde.", "İlk görsele de ekleyebilirsin."]}
        if "Düzeltme" in message:
            return {"eylem": "kontrol_et", "indirim": {"lowest_price_10d": 300, "price_before": 300}}
        return {"eylem": "kontrol_et", "aciklama_mi": message == CAPTION}
    images = [picture(TEXT[0]), picture("\n".join(TEXT[1:]))]
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=images[int(r.url.path[1:])-1])))
    checks = InstagramChecks(LocalChecker(run), client, quiet=0, ember=ember, inspector=Inspector(read), login=Login())
    checks.reply(ig.Event("one", "bot", 1, text=QUESTION, attachments=[ig.Attachment("ig_post", media_id="42")]))
    checks.reply(ig.Event("two", "bot", 1, text=CAPTION, attachments=files))
    records = [checks.chats["bot", s].record for s in ("one", "two")]
    assert records[0]["observations"] == records[1]["observations"]
    assert [c["origin"] for c in records[0]["coverage"]] == ["bağlı hesap"]*2
    assert [c["origin"] for c in records[1]["coverage"]] == ["taslak"]*2
    assert [p for p in payloads[0] if p["type"] == "image_url"] == [p for p in payloads[1] if p["type"] == "image_url"]
    assert json.loads(payloads[0][0]["text"])["Satıcının sorusu"] == QUESTION
    assert json.loads(payloads[0][0]["text"])["Açıklama"] == CAPTION
    assert len(verdicts[0][1]["content"]) == 5  # both original slides and labels, together with the law task
    def discount():
        return next(r["discount"] for r in checked[-1]["rules"] if r["rule"] == "indirim_fiyat")
    report = discount()
    assert report["missing"] == ["lowest_price_10d"]
    assert {c["id"]: c["ok"] for c in report["checks"]} == {
        "price_before_stated": True, "dates_stated": True, "percent_not_overstated": True}
    chat = checks.chats["bot", "one"]
    assert chat.last_result["inceleme"]["observations"][-1]["location"] == "2. görsel"
    checks.reply(ig.Event("one", "bot", 2, text="Düzeltme: o kanalda son 10 günün en düşük fiyatı 300 TL."))
    assert next(c for c in discount()["checks"] if c["id"] == "reference_price")["ok"] is False
    assert next(c for c in discount()["checks"] if c["id"] == "percent_not_overstated")["ok"] is False
    assert len(payloads) == 2 and chat.record is records[0] and chat.caption == CAPTION
    assert "300 TL" not in [o["quote"] for o in chat.record["observations"]]


def test_inaccessible_share_cannot_deliver_whole_post_clearance():
    checks = InstagramChecks(
        httpx.Client(base_url="https://checker/", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"decision": "publish", "rules": []}))),
        httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(403))),
        ember=lambda *a: {"eylem": "cevapla", "mesaj": "Gönderinin tamamında sorun yok, yayınlayabilirsin."},
        quiet=0)
    reply = checks.reply(ig.Event("one", "bot", 1, text="Tarih var mı?",
                                  attachments=[ig.Attachment("ig_reel", "https://lookaside.fbsbx.com/x", CAPTION)]))
    assert "Yalnızca açıklama" in reply.text and "yayınlayabilirsin" not in reply.text
    assert reply.bubbles[0].endswith(voice.DISCLAIMER)


def test_rejected_native_video_falls_back_to_bounded_frames_and_separate_audio(tmp_path, monkeypatch):
    a = Asset(1, "video", tmp_path/"clip", 5, True)
    monkeypatch.setattr(Asset, "part", lambda self: {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,AA=="}})
    frame = tmp_path/"frame"
    frame.write_bytes(picture("Kupa"))
    monkeypatch.setattr(Asset, "frame", lambda *args: frame)
    wav = tmp_path/"wav"
    wav.write_bytes(b"synthetic-audio")
    monkeypatch.setattr(Asset, "extract", lambda *args, **kw: wav)
    def provider(msgs, **kwargs):
        kinds = [p["type"] for p in msgs[1]["content"]]
        if "video_url" in kinds:
            return {"error": "modality unavailable"}
        if "input_audio" in kinds:
            row = dict(asset=1, source="speech", second=1, quote="Yalnızca mavi kupalar")
        else:
            assert kinds.count("image_url") == 6
            row = dict(asset=1, source="visible", second=4.8, quote="Son gün")
        return {"text": json.dumps({"observations": [row]})}
    record, parts, _ = Inspector(provider).read([a], "", "", [])
    assert [o["source"] for o in record["observations"]] == ["visible", "speech"]
    assert record["coverage"][0]["seconds"] == [0, .96, 1.92, 2.88, 3.84, 4.8]
    assert record["coverage"][0]["audio"] == "ayrı ses" and record["gaps"]
    assert not any(p["type"] == "video_url" for p in parts)


def test_only_rechecked_replacement_copy_reaches_the_edit_bubble():
    found = {"bant": "Düzeltilmeli", "inceleme": {"observations": []}, "okunamayan": [], "notlar": [],
             "bulgular": [{"duzenleme": "İlk görselde kampanyanın kapsamını daraltabilirsin."}],
             "aciklama": "Tüm kupalar", "ornek_metin": None}
    writer = {"mesajlar": ["İlk görselde kapsam fazla geniş.", 'Şöyle yaz: “Her kupada hediye var.”']}
    bubbles = InstagramChecks._verdict(writer, found)
    assert bubbles[1] == found["bulgular"][0]["duzenleme"] and bubbles[0].endswith(voice.DISCLAIMER)
    found["ornek_metin"] = "Kampanya mavi kupalarda geçerli."
    assert InstagramChecks._verdict(dict(writer, ornek_goster=True), found)[1] == found["ornek_metin"]


def test_an_unacknowledged_slide_and_unconfirmed_digits_stay_out_of_the_record(tmp_path):
    path = tmp_path / "photo"
    path.write_bytes(picture("Son gün"))
    assets = [Asset(1, "image", path), Asset(2, "image", path)]
    def provider(messages, **kwargs):
        if "observations" in messages[0]["content"]:
            return {"text": json.dumps({"inspected": [1], "observations": [
                {"asset": 1, "quote": "Son gün 18 Aralık", "source": "visible"}]})}
        return {"text": '{"text":"Son gün"}'}
    record, _, _ = Inspector(provider).read(assets, "", "", [])
    assert record["observations"] == [] and [r["mode"] for r in record["coverage"]] == ["image", "okunamadı"]
    assert len(record["gaps"]) == 2


def test_shown_reference_price_beats_a_misclassified_declaration():
    from uyum.rag.reviewer import _displayed_prices
    rows = [dict(source="visible", verified=True, quote="Önce 400 TL"),
            dict(source="visible", verified=True, quote="Şimdi 200 TL"),
            dict(source="speech", verified=True, quote="Önce 300 TL")]
    assert _displayed_prices(rows) == {"price_before": 400, "discounted_price": 200}


def test_long_partial_verdict_keeps_scope_and_footer_in_the_acknowledged_bubble():
    found = {"bant": "Kontrol edilmeli", "inceleme": {"observations": []}, "bulgular": [], "notlar": [],
             "kapsam": "Yalnızca açıklama metnini inceleyebildim", "aciklama": "Kupa günleri",
             "okunamayan": ["Görsel okunamadı."] * 2 + [str(i) + " küçük yazı" * 15 for i in range(10)]}
    bubbles = InstagramChecks._verdict({"mesajlar": ["Gönderiyi yayınlayabilirsin." * 60]}, found)
    assert len(bubbles) == 1 and len(bubbles[0].encode()) <= ig.MAX_TEXT_BYTES
    assert bubbles[0].endswith(voice.DISCLAIMER) and "yayınlayabilirsin" not in bubbles[0]
