"""Download and parse Reklam Kurulu (Advertising Board) press bulletins.

Each bulletin is one Board meeting. It lists every decided file with the ad
description, the Board's findings, and the verdict with the cited articles.
`parse_bulletin` turns one bulletin's text into a list of case dicts.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

INDEX_URL = "https://ticaret.gov.tr/tuketici/ticari-reklamlar/reklam-kurulu-kararlari"
DATA_PREFIX = "https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/"
UA = {"User-Agent": "Mozilla/5.0"}

MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}


# ----------------------------------------------------------------- download

def fetch_bulletins(out_dir: Path, min_meeting: int = 343) -> list[dict]:
    """Download every PDF bulletin with meeting number >= min_meeting."""
    out_dir.mkdir(parents=True, exist_ok=True)
    page = urllib.request.urlopen(
        urllib.request.Request(INDEX_URL, headers=UA), timeout=60
    ).read().decode("utf-8", "replace")
    urls = [html.unescape(u) for u in re.findall(r'href="(%s[^"]+)"' % re.escape(DATA_PREFIX), page)]
    manifest = []
    for url in urls:
        name = url.rsplit("/", 1)[1]
        m = re.search(r"(?<!\d)(\d{3})(?!\d)", name)
        if not m or not name.lower().endswith(".pdf"):
            continue
        meeting = int(m.group(1))
        if meeting < min_meeting:
            continue
        dest = out_dir / f"rk_{meeting}.pdf"
        if not dest.exists():
            req = urllib.request.Request(urllib.parse.quote(url, safe=":/"), headers=UA)
            dest.write_bytes(urllib.request.urlopen(req, timeout=120).read())
            time.sleep(0.3)
        manifest.append({"meeting": meeting, "url": url, "file": dest.name})
    manifest.sort(key=lambda r: r["meeting"])
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return manifest


def pdf_to_text(pdf: Path, txt: Path) -> None:
    """Needs poppler's `pdftotext` (brew install poppler / apt install poppler-utils)."""
    txt.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=True)


# -------------------------------------------------------------------- parse

_FIELD = re.compile(
    r"(?m)^\s*(?P<key>"
    r"Dosya No"
    r"|Şik[aâ]yet Edilen(?: Reklam(?:/T\.?U\.?)?| Ticari Uygulama)?"
    r"|Reklam(?:/T\.?U\.?)? (?:Yayın/Erişim|Yayın|Erişim) Tarihi"
    r"|Yayınlandığı Mecra"
    r"|Tespitler"
    r"|Değerlendirme/Karar"
    r")\s*:"
)
_HEADING = re.compile(r"^[A-ZÇĞİÖŞÜ][A-ZÇĞİÖŞÜ ,/&\-]{4,}$")
_ITEM = re.compile(r"(?m)^\s*\d{1,3}\)\s*$")
_REGULATION = re.compile(r"Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği[’'`]?(?:nin|nın)\s*[;:]?\s*", re.I)
_ARTICLE = re.compile(r"(?<!\d)\d{1,2}(?:/[A-ZÇĞİÖŞÜ])?(?:[/-](?:\d{1,2}|[a-zçğıöşü]{1,2})){0,3}(?!\d)")
_SKIP_HEADINGS = {"BASIN BÜLTENİ", "TİCARET BAKANLIĞI", "T.C."}


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _key(raw: str) -> str:
    if raw == "Dosya No":
        return "file_no"
    raw = raw.replace("â", "a")
    if raw == "Şikayet Edilen":
        return "respondent"
    if raw.startswith("Şikayet Edilen"):
        return "ad_description"
    if raw.endswith("Tarihi"):
        return "ad_date"
    if raw == "Yayınlandığı Mecra":
        return "medium"
    if raw == "Tespitler":
        return "findings"
    return "decision"


