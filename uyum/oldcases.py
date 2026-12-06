"""Which Board decisions from before meeting 343 are safe to add to training.

The rules come from the issue #22 label audit (docs/data/audit-old-labels.md).
This module only builds extra `train` rows. It never writes calibration or test
data; it reads those cases to keep their advertisers and files out.
"""

from __future__ import annotations

import collections
import hashlib
import random
import re
import unicodedata

from .dataset import advertiser_key, build_examples, split_of
from .oldaudit import flat, leak_flags

# pypdfium2 writes this where a PDF line ends in a hyphen.
HYPHEN_BREAK = chr(0xFFFE)
# 227-233 were decided under the pre-2015 regulation or in the changeover.
# 295 and 296 are reasoned-decision files, not bulletins.
MEETINGS = (234, 342)
# The issue-22 pdfminer conversion scrambled word order in these PDF bulletins.
PDF_MEETINGS = frozenset({289, 337, 338, 339, 340, 341, 342})
# The meeting 330 bulletin prints 2022; meetings 329 and 331 are Jan and Mar 2023.
DATE_FIXES = {330: "2023-02-14"}

_ABSORBED = re.compile(
    r"\s*(?:Şik[aâ]yet\s+Edilen(?:ler)?\b|Rekl[aâ]m\S*\s+(?:Yayın|Erişim)\S*\s+Tarih).*$", re.S)
_AD_LABEL = re.compile(
    r"Şik[aâ]yet\s+Edilen\s+(?:Rekl[aâ]m\S*(?:\s*/\s*(?:T\.?\s*U\.?|HTU|Ticari\s+Uygulama\S*|"
    r"Haksız\s+Ticari\s+Uygulama\S*))?|(?:Haksız\s+)?Ticari\s+Uygulama\S*|Ürün\S*)\s*:?\s*", re.I)
_FILE_NO = re.compile(r"(\d{4})\s*/\s*(\d+)(\s*-\s*[IVX]+\b)?")
# "Buna göre, reklam veren/ticari uygulamada bulunan X hakkında" names the respondent.
_DECIDED_AGAINST = re.compile(
    r"Buna\s+göre\s*,?\s*(?:reklam\s*veren|mecra\s+kuruluşu|ticari\s+uygulamada\s+bulunan)"
    r"(?:\s*/\s*(?:haksız\s+)?(?:ticari\s+uygulamada\s+bulunan|reklam\s*veren|mecra\s+kuruluşu))*"
    r"(?:\s+sıfatıyla)?\s+[“\"]?(.{3,160}?)[”\"]?\s+hakkında", re.I)

# Clears that turn on scope or procedure instead of the ad's content.
PROCEDURAL_CLEAR = re.compile(
    r"tüketicilere\s+yönelik\s+olmadığ|tüketiciye\s+yönelik\s+olmadığ|kapsamında\s+değerlendirilemeyeceği"
    r"|kapsamı\s+dışında|kapsamında\s+olmadığ|görev(?:\s+ve\s+yetki)?\s+alanı|delil\s+niteliği"
    r"|değerlendirilmesinin\s+mümkün\s+olmadığ|bireysel\s+nitelikte", re.I)

# A violation whose reasoning names the family's conduct but whose citation list
# omits the family's articles. Those old rows get no label for that rule.
UNDER_CITED = {
    "ortulu_reklam": r"örtülü\s+reklam",
    "sunum": r"ana\s+vaa[td]|esaslı\s+unsur|alt\s*yazı|altyazı|dipnot|durağan\s+yazı",
    "indirim_fiyat": r"indirim\s+oran\S*(?:(?!alkol).){0,80}gerçeği\s+yansıtma|indirimden\s+önceki\s+(?:satış\s+)?fiyat",
    "ispat": r"ispata\s+muhtaç|ispatlanama|ispat\s+edileme|kanıtlanama",
}
LEAK_BLOCKERS = ("verdict_language", "advertiser_defence", "text_after_closing", "decision_bleed")
# The class of each rule that is too small in board-citations-v2 train for the
# 400-row sampling budget. `ispat` already has enough of both, so it takes none.
RARE = {"genel": 0, "ortulu_reklam": 1, "indirim_fiyat": 1, "sunum": 1, "haksiz_uygulama": 1}

_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
# Legal forms and prefixes ("in liquidation", "limited liability co-op") that many firms share.
_GENERIC = frozenset(
    "a s as ltd sti anonim limited sirketi sirket sanayi sanayii ticaret san tic ve dis ic "
    "tasfiye halinde sinirli sorumlu uygulamada bulunan reklam veren".split())


def fold(s: str) -> str:
    """Turkish-aware, accent-free lowercase. `str.lower` turns 'İ' into two code points."""
    s = s.replace("I", "ı").replace("İ", "i").lower()
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return s.translate(_FOLD)


