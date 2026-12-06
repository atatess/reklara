"""Guarantees of the v3 candidate train split (scripts/08_build_train_candidate.py).

Fixture tests and the manifest test run everywhere. Tests on the built files
need data/dataset-v3-candidate/train.jsonl, and the last two also need the older
bulletins (UYUM_OLD_CASES, default data/raw/old_cases.jsonl). Both are untracked.
"""

import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum import leakage  # noqa: E402
from uyum.dataset import advertiser_key, build_examples, read_jsonl, write_jsonl  # noqa: E402

BASE = ROOT / "data/dataset"
CANDIDATE = ROOT / "data/dataset-v3-candidate"
OLD = Path(os.environ.get("UYUM_OLD_CASES") or ROOT / "data/raw/old_cases.jsonl")
built = pytest.mark.skipif(not (CANDIDATE / "train.jsonl").exists(), reason="candidate not built")
with_old = pytest.mark.skipif(not OLD.exists(), reason="older bulletins not available")


def script():
    path = ROOT / "scripts/08_build_train_candidate.py"
    spec = importlib.util.spec_from_file_location("build_train_candidate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def text(seed: int) -> str:
    """Findings no other seed shares a phrase with (digits are masked, so spell them)."""
    tag = "".join("abcdefghij"[int(d)] for d in str(seed))
    return " ".join(f"{w}{tag}" for w in "alfa beta gama delta zeta teta iota kapa lamda sigma".split())


def case(meeting, seed, respondent="", findings=None, *, file_no=None, label="violation",
         articles=("13/1",), desc="", decision="", date="2020-01-01"):
    file_no = file_no or f"2020/{seed}"
    return {"case_id": f"rk{meeting}-{file_no.replace('/', '-')}", "meeting": meeting,
            "meeting_date": date, "sector": "S", "file_no": file_no, "respondent": respondent,
            "ad_description": desc, "ad_date": None, "medium": "İnternet",
            "findings": text(seed) if findings is None else findings, "ad_quotes": [],
            "decision": decision, "label": label,
            "articles": list(articles) if label == "violation" else [], "sanctions": [], "fine_tl": None}


def matches(pool_case, held_out_case) -> dict:
    return leakage.EvalIndex([held_out_case]).match(pool_case)


# ----------------------------------------------------------------- matching

@pytest.mark.parametrize("pool, held_out", [
    ("Yeni Mağazacılık A. Ş.", "Yeni Mağazacılık A.Ş."),
    ("BİM Birleşik Mağazalar A.Ş.", "Bim Birleşik Mağazalar A.Ş."),
    ("A-101 Yeni Mağazacılık A.Ş. Şikayet Edilen Reklam “Telefon” reklamları", "Yeni Mağazacılık Anonim Şirketi"),
    ("Aksu Vital Doğal Ürünler Gıda Sanayi Ve Tic. A.Ş.", "Aksuvital Doğal Ürünler Gıda Sanayi Ticaret A.Ş."),
    ("Hürriyet Gazetecilik ve Maatbacılık A.Ş.", "Hürriyet Gazetecilik ve Matbaacılık Anonim Şirketi"),
    ("LC Waikiki Mağazacılık Hizmetleri Ticaret A.Ş.", "Lcw Mağazacılık Hizmetleri Tic. A.Ş."),
    ("Glaxosmithkline Tüketici Sağlığı A.Ş.", "Haleon Tüketici Sağlığı A.Ş."),
    ("Evdiz Alışveriş Merkezleri Gıda A.Ş.", "Evdiz Alışveriş Merk. Gıda A.Ş."),
    ("Prof. Dr. Deniz Ada ÖRNEK", "Deniz Ada ÖRNEK"),
])
def test_advertiser_the_repo_key_misses_is_matched(pool, held_out):
    assert advertiser_key(pool) != advertiser_key(held_out)
    assert matches(case(300, 1, pool), case(372, 2, held_out))


@pytest.mark.parametrize("pool, held_out", [
    ("Metin KAYA (Trendyol Satıcı Hesabı)", "Dsm Grup Danışmanlık İletişim ve Satış Ticaret A.Ş."),
    ("Lifecell Farma İlaç San. A.Ş.", "Turkcell İletişim Hizmetleri A.Ş."),
    ("Cevher Kozmetik ve Sağlık Sanayi Tic. A.Ş.", "Özel Cevher Grup Ağız ve Diş Sağlığı Hizmetleri Ltd. Şti."),
    ("Garantili Arabam Oto Ekspertiz", "Arabam Com İnternet ve Bilgi Hizmetleri A.Ş."),
    ("Loradent Ağız ve Diş Sağlığı Polikliniği", "Linadent Ağız ve Diş Sağlığı Polikliniği"),
    ("Dr. Mehmet YILDIZ", "Dr. Mehmet TOPÇU"),
])
def test_unrelated_advertisers_are_kept_apart(pool, held_out):
    assert not matches(case(300, 1, pool), case(372, 2, held_out))


def test_names_the_parser_misplaced_are_recovered():
    in_file_no = case(240, 1, file_no="2014/904 Şikayet Edilenler: Dent Lazer Özel Sağlık Hizmetleri Ltd. Şti.")
    assert matches(in_file_no, case(372, 2, "Dent Lazer Özel Sağlık Hizmetleri A.Ş."))
    in_decision = case(300, 3, decision="Buna göre, reklam veren Pegasus Hava Taşımacılığı A.Ş. hakkında ceza")
    assert matches(in_decision, case(372, 4, "Pegasus Hava Taşımacılığı A.Ş."))
    # "... adresli internet sitesi" describes a page. It is nobody's name.
    page = "Buna göre, reklam veren {} adresli internet sitesi hakkında ceza"
    assert not matches(case(300, 5, decision=page.format("www.birinci.com")),
                       case(372, 6, "Belirsiz", decision=page.format("www.ikinci.com")))


def test_own_sites_and_accounts_match_but_platforms_do_not():
    def site(meeting, seed, name, url):
        return case(meeting, seed, name, desc=f"{url} adresli internet sitesi")

    assert "domain" in matches(site(300, 1, "Ferda Uslu", "www.fermentemutfagim.com"),
                               site(372, 2, "Bambaşka Gıda A.Ş.", "https://fermentemutfagim.com/urun"))
    for a, b in (("www.trendyol.com/x", "www.trendyol.com/y"), ("www.neredekal.com/a", "www.neredekal.com/b"),
                 ("www.birurun.gen.tr", "www.baskaurun.gen.tr")):
        assert not matches(site(300, 1, "Ali Veli", a), site(372, 2, "Ayşe Fatma", b))
    account = "Şahsa ait “peppycooky” isimli Instagram hesabından yayınlanan {} paylaşımı"
    assert "handle" in matches(case(300, 1, "Ali Veli", account.format(text(1))),
                               case(372, 2, "Ayşe Fatma", account.format(text(2))))


def test_copied_text_matches_but_shared_boilerplate_does_not():
    copied = " ".join(text(n) for n in (11, 12, 13))
    assert "near_text" in matches(
        case(300, 1, "Ali Veli", f"www.a.com adresinde 01.02.2020 günü {copied}"),
        case(372, 2, "Ayşe Fatma", f"www.b.com adresinde 03.04.2026 günü {copied}"))
    boiler = "şeklinde ifadelere yer verildiği tespit edilmiştir"
    assert not matches(case(300, 1, "Ali Veli", f"{copied} {boiler}"),
                       case(372, 2, "Ayşe Fatma", f"{' '.join(text(n) for n in (21, 22, 23))} {boiler}"))


# ------------------------------------------------------------ training pool

def candidate(old, current):
    base = [r for r in build_examples(current) if r["split"] == "train"]
    return leakage.build_candidate(old, current, base)


def case_ids(result, rule="genel"):
    return sorted(leakage.row_decision(r) for r in result["rows"] if r["rule"] == rule)


def test_calib_and_test_labels_are_never_read():
    old = [case(300, n, f"Firma{n} Sanayi A.Ş.") for n in (1, 2)]
    held = [case(366, 3, "Firma1 Sanayi A. Ş."), case(372, 4, "Bambaşka Ticaret A.Ş.")]
    flipped = [dict(c, label="clear", articles=[]) for c in held]
    current = [case(350, 5, "Yerli Gıda A.Ş.")]
    a, b = candidate(old, current + held), candidate(old, current + flipped)
    assert a["rows"] == b["rows"] and case_ids(a) == ["rk300-2020-2", "rk350-2020-5"]


def test_file_numbers_redecisions_and_contradictions():
    again = " ".join(text(n) for n in (31, 32, 33))
    same_input = " ".join(text(n) for n in (41, 42))
    old = [
        # one number, two unrelated files: both stay
        case(300, 1, "Armut Gıda A.Ş.", file_no="2020/7"),
        case(305, 2, "Kiraz Tekstil A.Ş.", file_no="2020/7", label="clear"),
        # one matter decided twice: the later decision stays
        case(300, 3, "Erik Mobilya A.Ş.", again, file_no="2020/8"),
        case(305, 4, "Erik Mobilya A.Ş.", again, file_no="2020/8", label="clear"),
        # identical input, opposite verdicts: neither stays
        case(301, 5, "Ayva Optik A.Ş.", same_input, file_no="2020/9"),
        case(301, 6, "Nar Elektronik A.Ş.", same_input, file_no="2020/10", label="clear"),
        # two respondents in one file: separate decisions, both stay
        case(302, 7, "Dut Kozmetik A.Ş.", file_no="2020/11"),
        case(302, 8, "İncir Turizm A.Ş.", file_no="2020/11"),
    ]
    result = candidate(old, [case(372, 99, "Muz Lojistik A.Ş.")])
    assert case_ids(result) == ["rk300-2020-7", "rk302-2020-11", "rk302-2020-11#2",
                                "rk305-2020-7", "rk305-2020-8"]
    reasons = {(e["decision_id"], e.get("rule")): e["reason"] for e in result["exclusions"]}
    assert reasons["rk300-2020-8", None] == "superseded_decision"
    for rule in ("genel", "indirim_fiyat"):  # the two rules the verdicts disagree on
        assert reasons["rk301-2020-9", rule] == reasons["rk301-2020-10", rule] == "conflicting_input"
    # where both copies say 0, one row remains
    assert len([r for r in result["rows"] if r["rule"] == "sunum" and r["case_id"].startswith("rk301-")]) == 1


def test_build_end_to_end(tmp_path):
    current = [
        case(350, 1, "Yerli Gıda A.Ş."),
        case(351, 2, "Sızan Mağazacılık A. Ş."),   # the repo key lets this into v2 train
        case(366, 3, "Sızan Mağazacılık A.Ş."),
        case(372, 4, "Vodafone Telekomünikasyon A.Ş."),
    ]
    old = [
        case(230, 5, "Eski Yönetmelik A.Ş."),      # before the 2015 regulation
        case(240, 6, "Vodafone Net İletişim A.Ş."),
        case(300, 7, "Temiz Tarım A.Ş.", file_no="2019/12 Şikayet Edilen Reklam: afiş"),
        case(330, 8, "Duru Süt A.Ş.", date="2022-02-14"),
    ]
    base = tmp_path / "dataset"
    release = {"version": "fixture", "splits": {}}
    for split in ("train", "calib", "test"):
        write_jsonl(base / f"{split}.jsonl", [r for r in build_examples(current) if r["split"] == split])
        crlf = (base / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        release["splits"][split] = {"sha256": hashlib.sha256(crlf).hexdigest()}
    (base / "release.json").write_text(json.dumps(release), encoding="utf-8")
    write_jsonl(tmp_path / "cases.jsonl", current)
    write_jsonl(tmp_path / "old.jsonl", old)
    before = {p.name: p.read_bytes() for p in base.iterdir()}

    build = script().build
    paths = dict(cases_path=tmp_path / "cases.jsonl", base=base)
    manifest = build(tmp_path / "old.jsonl", tmp_path / "out", **paths)
    out = tmp_path / "out"
    rows = read_jsonl(out / "train.jsonl")

    assert {p.name: p.read_bytes() for p in base.iterdir()} == before
    for split in ("calib", "test"):
        assert (out / f"{split}.jsonl").read_bytes() == before[f"{split}.jsonl"]
    for split, info in manifest["splits"].items():
        assert info["sha256"] == hashlib.sha256((out / f"{split}.jsonl").read_bytes()).hexdigest()
    assert sorted({r["case_id"] for r in rows}) == ["rk300-2019-12", "rk330-2020-8", "rk350-2020-1"]
    assert {r["meeting_date"] for r in rows if r["meeting"] == 330} == {"2023-02-14"}
    again = build(tmp_path / "old.jsonl", tmp_path / "again", **paths)
    assert again == manifest
    assert (tmp_path / "again/train.jsonl").read_bytes() == (out / "train.jsonl").read_bytes()
    with pytest.raises(ValueError, match="base dataset"):
        build(tmp_path / "old.jsonl", base, **paths)
    (base / "test.jsonl").write_bytes(before["test.jsonl"] + b"\n")
    with pytest.raises(ValueError, match="does not match"):
        build(tmp_path / "old.jsonl", tmp_path / "stale", **paths)


# --------------------------------------------------------- the real release

def manifest():
    return json.loads((CANDIDATE / "release.json").read_text(encoding="utf-8"))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_manifest_pins_the_released_calib_and_test():
    v2 = json.loads((BASE / "release.json").read_text(encoding="utf-8"))
    for split in ("train", "calib", "test"):
        data = (BASE / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
        # data/dataset is still board-citations-v2, whose hashes were taken with CRLF.
        assert sha(data.replace(b"\n", b"\r\n")) == v2["splits"][split]["sha256"]
        if split != "train":
            assert manifest()["splits"][split]["sha256"] == sha(data)
            assert manifest()["splits"][split]["rows"] == v2["splits"][split]["rows"]


@built
def test_candidate_files():
    release = manifest()
    for split, info in release["splits"].items():
        data = (CANDIDATE / f"{split}.jsonl").read_bytes()
        assert (sha(data), data.count(b"\n")) == (info["sha256"], info["rows"])
    assert sha((CANDIDATE / "exclusions.jsonl").read_bytes()) == release["exclusions"]["sha256"]
    for split in ("calib", "test"):
        assert (CANDIDATE / f"{split}.jsonl").read_bytes() == (BASE / f"{split}.jsonl").read_bytes()

    train = read_jsonl(CANDIDATE / "train.jsonl")
    held = read_jsonl(BASE / "calib.jsonl") + read_jsonl(BASE / "test.jsonl")
    assert len({r["id"] for r in train}) == len(train)
    for key in ("id", "case_id"):
        assert not {r[key] for r in train} & {r[key] for r in held}
    assert all(r["split"] == "train" and 234 <= r["meeting"] <= 364 for r in train)
    inputs = [(r["rule"], leakage.model_input(r)) for r in train]
    assert len(set(inputs)) == len(inputs)
    assert not {i for _, i in inputs} & {leakage.model_input(r) for r in held}


@built
@with_old
def test_no_training_case_shares_anything_with_calib_or_test():
    old = leakage.prepare_old_cases(read_jsonl(OLD))
    current = read_jsonl(ROOT / "data/cases.jsonl")
    cases = dict(zip(leakage.decision_ids(old) + leakage.decision_ids(current), old + current))
    held = [c for c in current if c["meeting"] >= 365]
    ids = sorted({leakage.row_decision(r) for r in read_jsonl(CANDIDATE / "train.jsonl")})
    index = leakage.EvalIndex(held)
    assert not {d: hits for d in ids if (hits := index.match(cases[d]))}

    # Checks that do not go through the matcher.
    def plain(name):
        s = name.replace("İ", "i").replace("I", "ı").lower().split("şikayet")[0]
        s = re.sub(r"\ba\s*\.\s*ş\b|\b(anonim|limited|şirketi|ltd|şti|san|tic|sanayi|ticaret|ve)\b", " ", s)
        found = re.findall(r"[a-zçğıöşü0-9]+", s)[:3]
        return "" if not found or found[0] in ("https", "www", "belirsiz") else " ".join(found)

    assert not ({plain(cases[d]["respondent"]) for d in ids} & {plain(c["respondent"]) for c in held}) - {""}
    assert not {advertiser_key(cases[d]["respondent"]) for d in ids} & (
        {advertiser_key(c["respondent"]) for c in held} - {""})
    assert not {cases[d]["file_no"].strip() for d in ids} & {c["file_no"].strip() for c in held}


@with_old
def test_rebuild_reproduces_the_tracked_manifest(tmp_path):
    script().build(OLD, tmp_path / "candidate")
    assert (tmp_path / "candidate/release.json").read_bytes() == (CANDIDATE / "release.json").read_bytes()
