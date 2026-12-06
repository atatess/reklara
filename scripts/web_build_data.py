"""Build the data files the Reklara web pages read (MET-10).

    python scripts/web_build_data.py

Writes three files to `web/assets/data/`:

- `rules.json`     the rule families with the verbatim article text of data/regulation/articles.json
- `examples.json`  the three starter examples. Each is a recorded run, not a mock-up: the discount
                   examples are what `channels.web.respond` returns for that caption and those answers
                   (the Article 14 form needs no model), the collaboration example is the stored reviewer
                   output for draft `d03_before` in scripts/bench/results/rag/reviewer/full_v2.jsonl.
- `compare.json`   the numbers of docs/reviewer.md for the jury page, with one stored plain answer.

The pages show these as "kayıtlı örnek". A real check goes to POST /api/chat.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from uyum import rules as R, webui  # noqa: E402
from uyum.channels import web as web_channel  # noqa: E402
from web_dev import discount_only_checker  # noqa: E402

OUT = ROOT / "web/assets/data"
BENCH = ROOT / "scripts/bench"

# Titles and one-line descriptions a seller reads. The official title stays next to them.
FAMILIES = [
    {"id": "ortulu_reklam", "name": "Reklam ve iş birliği",
     "body": "Bir marka paylaşımın için sana ödeme yaptıysa ya da ürün gönderdiyse bunu açıkça belirtip "
             "belirtmediğine bakarız.",
     "phrase": "Bu mumu bana marka gönderdi", "mark": "fix",
     "asks": "Bu gönderi için bir markayla anlaşman var mı?"},
    {"id": "indirim_fiyat", "name": "Fiyat ve indirim bilgisi",
     "body": "İndirimli bir ürün duyuruyorsan önceki fiyata, yeni fiyata ve kampanya tarihlerine bakarız.",
     "phrase": "Tüm mumlar yarı fiyatına", "mark": "fix",
     "asks": "İndirimden hemen önce bu ürünü kaça satıyordun?"},
    {"id": "ispat", "name": "Kanıt isteyen ürün iddiaları",
     "body": "Ürününün ne kadar dayandığını ya da en iyisi olduğunu söylüyorsan bu iddiayı destekleyen bir "
             "kanıtın olup olmadığını sorabiliriz.",
     "phrase": "En uzun yanan mum", "mark": "ask",
     "asks": "Bu iddiayı destekleyen bir belgen var mı?"},
    {"id": "sunum", "name": "Dipnotlar ve kampanya koşulları",
     "body": "Kampanya koşullarını küçük yazıyla verdiğinde yazının okunup okunmadığına bakarız.",
     "phrase": "Stoklarla sınırlıdır", "mark": "ask",
     "asks": "Görseldeki küçük yazı ilk bakışta okunuyor mu?"},
    {"id": "genel", "name": "Gönderinin verdiği genel izlenim",
     "body": "Görsel ve açıklama bir araya geldiğinde alıcıda yanlış bir izlenim oluşuyor mu diye bakarız.",
     "phrase": "Kutudaki her şey fiyata dâhil", "mark": "ask",
     "asks": "Görseldeki her şey bu fiyata dâhil mi?"},
]

# Account names carry "ornek" so that no example can be read as a real shop. The recorded draft
# names a brand handle; HANDLES swaps it for one of ours everywhere in the recorded output.
HANDLES = {"morincir.atolye": "ornek.sabunevi"}

EXAMPLES = [
    {"id": "mum", "chip": "Mum indirimi", "account": "ornek.mumatolyesi", "image": "/assets/img/posts/mum.jpg",
     "alt": "Keten örtü üstünde üç el yapımı mum. Görselin üstünde “Tüm mumlarda %50” yazıyor.",
     "caption": "Kış indirimi başladı 🕯️ Tüm mumlarda %50 indirim! Kokulu mumlar ve tütsüler hariç. "
                "Sipariş için DM 💌",
     "answers": ["400 TL", "200 TL", "5-12 Aralık", "400 TL"],
     "source": "form"},
    {"id": "sabun", "chip": "Marka iş birliği", "account": "ornek.gunluk", "image": "/assets/img/posts/sabun.jpg",
     "alt": "Traverten üstünde iple bağlanmış üç lavantalı sabun ve birkaç dal kuru lavanta.",
     "draft": "d03_before", "source": "reviewer"},
    {"id": "saat", "chip": "Saat kampanyası", "account": "ornek.saatci", "image": "/assets/img/posts/saat.jpg",
     "alt": "Ahşap masada, deri kordonlu sade bir kol saati takılı bir el.",
     "caption": "Yılbaşına özel ⌚ Deri kordonlu saatimiz 2.400 TL yerine 1.920 TL (%20 indirim). "
                "5–12 Aralık 2026 tarihleri arasında geçerli.",
     "answers": ["2.400 TL", "1.920 TL", "5-12 Aralık 2026", "2.400 TL"],
     "source": "form"},
]


def _renamed(text: str) -> str:
    for old, new in HANDLES.items():
        text = text.replace(old, new)
    return text


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(type(value))


def _clean(obj):
    """JSON-safe copy (the discount form holds dates)."""
    return json.loads(json.dumps(obj, ensure_ascii=False, default=_json_default))


def build_rules() -> dict:
    articles = json.loads(R.ARTICLES_PATH.read_text(encoding="utf-8"))
    families = []
    for fam in FAMILIES:
        rule = R.RULES[fam["id"]]
        families.append({**fam, "official": rule["title"], "summary": rule["summary"],
                         "articles": rule["card_articles"], "evidence": rule["evidence"]})
    return {"families": families,
            "titles": {key: rule["title"] for key, rule in R.RULES.items()},
            "articles": {key: {"title": a["title"].strip(), "text": a["text"].strip()} for key, a in articles.items()},
            "source": "Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği (mevzuat.gov.tr)"}


def run_form_example(ex: dict) -> list[dict]:
    """The rounds of the website chat for a discount caption, through the real channel code."""
    check = discount_only_checker()
    payload = {"caption": ex["caption"]}
    reply = web_channel.respond(payload, check)
    rounds, answers = [{"reply": reply}], list(ex["answers"])
    while reply.get("question"):
        if not answers:
            raise SystemExit(f"{ex['id']}: no recorded answer for {reply['question']}")
        text = answers.pop(0)
        field = reply["question"]["field"]
        reply = web_channel.respond({"caption": ex["caption"], "discount": reply["discount"], "answer": text},
                                    check, field)
        rounds.append({"reply_to": field, "answer": text, "reply": reply})
    if answers:
        raise SystemExit(f"{ex['id']}: unused answers {answers}")
    for r in rounds:
        r["reply"] = webui.public_reply(r["reply"])
    return _clean(rounds)


def run_reviewer_example(ex: dict) -> tuple[dict, list[dict]]:
    """The stored reviewer output for a draft post, shaped like one /api/chat reply."""
    from uyum.channels.base import format_reply

    drafts = {}
    for line in (BENCH / "data/t3.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        drafts[row["id"]] = row
    stored = None
    for line in (BENCH / "results/rag/reviewer/full_v2.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["id"] == ex["draft"]:
            stored = row["result"]
    draft = dict(drafts[ex["draft"]])
    reply = webui.public_reply(format_reply(stored).to_dict() | {"discount": None})
    reply["latency_ms"] = stored.get("latency_ms")   # how long the recorded check took, as /api/chat reports it
    renamed = json.loads(_renamed(json.dumps({"draft": draft, "rounds": _clean([{"reply": reply}])}, ensure_ascii=False)))
    return renamed["draft"], renamed["rounds"]


def build_examples() -> dict:
    out = []
    for ex in EXAMPLES:
        item = {k: ex[k] for k in ("id", "chip", "account", "image", "alt", "source")}
        if ex["source"] == "form":
            item["caption"] = ex["caption"]
            item["rounds"] = run_form_example(ex)
            item["record"] = "Sunucunun bu açıklama ve bu yanıtlar için verdiği gerçek çıktı (Madde 14 formu, model yok)."
        else:
            draft, rounds = run_reviewer_example(ex)
            item["caption"] = draft["caption"]
            item["brand"] = draft["brand"]
            item["sponsor"] = True
            item["rounds"] = rounds
            item["record"] = f"İnceleyicinin deneme taslağı {ex['draft']} için kayıtlı çıktısı. Marka hesabının adı değiştirildi."
        final = item["rounds"][-1]["reply"]
        item["decision"] = final["decision"]
        out.append(item)
    return {"examples": out}


def build_compare() -> dict:
    summary = json.loads((BENCH / "results/rag/reviewer/summary_v2.json").read_text(encoding="utf-8"))
    naive = {}
    for line in (BENCH / "results/rag/reviewer/naive.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        naive[row["id"]] = row

    def pair(text: str) -> list[int]:
        a, b = text.split("/")
        return [int(a), int(b)]

    def board(group: dict) -> dict:
        fix, flagged = pair(group["ours_fix"]), pair(group["ours_flag"])
        # Flagged but not "Düzelt" is "Kontrol et": the reviewer asked a question instead.
        return {"plain": pair(group["naive_flag"]), "reklara_fix": fix, "reklara_ask": flagged[0] - fix[0]}

    test, drafts = summary["test"], summary["pairs"]["by_rule"]["ortulu_reklam"]
    after = drafts["ours_after"]
    return {
        "board": {"violations": board(test["violations"]), "cleared": board(test["cleared"])},
        "drafts": {"n": drafts["n"], "plain_still_flags": drafts["naive_still_flags"],
                   "reklara_fix": after.get("fix", 0), "reklara_ask": after.get("escalate", 0),
                   "reklara_cleared": after.get("publish", 0)},
        "speed": {"median_s": round(summary["full"]["median_s"]), "p95_s": round(summary["full"]["p95_s"]),
                  "posts": summary["full"]["posts"]},
        "plain_answer": {"draft": "d03_before", "chars": len(naive["d03_before"]["text"]),
                         "text": _renamed(naive["d03_before"]["text"]),
                         "after_chars": len(naive["d03_after"]["text"])},
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in (("rules", build_rules()), ("examples", build_examples()), ("compare", build_compare())):
        path = OUT / f"{name}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