def advertiser_keys(name: str) -> set[str]:
    """Keys under which two spellings of one advertiser meet. Any shared key is a match.

    Over-matching only drops training rows; under-matching leaks into evaluation.
    """
    if re.search(r"https?:|www\.", name, re.I):
        # A bare address: the account or domain is the advertiser, not "https www instagram".
        return {fold(h) for h in re.findall(r"(?:instagram\.com/|https?://(?:www\.)?|www\.)(?!instagram\.com)"
                                            r"([\w\-]{4,})", name, re.I)}
    keys = {advertiser_key(name)}
    words = re.sub(r"\ba\.\s*[sş]\b\.?", " ", fold(name))
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", words).split() if w not in _GENERIC]
    if words:
        keys.add(" ".join(words[:3]))
        # "Turkcell İletişim Hizm." and "... Hizmetleri" differ only in the third word.
        if len(words) >= 2 and len(words[0]) + len(words[1]) >= 12:
            keys.add(" ".join(words[:2]))
    return {k for k in keys if k}


def advertiser_name_key(name: str) -> str:
    """One canonical key per advertiser, for capping."""
    keys = advertiser_keys(name)
    folded = keys - {advertiser_key(name)} or keys
    return min(folded, key=lambda k: (len(k), k), default="")


def file_key(file_no: str) -> str:
    m = _FILE_NO.search(file_no or "")
    if not m:
        return (file_no or "").strip()
    return f"{m[1]}/{m[2]}" + "".join((m[3] or "").split())


def repair(case: dict, original: dict | None = None) -> dict:
    """A copy with parsing defects fixed. `original` is the matching `oldaudit.segment` block."""
    c = dict(case)
    raw = c.get("respondent", "")
    file_no = c.get("file_no", "")
    # "2014/904 Şikayet Edilenler: X": the respondent ended up in the file number.
    absorbed = re.search(r"Şik[aâ]yet\s+Edilenler?\s*:\s*(.+)$", file_no)
    if absorbed and not raw:
        raw = absorbed[1]
    ad = c.get("ad_description", "")
    label = _AD_LABEL.search(raw) or _AD_LABEL.search(file_no)
    if label and not ad:
        source = label.string
        ad = re.split(r"\s*Rekl[aâ]m\S*\s+(?:Yayın|Erişim)", source[label.end():])[0].strip()
    respondent = _ABSORBED.sub("", raw).strip()
    if original:
        respondent = _ABSORBED.sub("", original.get("respondent", "")).strip() or respondent
        ad = _AD_LABEL.sub("", original.get("ad_description", "")).strip() or ad
        if c["meeting"] in PDF_MEETINGS:
            for key in ("findings", "decision", "medium"):
                if original.get(key):
                    c[key] = original[key].replace(HYPHEN_BREAK, "-")
    if not respondent:
        named = _DECIDED_AGAINST.search(c.get("decision", ""))
        respondent = named[1].strip() if named else ""
    # "A. Ş." and "A.Ş." must produce one `advertiser_key`.
    respondent = re.sub(r"\bA\.\s+Ş\b\.?", "A.Ş.", respondent)
    c.update(respondent=respondent, ad_description=ad.strip(), file_no=file_key(file_no))
    c["case_id"] = f"rk{c['meeting']}-{c['file_no'].replace('/', '-')}"
    c["meeting_date"] = DATE_FIXES.get(c["meeting"], c.get("meeting_date"))
    return c


def select_cases(old: list[dict], current: list[dict], originals: list[dict | None] | None = None,
                 drop_leaky: bool = True) -> tuple[list[dict], collections.Counter]:
    """Repaired old cases that pass every case-level check, and why the others did not.

    `current` is data/cases.jsonl. `originals` aligns with `old` (see
    `oldaudit.match_originals`); without it the PDF meetings are dropped.
    """
    originals = originals or [None] * len(old)
    if len(originals) != len(old):
        raise ValueError("originals must align with the old cases")
    held = [repair(c) for c in current if split_of(c["meeting"]) in ("calib", "test")]
    if not held:
        raise ValueError("Need the calibration and test cases to exclude their advertisers")
    held_advertisers = set().union(*(advertiser_keys(c["respondent"]) for c in held))
    held_files = {file_key(c["file_no"]) for c in held}
    # A file decided again for the same advertiser: the later decision stands.
    latest: dict[tuple[str, str], int] = {}
    repaired = [repair(c, o) for c, o in zip(old, originals)]
    for c in repaired + [repair(c) for c in current if split_of(c["meeting"]) == "train"]:
        key = (c["file_no"], advertiser_key(c["respondent"]))
        latest[key] = max(latest.get(key, 0), c["meeting"])

    kept, dropped, seen = [], collections.Counter(), set()
    for c, original in zip(repaired, originals):
        identity = (c["meeting"], c["file_no"], c["respondent"], c["findings"])
        if not MEETINGS[0] <= c["meeting"] <= MEETINGS[1]:
            reason = "meeting_out_of_range"
        elif c["meeting"] in PDF_MEETINGS and not (original or {}).get("findings"):
            reason = "pdf_word_order"
        elif c["label"] not in ("violation", "clear"):
            reason = "no_verdict"
        elif not c["findings"]:
            reason = "no_findings"
        elif not c["respondent"]:
            reason = "no_respondent"
        elif c["file_no"] in held_files:
            reason = "file_in_calib_or_test"
        elif advertiser_keys(c["respondent"]) & held_advertisers:
            reason = "advertiser_in_calib_or_test"
        elif latest[c["file_no"], advertiser_key(c["respondent"])] > c["meeting"]:
            reason = "superseded_by_later_decision"
        elif identity in seen:
            reason = "duplicate"
        elif c["label"] == "clear" and PROCEDURAL_CLEAR.search(c["decision"]):
            reason = "procedural_clear"
        elif drop_leaky and any(leak_flags(c["findings"])[k] for k in LEAK_BLOCKERS):
            reason = "findings_leak"
        else:
            reason = None
        if reason:
            dropped[reason] += 1
        else:
            seen.add(identity)
            kept.append(c)
    return kept, dropped


