"""Audit helpers for Board bulletins before meeting 343 (issue #22).

Bulletin files are untrusted data. DOCX is read with the standard library and
PDF with pypdfium2. The segmentation here is deliberately separate from
`uyum.bulletins` so that it can check that parser instead of repeating it.
"""

from __future__ import annotations

import collections
import math
import random
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .rules import RULES, rule_label

# ------------------------------------------------------------------- strata

# Split at changes in the regulation: the 2015 text, 30/6/2019 (Article 24/A),
# and 1/3/2022 (Articles 14, 28/A-C).
ERAS = (("A", 227, 233), ("B", 234, 285), ("C", 286, 318), ("D", 319, 342))

# (bucket, rule) -> rows to draw from each era.
SAMPLE_QUOTAS: dict[tuple[str, str], dict[str, int]] = {
    ("clear", "genel"): {"A": 6, "B": 14, "C": 14, "D": 14},
    ("positive", "genel"): {"A": 5, "B": 6, "C": 6, "D": 6},
    **{("positive", r): {"B": 8, "C": 8, "D": 8}
       for r in ("ortulu_reklam", "sunum", "indirim_fiyat", "haksiz_uygulama")},
    ("positive", "ispat"): {"B": 4, "C": 4, "D": 4},
    **{("negative_on_violation", r): {"B": 4, "C": 4, "D": 4}
       for r in ("ortulu_reklam", "sunum", "indirim_fiyat", "haksiz_uygulama", "ispat")},
}


def era_of(meeting: int) -> str:
    for name, lo, hi in ERAS:
        if lo <= meeting <= hi:
            return name
    raise ValueError(f"meeting {meeting} is not an old bulletin")


def rule_rows(cases: list[dict]):
    """Every (decision, rule) row that `build_examples` could emit, with its audit bucket."""
    seen: collections.Counter = collections.Counter()
    for case in cases:
        seen[case["case_id"]] += 1
        n = seen[case["case_id"]]
        decision_id = case["case_id"] if n == 1 else f"{case['case_id']}#{n}"
        if not case["findings"]:
            continue
        for rule in RULES:
            label = rule_label(case, rule)
            if label is None:
                continue
            if label:
                bucket = "positive"
            elif case["label"] == "clear":
                bucket = "clear"
            else:
                bucket = "negative_on_violation"
            yield {
                "row_id": f"{decision_id}:{rule}", "case_id": case["case_id"], "occurrence": n,
                "meeting": case["meeting"], "era": era_of(case["meeting"]),
                "rule": rule, "bucket": bucket, "label": label,
            }