def parse_date(s: str) -> str | None:
    s = _flat(s)
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.search(r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(\d{4})", s)
    if m and m.group(2).lower() in MONTHS:
        return f"{m.group(3)}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def parse_articles(decision: str) -> list[str]:
    """Articles of the advertising regulation cited as breached, e.g. ['7/1', '23/A-2-a']."""
    # The reasoning can quote other laws and earlier versions of this regulation.
    # The Board repeats the operative citation list immediately before its verdict.
    ruling = re.split(r"\baykırı\s+olduğuna\s*,?\s*Buna göre", _flat(decision), flags=re.I)[0]
    mentions = list(_REGULATION.finditer(ruling))
    if not mentions:
        return []
    tail = ruling[mentions[-1].end():]
    # An annex may be cited alongside the articles. Its numbered examples
    # belong to a separate numbering system.
    seg = re.split(r"\bmadde\w*|\bve\s+[‘'\"]?(?:Ek\b|Haksız Ticari Uygulama)", tail, maxsplit=1, flags=re.I)
    if len(seg) != 2 or not re.match(r"\d", seg[0]):
        return []
    refs = re.sub(r"\s*([/-])\s*", r"\1", seg[0])
    refs = re.sub(r"\(([a-zçğıöşü])\)", r"\1", refs)
    # Only accept a citation list. Never scan intervening prose for numbers.
    residue = _ARTICLE.sub("", refs)
    residue = re.sub(r"\b(?:ve|inci|nci|ncı|üncü|uncu|ıncı|nolu|ncu|ncü|[a-zçğıöşü])\b", "", residue, flags=re.I)
    if re.search(r"[\w]", residue):
        return []
    return list(dict.fromkeys(_ARTICLE.findall(refs)))


def parse_outcome(decision: str) -> tuple[str, list[str], float | None]:
    """-> (label, sanctions, fine_tl). label is violation | clear | unknown."""
    d = _flat(decision)
    if re.search(r"aykırı\s+(olmadığına|bulunmadığına)", d):
        label = "clear"
    elif re.search(r"aykırı\s+olduğuna", d):
        label = "violation"
    else:
        label = "unknown"
    sanctions = []
    if "durdurma" in d:
        sanctions.append("stop")
    if "idari para" in d:
        sanctions.append("fine")
    if "erişimin engellenmesi" in d or "erişim engel" in d:
        sanctions.append("access_block")
    fine = None
    # The amount must sit right before "idari para". Two shapes occur: currency first, with the
    # amount in words optional ("550,059 TL (Beşyüz...) idari para"), or the words alone
    # ("1.083.706,00 (Birmilyon... Türk Lirası) idari para"). Anything looser also picks up
    # unrelated amounts, e.g. "8.816,17 TL cayma bedeli ..., bu işlem nedeniyle idari para".
    amounts = list(re.finditer(
        r"(\d[\d.,]*)\s*(?:-\s*)?(?:(?:TL|Türk Lirası)\s*(?:-\s*)?(?:\([^)]{0,150}\)\s*)?"
        r"|\([^)]{0,150}\)\s*)idari para", d
    ))
    # A decision can first recall an earlier fine and then state the new one ("... 550.059-TL
    # idari para ... verilmesine rağmen ... Buna göre ... 863.580-TL idari para"). The last
    # amount is the one this decision imposes.
    if amounts:
        fine = parse_tl_amount(amounts[-1].group(1))
    return label, sanctions, fine


def parse_tl_amount(s: str) -> float | None:
    """'550,059' -> 550059.0, '1.083,706' -> 1083706.0, '8.816,17' -> 8816.17.

    The Board mixes ',' and '.' as thousands separators. Kuruş has at most two digits, so a
    comma followed by one or two digits is the decimal point; everything else is grouping.
    """
    s = s.strip(".,")
    m = re.fullmatch(r"(.*),(\d{1,2})", s)
    whole, frac = (m.group(1), m.group(2)) if m else (s, "")
    digits = re.sub(r"[.,]", "", whole)
    if not digits.isdigit():
        return None
    return float(f"{digits}.{frac}" if frac else digits)


def quoted_spans(text: str, min_len: int = 12) -> list[str]:
    """Ad copy the Board quotes verbatim in its findings."""
    spans = re.findall(r"[“\"]([^“”\"]{%d,}?)[”\"]" % min_len, _flat(text))
    out = []
    for s in spans:
        s = s.strip(" ,;")
        if s and s not in out:
            out.append(s)
    return out


def parse_bulletin(text: str, meeting: int) -> list[dict]:
    head = text[:1500]
    m = re.search(r"Toplantı Tarihi\s*:\s*(.+)", head)
    meeting_date = parse_date(m.group(1)) if m else None

    # Walk the items in order, tracking the most recent ALL-CAPS sector heading.
    items = [mm.start() for mm in _ITEM.finditer(text)]
    cases = []
    sector = None
    bounds = items + [len(text)]
    prelude = text[: items[0]] if items else ""
    for line in prelude.splitlines():
        ls = line.strip()
        if _HEADING.match(ls) and ls not in _SKIP_HEADINGS:
            sector = ls
    for i in range(len(items)):
        block = text[bounds[i]: bounds[i + 1]]
        fields = list(_FIELD.finditer(block))
        rec: dict = {}
        for j, f in enumerate(fields):
            end = fields[j + 1].start() if j + 1 < len(fields) else len(block)
            k = _key(_flat(f.group("key")))
            if k not in rec:
                rec[k] = block[f.end(): end]
        next_sector = None
        if "decision" in rec:
            # A heading for the next group can trail the last field of this block.
            lines = rec["decision"].rstrip().splitlines()
            while lines and (not lines[-1].strip() or _HEADING.match(lines[-1].strip())):
                ls = lines.pop().strip()
                if ls and ls not in _SKIP_HEADINGS:
                    next_sector = ls
            rec["decision"] = "\n".join(lines)
        if "file_no" in rec and "decision" in rec:
            decision = _flat(rec["decision"])
            label, sanctions, fine = parse_outcome(decision)
            findings = _flat(rec.get("findings", ""))
            file_no = _flat(rec["file_no"])
            cases.append({
                "case_id": f"rk{meeting}-{file_no.replace('/', '-')}",
                "meeting": meeting,
                "meeting_date": meeting_date,
                "sector": sector,
                "file_no": file_no,
                "respondent": _flat(rec.get("respondent", "")),
                "ad_description": _flat(rec.get("ad_description", "")),
                "ad_date": parse_date(rec.get("ad_date", "")),
                "medium": _flat(rec.get("medium", "")),
                "findings": findings,
                "ad_quotes": quoted_spans(findings),
                "decision": decision,
                "label": label,
                "articles": parse_articles(decision) if label == "violation" else [],
                "sanctions": sanctions,
                "fine_tl": fine,
            })
        if next_sector:
            sector = next_sector
    return cases