def old_rows(cases: list[dict], current: list[dict]) -> list[dict]:
    """Train rows for selected old cases, with under-cited family negatives removed."""
    combined = cases + [repair(c) for c in current]
    decisions, seen = {}, collections.Counter()
    for c in combined:  # the numbering `build_examples` uses
        seen[c["case_id"]] += 1
        n = seen[c["case_id"]]
        decisions[c["case_id"] if n == 1 else f"{c['case_id']}#{n}"] = c
    out = []
    for row in build_examples(combined):
        if row["meeting"] > MEETINGS[1]:
            continue
        case = decisions[row["id"].rsplit(":", 1)[0]]
        pattern = UNDER_CITED.get(row["rule"])
        if (pattern and row["label"] == 0 and case["label"] == "violation"
                and re.search(pattern, case["decision"], re.I)):
            continue
        if row["split"] != "train":
            raise AssertionError("old cases must only produce train rows")
        out.append(dict(row, source="rk_bulletin_old", respondent=case["respondent"]))
    return out


def _rank(row: dict, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{row['id']}".encode()).hexdigest()


def cap_per_advertiser(rows: list[dict], cap: int, seed: int = 22) -> list[dict]:
    """At most `cap` rows per advertiser inside each (rule, label) bucket."""
    used: collections.Counter = collections.Counter()
    keep = set()
    for row in sorted(rows, key=lambda r: _rank(r, seed)):
        key = row["rule"], row["label"], advertiser_name_key(row.get("respondent") or row["group"])
        if used[key] < cap:
            used[key] += 1
            keep.add(row["id"])
    return [r for r in rows if r["id"] in keep]


def era_matched(old: list[dict], current_train: list[dict], rare: dict[str, int] | None = None,
                seed: int = 22) -> list[dict]:
    """Take every rare-class old row and enough of the other class to match its old share.

    If old rows entered only one class of a rule, "reads like an old bulletin"
    would predict the label. `rare` maps each rule to the label that needs rows;
    rules left out get no old rows.
    """
    rare = RARE if rare is None else rare
    have = collections.Counter((r["rule"], r["label"]) for r in current_train)
    pools = collections.defaultdict(list)
    for row in old:
        pools[row["rule"], row["label"]].append(row)
    rng = random.Random(seed)
    out = []
    for rule, label in sorted(rare.items()):
        added = sorted(pools[rule, label], key=lambda r: r["id"])
        other = sorted(pools[rule, 1 - label], key=lambda r: r["id"])
        if not added or not have[rule, label]:
            continue
        # added / current_rare == wanted / current_other keeps the old share equal.
        wanted = min(len(other), round(len(added) * have[rule, 1 - label] / have[rule, label]))
        rng.shuffle(other)
        out.extend(added + other[:wanted])
    return out


def overlap_report(rows: list[dict], current: list[dict]) -> dict[str, int]:
    """Counts that must all be zero before old rows are used."""
    held = [repair(c) for c in current if split_of(c["meeting"]) in ("calib", "test")]
    keys = set().union(set(), *(advertiser_keys(c["respondent"]) for c in held))
    ids = {c["case_id"] for c in held}
    texts = {flat(c["findings"]) for c in held if c["findings"]}
    return {
        "advertiser": sum(bool(advertiser_keys(r.get("respondent") or r["group"]) & keys) for r in rows),
        "case_id": sum(r["case_id"] in ids for r in rows),
        "findings_text": sum(flat(r["ad_text"]) in texts for r in rows),
        "not_train": sum(r["split"] != "train" or r["meeting"] > MEETINGS[1] for r in rows),
    }
