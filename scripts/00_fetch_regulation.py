"""Download the advertising regulation from mevzuat.gov.tr and split it by article.

    python scripts/00_fetch_regulation.py   -> data/regulation/articles.json
"""

import html
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = ("https://www.mevzuat.gov.tr/anasayfa/MevzuatFihristDetayIframe"
       "?MevzuatTur=7&MevzuatNo=20435&MevzuatTertip=5")
OUT = ROOT / "data/regulation"
OUT.mkdir(parents=True, exist_ok=True)

raw_path = OUT / "yonetmelik.html"
if not raw_path.exists():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    raw_path.write_bytes(urllib.request.urlopen(req, timeout=60).read())

s = raw_path.read_text(encoding="utf-8", errors="replace")
t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", s)))
t = re.sub(r"[ \t\xa0]+", " ", t)
t = "\n".join(line.strip() for line in t.split("\n") if line.strip())
t = re.sub(r"MADDE\s*\n\s*(\d)", r"MADDE \1", t)
t = re.sub(r"(MADDE \d+(?:/[A-ZÇ])?)\s*\n?\s*([–-])", r"\1 \2", t)
(OUT / "yonetmelik.txt").write_text(t, encoding="utf-8")

SECTION = re.compile(r"^(BİRİNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ|ALTINCI) (KISIM|BÖLÜM)$")


def trailing_title(lines: list[str]) -> list[str]:
    """Heading lines sitting directly above a 'MADDE n –' marker."""
    title = []
    while lines and len(title) < 3:
        line = lines[-1]
        if re.search(r"[.;:,)]$", line) or len(line) > 70 or SECTION.match(line):
            break
        title.insert(0, lines.pop())
    return title


marks = list(re.finditer(r"(?m)^MADDE (\d+(?:/[A-ZÇ])?) [–-]", t))
articles = {}
for i, m in enumerate(marks):
    no = m.group(1)
    if no in articles:
        continue  # GEÇİCİ MADDE numbering restarts
    title = " ".join(trailing_title(t[: m.start()].split("\n")))
    end = marks[i + 1].start() if i + 1 < len(marks) else len(t)
    body = t[m.end(): end].split("\n")
    if i + 1 < len(marks):
        trailing_title(body)  # drop the next article's heading
        while body and (SECTION.match(body[-1]) or not re.search(r"[.;:,)]$", body[-1])):
            body.pop()  # and any part/section banner above it
    text = re.sub(r"\s+", " ", " ".join(body)).strip()
    if no == "35":
        text = text.split("_____")[0].strip()[:300]
    articles[no] = {"title": title, "text": text}

(OUT / "articles.json").write_text(json.dumps(articles, ensure_ascii=False, indent=1), encoding="utf-8")
for no, a in articles.items():
    print(f"{no:>5} | {a['title'][:60]:60} | {len(a['text'])} chars")