def stratified_sample(cases: list[dict], seed: int = 22, quotas=None) -> list[dict]:
    """Seeded draw without replacement inside each (era, rule, bucket). A case is drawn once."""
    quotas = SAMPLE_QUOTAS if quotas is None else quotas
    pools = collections.defaultdict(list)
    for row in rule_rows(cases):
        pools[row["era"], row["rule"], row["bucket"]].append(row)
    rng = random.Random(seed)
    taken: set[tuple[str, int]] = set()
    out = []
    for (bucket, rule), per_era in sorted(quotas.items()):
        for era, wanted in sorted(per_era.items()):
            pool = sorted(pools.get((era, rule, bucket), []), key=lambda r: r["row_id"])
            rng.shuffle(pool)
            got = 0
            for row in pool:
                key = (row["case_id"], row["occurrence"])
                if got == wanted:
                    break
                if key in taken:
                    continue
                taken.add(key)
                out.append(dict(row, stratum_size=len(pool)))
                got += 1
    return out


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for k errors in n rows."""
    if n <= 0:
        return (0.0, 1.0)
    p, z2 = k / n, z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def weighted_rate(strata: list[tuple[int, int, int]]) -> tuple[float, float, float]:
    """Population rate from (errors, sampled, population) strata, with a 95% interval.

    The variance uses the Agresti-Coull proportion so a stratum with no errors
    still contributes uncertainty, and applies the finite-population correction.
    """
    total = sum(size for _, n, size in strata if n)
    if not total:
        return (0.0, 0.0, 1.0)
    rate = var = 0.0
    for k, n, size in strata:
        if not n:
            continue
        w = size / total
        rate += w * k / n
        p = (k + 2) / (n + 4)
        var += w * w * p * (1 - p) / n * max(0.0, 1 - n / size)
    half = 1.959964 * math.sqrt(var)
    return (rate, max(0.0, rate - half), min(1.0, rate + half))


# ----------------------------------------------------------------- leakage

# The findings ("Tespitler") become `ad_text`. Quoted ad copy is cut out first,
# so these markers count what the Board itself wrote around the ad.
_QUOTED = re.compile(r"“[^“”\"]*[”\"]|\"[^“”\"]*[\"”]|‘[^‘’]{12,}’|''[^']{3,}''|«[^»]*»")
LEAK_MARKERS = {
    "verdict_language": r"aykırı|yanıltıcı|yanıltabil|yanıltıl|aldatıcı|aldatıl|ihlal|mevzuat|haksız\s+rekabet"
                        r"|\byasak|izin\s+verilmey|uygulanması\s+gereken|talep\s+yarat|endikasyon\s+belirt"
                        r"|tanımını\s+aşan|kanaat|değerlendiril|\bDolayısıyla",
    "missing_or_absent": r"yer\s+verilmed|yer\s+verilmemiş|belirtilmed|belirtilmemiş|bulunmad|bulunmama"
                         r"|olmadığı|sahip\s+olmad|sunulmad|sunulama|ispatlanama|gerçekleşmed",
    "advertiser_defence": r"savunma|cevabi|cevabı\s+yazı|Açıklamaları\s*:|(?:firma|şirket|reklam\s+veren)\w*\s+"
                          r"(?:tarafından\s+)?(?:yapılan|gönderilen|sunulan)\s+(?:açıklama|bilgi|belge|rapor)",
}
_CLOSING = re.compile(r"(?:tespit\s+edilmiştir|tespit\s+edilmiş\s+olup|belirlenmiştir|görülmüştür|anlaşılmıştır)"
                      r"\s*[\.:]?", re.I)
_BLEED_LABEL = re.compile(r"Değerlendirme\s*/?\s*Karar|Tespitler\s*:|Dosya\s*No\s*:|Yapılan\s+incelemeler\s+sonucunda")


def narrative(findings: str) -> str:
    """The findings with quoted ad copy replaced by a placeholder."""
    return _QUOTED.sub(" ◊ ", flat(findings))


def leak_flags(findings: str) -> dict[str, bool]:
    text = narrative(findings)
    flags = {name: bool(re.search(pattern, text, re.I)) for name, pattern in LEAK_MARKERS.items()}
    closings = list(_CLOSING.finditer(flat(findings)))
    tail = flat(findings)[closings[-1].end():].strip() if closings else ""
    flags["text_after_closing"] = len(tail) > 15
    flags["decision_bleed"] = bool(_BLEED_LABEL.search(text))
    return flags


def leak_rates(groups: dict[str, list[dict]]) -> dict:
    """Marker rates by group and overall verdict, with Wilson intervals."""
    out: dict = {}
    for name, cases in groups.items():
        out[name] = {}
        for label in ("violation", "clear"):
            rows = [leak_flags(c["findings"]) for c in cases if c["label"] == label and c["findings"]]
            n = len(rows)
            block = {"n": n}
            for key in (*LEAK_MARKERS, "text_after_closing", "decision_bleed"):
                k = sum(r[key] for r in rows)
                lo, hi = wilson(k, n)
                block[key] = {"k": k, "rate": round(k / n, 4) if n else None, "wilson95": [round(lo, 4), round(hi, 4)]}
            any_ = sum(any(r.values()) for r in rows)
            lo, hi = wilson(any_, n)
            block["any"] = {"k": any_, "rate": round(any_ / n, 4) if n else None, "wilson95": [round(lo, 4), round(hi, 4)]}
            out[name][label] = block
    return out


def verdict_auc(groups: dict[str, list[dict]], key, view, n_clear: int = 300, n_violation: int = 1500,
                repeats: int = 10, seed: int = 22) -> dict:
    """How well a bag-of-words model reads the overall verdict from `view(case)`.

    Every group is subsampled to the same class counts. Folds keep each
    advertiser (`key(case)`) together. This is a predictability measure: it
    includes real differences between ads, not only leakage.
    """
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold
    from sklearn.pipeline import make_pipeline

    out = {}
    for name, cases in groups.items():
        pos = [c for c in cases if c["label"] == "violation" and c["findings"]]
        neg = [c for c in cases if c["label"] == "clear" and c["findings"]]
        k_neg, k_pos = min(n_clear, len(neg)), min(n_violation, len(pos))
        scores = []
        for r in range(repeats):
            rng = random.Random(seed + r)
            draw = rng.sample(neg, k_neg) + rng.sample(pos, k_pos)
            texts = [view(c) for c in draw]
            y = np.array([int(c["label"] == "violation") for c in draw])
            who = [key(c) or f"row{i}" for i, c in enumerate(draw)]
            p = np.zeros(len(draw))
            for fit, held in StratifiedGroupKFold(5, shuffle=True, random_state=seed + r).split(texts, y, who):
                model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
                                      LogisticRegression(class_weight="balanced", max_iter=2000))
                model.fit([texts[i] for i in fit], y[fit])
                p[held] = model.predict_proba([texts[i] for i in held])[:, 1]
            scores.append(roc_auc_score(y, p))
        out[name] = {"auroc_mean": round(float(np.mean(scores)), 4), "auroc_sd": round(float(np.std(scores)), 4),
                     "clear": k_neg, "violation": k_pos, "repeats": repeats}
    return out


# ------------------------------------------------- independent extraction

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_SKIP = {_W + "del", _W + "moveFrom", _MC + "Fallback", _W + "instrText", _W + "delText",
         _W + "pPr", _W + "rPr"}


def _runs(el, out: list[str]) -> None:
    if el.tag in _SKIP:
        return
    if el.tag == _W + "t":
        out.append(el.text or "")
    elif el.tag == _W + "tab":
        out.append("\t")
    elif el.tag in (_W + "br", _W + "cr", _W + "p"):
        out.append("\n")
    elif el.tag == _W + "noBreakHyphen":
        out.append("-")
    for child in el:
        _runs(child, out)


def _paragraph(p) -> str:
    out: list[str] = []
    for child in p:
        _runs(child, out)
    return "".join(out)


def _blocks(body):
    for el in body:
        if el.tag == _W + "p":
            yield _paragraph(el)
        elif el.tag == _W + "tbl":
            for tr in el.iter(_W + "tr"):
                yield "\t".join(
                    " ".join(filter(None, (_paragraph(p).strip() for p in tc.iter(_W + "p"))))
                    for tc in tr.findall(_W + "tc"))
        elif el.tag == _W + "sdt" and el.find(_W + "sdtContent") is not None:
            yield from _blocks(el.find(_W + "sdtContent"))


def docx_text(path: Path, max_bytes: int = 60_000_000) -> str:
    with zipfile.ZipFile(path) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > max_bytes:
            raise ValueError(f"oversized document.xml in {path}")
        data = z.read(info)
    if b"<!DOCTYPE" in data[:4000] or b"<!ENTITY" in data[:4000]:
        raise ValueError(f"refusing XML with a DTD: {path}")
    return "\n".join(_blocks(ET.fromstring(data).find(_W + "body")))


def pdf_text(path: Path) -> str:
    """Content-order PDF text. Needs `pip install pypdfium2`."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(path))
    pages = [doc[i].get_textpage().get_text_range() for i in range(len(doc))]
    return "\n".join(pages).replace("\r\n", "\n").replace("\r", "\n")


