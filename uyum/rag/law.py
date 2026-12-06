"""The law the model reads in full: the regulation with each provision's effective date, Law 6502's
advertising articles and the Board's guidelines (MET-46, part 1).

Retrieval is not needed for this part. The regulation is 41 articles and about 52,000 characters, and
the sources add about 86,000, so the whole text fits in one cacheable prompt prefix.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "data/regulation"
AMENDMENT = "2026-07-01"
GUIDELINES = ["kilavuz_etkileyici", "kilavuz_fiyat_indirim", "kilavuz_tuketici_degerlendirmeleri",
              "kilavuz_cevre", "kilavuz_saglik_beyani"]

# "(Ek:RG-1/7/2026-33297) (3)": the marker, then the number of the footnote that records it.
_MARK = re.compile(r"\((Ek|Değişik|Mülga)(?: (ibare|cümle|fıkra|bent))?\s*:\s*RG-(\d{1,2})/(\d{1,2})/(\d{4})-\d+\)(?:\s*\(\d+\))?")


def _date(d, m, y):
    return f"{y}-{int(m):02d}-{int(d):02d}"


def _note(m: re.Match) -> str:
    kind, unit, day = m.group(1), m.group(2) or "", _date(m.group(3), m.group(4), m.group(5))
    if day < "2025-01-01":
        return ""  # in force for every ad in the data
    what = {"Ek": "eklendi", "Değişik": "değiştirildi", "Mülga": "yürürlükten kaldırıldı"}[kind]
    unit = f" ({unit})" if unit else ""
    return f"[{day} tarihinde {what}{unit}; bu tarihten önce yayınlanan reklamlara uygulanmaz]" if kind == "Ek" else \
        f"[{day} tarihinde {what}{unit}; bu tarihten önce yayınlanan reklamlara önceki metin uygulanırdı]"


def dated(text: str) -> str:
    """Rewrite amendment markers as notes that say which ads a provision applies to."""
    return re.sub(r"\s{2,}", " ", _MARK.sub(_note, text)).strip()


@lru_cache(maxsize=1)
def articles() -> dict:
    return json.loads((REG / "articles.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sources() -> dict:
    meta = json.loads((REG / "sources/sources.json").read_text(encoding="utf-8"))
    return {k: dict(v, text=(REG / f"sources/{k}.txt").read_text(encoding="utf-8").strip()) for k, v in meta.items()}


def regulation_text(with_dates: bool = True) -> str:
    out = ["TİCARİ REKLAM VE HAKSIZ TİCARİ UYGULAMALAR YÖNETMELİĞİ (güncel metin)"]
    for no, a in articles().items():
        if no in ("1", "2", "3", "34", "35"):
            continue  # purpose, scope, basis, entry into force
        title = a["title"].strip()
        body = a["text"]
        out.append(f"MADDE {no} – {dated(title) if with_dates else _MARK.sub('', title)}\n"
                   f"{dated(body) if with_dates else re.sub(r'  +', ' ', _MARK.sub('', body))}")
    return "\n\n".join(out)


def law_block(parts=("regulation", "law", "guidelines"), with_dates: bool = True) -> str:
    """The static prefix of every prompt. Same text for every ad, so providers can cache it."""
    blocks = []
    if "regulation" in parts:
        head = ("MEVZUAT\nAşağıdaki metinler reklamın değerlendirileceği hukuki çerçevedir. Köşeli parantez içindeki "
                "notlar bir hükmün hangi tarihten itibaren geçerli olduğunu söyler; reklamın yayın tarihine göre uygula.")
        blocks.append(head + "\n\n" + regulation_text(with_dates))
    src = sources()
    if "law" in parts:
        s = src["kanun_6502"]
        blocks.append(f"{s['title'].upper()}\n{s['text']}")
    if "guidelines" in parts:
        for k in GUIDELINES:
            s = src[k]
            note = f"\nNot: {s['note']}" if s.get("note") else ""
            blocks.append(f"REKLAM KURULU KILAVUZU: {s['title']} (kabul: {s['in_force']}){note}\n{s['text']}")
    return "\n\n=====\n\n".join(blocks)
