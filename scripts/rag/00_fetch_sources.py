"""Download the Board's guidelines and Law 6502's advertising articles, and save them as text (MET-46).

    python scripts/rag/00_fetch_sources.py   -> data/regulation/sources/*.txt and sources.json

The regulation itself comes from scripts/00_fetch_regulation.py (data/regulation/articles.json).
Each source keeps the date it took effect, so the prompt can say which texts applied to an ad.
"""
from __future__ import annotations

import html
import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/regulation/sources"

ROK = "https://www.rok.org.tr/wp-content/uploads/2024/12/"
SOURCES = {
    "kanun_6502": {
        "title": "6502 sayılı Tüketicinin Korunması Hakkında Kanun, madde 61-63 (ticari reklam, haksız ticari uygulama, Reklam Kurulu)",
        "url": "https://www.mevzuat.gov.tr/anasayfa/MevzuatFihristDetayIframe?MevzuatTur=1&MevzuatNo=6502&MevzuatTertip=5",
        "in_force": "2014-05-28", "articles": ["61", "62", "63"]},
    "kilavuz_etkileyici": {
        "title": "Sosyal Medya Etkileyicileri Tarafından Yapılan Ticari Reklam ve Haksız Ticari Uygulamalar Hakkında Kılavuz",
        "url": ROK + "Sosyal-Medya-Etkileyicileri-Tarafindan-Yapilan-Ticari-Reklam-ve-Haksiz-Ticari-Uygulamalar-Hk.-Kilavuz.pdf",
        "in_force": "2021-05-04",
        "note": "1 Temmuz 2026'dan itibaren bu konu Yönetmeliğin 23/A maddesinde de düzenlenmiştir; çelişki halinde Yönetmelik esastır."},
    "kilavuz_fiyat_indirim": {
        "title": "Fiyat Bilgisi İçeren Reklamlar ile İndirimli Satış Reklamları ve Ticari Uygulamaları Hakkında Kılavuz",
        "url": ROK + "Fiyat-Bilgisi-Iceren-Reklamlar-ile-Indirimli-Satis-Reklamlari-ve-Ticari-Uygulamalari-Hk.-Kilavuz.pdf",
        "in_force": "2024-01-09",
        "note": "1 Temmuz 2026'dan itibaren indirimden önceki fiyat Yönetmeliğin 14 üncü maddesine göre belirlenir; çelişki halinde Yönetmelik esastır."},
    "kilavuz_tuketici_degerlendirmeleri": {
        "title": "Tüketici Değerlendirmeleri Hakkında Kılavuz",
        "url": "https://tuketici.ticaret.gov.tr/data/65089fd113b8769d9861719f/T%C3%BCketici%20De%C4%9Ferlendirmeleri%20Hakk%C4%B1nda%20K%C4%B1lavuz%20-%20kurul%20karar%C4%B1.pdf",
        "in_force": "2023-09-12"},
    "kilavuz_cevre": {
        "title": "Çevreye İlişkin Beyanlar İçeren Reklamlar Hakkında Kılavuz",
        "url": ROK + "Cevreye-Iliskin-Beyanlar-Iceren-Reklamlar-Hakkinda-Kilavuz.pdf",
        "in_force": "2022-12-13"},
    "kilavuz_saglik_beyani": {
        "title": "Gıda ve Takviye Edici Gıdalarda Sağlık Beyanı Kullanımı Kılavuzu (TİTCK)",
        "url": ROK + "Gida-ve-Takviye-Edici-Giidalarda-Saglik-Beyani-Kullanimi-Hakkinda-Yonetmelik-Kilavuzu.pdf",
        "in_force": "2023-04-20"},
}


def fetch(url: str, path: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    path.write_bytes(urllib.request.urlopen(req, timeout=120).read())


def pdf_text(path: Path) -> str:
    import pymupdf

    pages = [p.get_text() for p in pymupdf.open(path)]
    text = "\n".join(pages)
    text = re.sub(r"(?m)^\s*\d{1,2}\s*$", "", text)  # page numbers
    text = re.sub(r"(?m)^\s*\d{2}\.\d{2}\.\d{4} Tarihli ve \d+ Sayılı Reklam Kurulu\s*$", "", text)
    return tidy(text)


def tidy(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"-\n(?=[a-zçğıöşü])", "", text)
    text = re.sub(r"\n(?!\s*(?:MADDE|\(\d+\)|[a-zçğıöşü]\)|[A-ZÇĞİÖŞÜ ]{6,}$|•|-))", " ", text)
    text = re.sub(r" *\n+ *", "\n", text)
    return re.sub(r"  +", " ", text).strip()


def law_articles(path: Path, wanted: list[str]) -> str:
    s = path.read_text(encoding="utf-8", errors="replace")
    t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", s)))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    t = "\n".join(line.strip() for line in t.split("\n") if line.strip())
    out = []
    for no in wanted:
        m = re.search(rf"(?m)^(?:[^\n]{{0,80}}\n)?MADDE {no}\s*[-–]", t)
        if not m:
            sys.exit(f"article {no} not found in Law 6502")
        start = t.rfind("\n", 0, m.start() - 1) + 1 if m.group(0).startswith("MADDE") else m.start()
        nxt = re.search(rf"(?m)^MADDE {int(no) + 1}\s*[-–]", t[m.end():])
        body = t[start: m.end() + (nxt.start() if nxt else 4000)]
        lines = body.split("\n")
        while lines and not re.search(r"[.;:)]$", lines[-1]):
            lines.pop()  # the next article's heading
        out.append(re.sub(r"\s+", " ", " ".join(lines)).strip())
    return "\n\n".join(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {}
    with tempfile.TemporaryDirectory() as tmp:
        for key, src in SOURCES.items():
            path = Path(tmp) / (key + (".html" if "mevzuat" in src["url"] else ".pdf"))
            fetch(src["url"], path)
            text = law_articles(path, src["articles"]) if "articles" in src else pdf_text(path)
            (OUT / f"{key}.txt").write_text(text + "\n", encoding="utf-8")
            meta[key] = {k: v for k, v in src.items() if k != "articles"} | {"chars": len(text)}
            print(f"{key}: {len(text):,} chars")
    (OUT / "sources.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