def bulletin_text(path: Path) -> str:
    path = Path(path)
    return docx_text(path) if path.suffix.lower() == ".docx" else pdf_text(path)


_FIELDS = (
    ("file_no", r"Dosya\s*No"),
    ("ad_description", r"Şik[aâ]yet\s+Edilen\s+(?:Rekl[aâ]m\S*(?:\s*/\s*T\.?\s*U\.?)?|"
                       r"(?:Haksız\s+)?Ticari\s+Uygulama\S*|Ürün\S*)"),
    ("respondent", r"Şik[aâ]yet\s+Edilen(?:ler)?"),
    ("ad_date", r"(?:Rekl[aâ]m\S*\s+)?(?:Yayın\s*/\s*Erişim|Yayın|Erişim)\s+Tarih\S*"),
    ("medium", r"(?:Rekl[aâ]m\S*\s+)?Yayınlandığı\s+Mecra\S*"),
    ("findings", r"Tespit(?:ler)?"),
    ("decision", r"Değerlendirme\s*/?\s*Karar\S*"),
)
_INLINE = (r"(?=Dosya\s*No|Tespitler|Değerlendirme|Şik[aâ]yet\s+Edilen|"
           r"Rekl[aâ]m\S*\s+(?:Yayın|Erişim)|(?:Rekl[aâ]m\S*\s+)?Yayınlandığı)")
_LABEL = re.compile(
    r"(?m)(?:^[ \t\xa0]*(?:\d{1,3}\s*[\)\.\-]\s*)?|(?<=[ \t\xa0])" + _INLINE
    + r"|(?=Değerlendirme\s*/\s*Karar\s*:|Tespitler\s*:))(?:"
    + "|".join(f"(?P<{k}>{p})" for k, p in _FIELDS) + r")[ \t\xa0]*:")
_SECTOR = re.compile(r"^[A-ZÇĞİÖŞÜ][A-ZÇĞİÖŞÜ ,/&\-\(\)\.]{3,}$")
_FILE_NO = re.compile(r"\d{4}\s*[/\-]\s*\d+(?:\s*[-/]\s*[IVX]+)?")


def flat(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\u200b", "").replace("\xad", "")).strip()


def norm_file_no(s: str) -> str:
    m = _FILE_NO.search(s or "")
    if not m:
        return re.sub(r"\s+", "", s or "")
    return re.sub(r"\s+", "", m.group(0)).replace("-", "/", 1)


def segment(text: str) -> list[dict]:
    """Cut a bulletin into {field: text} blocks at each `Dosya No`."""
    marks = list(_LABEL.finditer(text))
    out: list[dict] = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        if m.lastgroup == "file_no":
            out.append({})
        if out:
            out[-1].setdefault(m.lastgroup, text[m.end():end])
    for case in out:
        if "decision" in case:
            lines = case["decision"].rstrip().split("\n")
            while lines and (not lines[-1].strip() or _SECTOR.match(lines[-1].strip())
                             or re.fullmatch(r"\s*\d{1,3}\s*[\)\.]?\s*", lines[-1])):
                lines.pop()
            case["decision"] = "\n".join(lines)
        for key in list(case):
            case[key] = flat(case[key])
        case["file_no"] = norm_file_no(case["file_no"])
    return out


def match_originals(cases: list[dict], originals: dict[int, list[dict]]) -> list[dict | None]:
    """The original block for each parsed case: same meeting and file number, in order."""
    index = collections.defaultdict(list)
    for meeting, blocks in originals.items():
        for block in blocks:
            if "decision" in block:
                index[meeting, block["file_no"]].append(block)
    used: collections.Counter = collections.Counter()
    out = []
    for case in cases:
        key = (case["meeting"], norm_file_no(case["file_no"]))
        i = used[key]
        used[key] += 1
        out.append(index[key][i] if i < len(index.get(key, [])) else None)
    return out


def squash(s: str) -> str:
    """Compare text across extractors: ignore spacing, hyphenation and quote style."""
    # pypdfium2 writes U+FFFE where a line ends in a hyphen.
    s = re.sub("[\\s\\-\u00ad\ufffe\u0002]+", "", flat(s))
    return s.translate(str.maketrans("’‘“”", "''\"\""))
