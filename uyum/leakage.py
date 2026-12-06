"""Leakage filters and deduplication for adding older Board bulletins to training.

`uyum.dataset.build_examples` keeps advertisers apart with one string key. The
older bulletins break it: "A. Ş." with a space, dotted capital İ, brand names in
another word order, subsidiaries and trade names, and complaint text glued into
the respondent or file-number field. This module adds stronger matching against
calib and test, and deduplicates the training pool.

Calib and test labels are never used. Matching reads their respondent, file
number, description and findings. The decision text of a calib/test case is read
only to recover an advertiser name when the respondent field is empty.
"""

from __future__ import annotations

import collections
import difflib
import re
import unicodedata

from .dataset import SPLITS, advertiser_key, build_examples, split_of
from .prompt import AD_CHAR_LIMIT
from .rules import RULES, rule_label

OLD_MEETINGS = (234, 342)   # 227-233 are pre-2015 regulation or transitional
EVAL_FIRST_MEETING = SPLITS["calib"][0]  # calib 365-369, test 370+
# Bulletin typos, checked against the neighbouring meetings.
DATE_CORRECTIONS = {330: ("2022-02-14", "2023-02-14")}  # 329 is Jan 2023, 331 Mar 2023

# Findings overlap with a calib/test case, on 4-word shingles with URLs and
# numbers masked. Shared Board boilerplate stays below these.
NEAR_JACCARD = 0.6
NEAR_CONTAINMENT = 0.6
NEAR_MIN_SHARED = 20
EXACT_MIN_WORDS = 8
# Re-decisions inside the training pool.
SAME_FILE_CONTAINMENT = 0.5
SAME_FILE_SAME_ADVERTISER_CONTAINMENT = 0.25
CROSS_FILE_JACCARD = 0.9

# First entry that applies is reported as the main reason.
SIGNALS = ("case_id", "file_no", "same_text", "near_text", "repo_key", "name", "core",
           "person", "trade_name", "fuzzy", "brand", "domain", "handle", "linked_redecision")


# --------------------------------------------------------------- text basics

def fold(text: str) -> str:
    """Turkish-aware ASCII lowercase: 'BİM', 'Bim' and 'bım' all become 'bim'."""
    s = unicodedata.normalize("NFKC", text or "").replace("İ", "i").lower()
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).replace("ı", "i")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


_URL = re.compile(
    r"(?:https?://|www\d?\.)[^\s\"'“”‘’<>()\[\],;]*"
    r"|(?<![a-z0-9.@_\-])(?:[a-z0-9\-]+\.)+(?:com|net|org)(?:\.tr)?"
    r"(?:/[^\s\"'“”‘’<>()\[\],;]*)?(?![a-z0-9])")


def masked_words(text: str) -> list[str]:
    s = _URL.sub(" url ", fold(text))
    s = re.sub(r"\d+(?:[.,:/\-]\d+)*", " n ", s)
    return re.findall(r"[a-z]+", s)


def shingles(tokens: list[str], n: int = 4) -> frozenset[str]:
    return frozenset(" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1))


def overlap(a: frozenset, b: frozenset) -> tuple[float, float, int]:
    """-> (Jaccard, containment of the smaller set, shared count)."""
    shared = len(a & b)
    if not shared:
        return 0.0, 0.0, 0
    return shared / (len(a) + len(b) - shared), shared / min(len(a), len(b)), shared


# ---------------------------------------------------------- advertiser names

# "Şikayet Edilen ..." left inside a field by the parser (including PDF word-order damage).
_TAIL = re.compile(r"(?<![a-z0-9])(?:sika?y?et|edilen|edien)(?![a-z0-9])")
_FILE_NAME = re.compile(r"(?:sika?y?et\s+edilen(?:ler)?|incelemeye alinmis bulunan)\s*[:,]?\s+"
                        r"(?!reklam|ticari|/)(.+)")
_DECISION_NAME = re.compile(
    r"reklam\s?veren(?:ler)?(?:\s*(?:/|ve)\s*(?:satici|saglayici|araci|hizmet saglayici))?"
    r"\s+(.{3,160}?)\s+hakkinda")
_PLACEHOLDERS = {"", "belirsiz", "bilinmiyor", "tespit edilemedi", "mechul", "firma", "sirket",
                 "sahis", "kurulus", "kisi", "konumundaki", "adi gecen", "soz konusu"}
# Words that turn a captured "name" into a description of where the ad ran.
_LOCATOR = re.compile(r"(?<![a-z])(?:url adresli|adresli|sitesi|sitesinde|hesabi|hesap|sayfasi|isimli|"
                      r"adli|uzerinden)(?![a-z])")
_PARENS = re.compile(r"\([^()]*\)?")

_LEGAL_ABBR = re.compile(r"(?<![a-z0-9])(?:t\s*\.\s*)?a\s*\.\s*[so](?![a-z0-9])\.?|(?<![a-z0-9])as\s*$")
_LEGAL = frozenset("anonim sirketi sirket sti ltd limited san sanayi sanayii tic ticaret ve ile "
                   "llc gmbh co corp bv koll kollektif ortakligi".split())
_LEGAL_FORM = re.compile(r"a\.\s?s|(?<![a-z])(?:anonim|ltd|limited|sti|sirketi)(?![a-z])")
_ABBREV = {"paz": "pazarlama", "hiz": "hizmetleri", "hizm": "hizmetleri", "ins": "insaat",
           "teks": "tekstil", "gid": "gida", "elk": "elektronik", "elek": "elektronik",
           "elekt": "elektronik", "ilet": "iletisim", "dan": "danismanlik", "sag": "saglik",
           "ur": "urunleri", "urn": "urunleri", "urun": "urunleri", "mal": "mallari",
           "kuy": "kuyumculuk", "rek": "reklamcilik", "yay": "yayincilik", "mgz": "magazacilik",
           "mag": "magazacilik", "koz": "kozmetik", "ith": "ithalat", "ihr": "ihracat",
           "muh": "muhendislik", "sat": "satis", "merk": "merkezleri", "malz": "malzemeleri",
           "ajan": "ajans"}
_TITLES = frozenset("dr dt op opr prof doc uzm av vet dyt ecz psk fzt fizyoterapist diyetisyen "
                    "psikolog bay bayan medyum hoca".split())
# Words too common to identify a company on their own.
_GENERIC = frozenset("""ozel yeni pazarlama hizmetleri hizmet gida tekstil insaat turizm saglik egitim
bilisim teknoloji teknolojileri medya reklam reklamcilik danismanlik elektronik magazacilik perakende
ithalat ihracat kozmetik otomotiv urunleri urunler grup group holding dijital internet iletisim
yayincilik yayin medikal makine makina taahhut emlak guzellik merkezi salonu klinik klinigi hastanesi
hastane poliklinik poliklinigi vakfi dernegi universitesi okullari koleji dis ic isletmeciligi
isletmeleri isletme mamulleri dayanikli tuketim mallari turk turkiye dagitim toptan satis agiz sagligi
merkezleri eczanesi otel otelcilik yatirim yatirimlari muhendislik lojistik organizasyon kripto varlik
alim satim platformu uluslararasi sistemleri""".split())
_WEAK = frozenset("ozel yeni grup group turk turkiye".split())  # no help telling companies apart
_BUSINESS = re.compile(
    r"a\.\s?s|(?<![a-z])(?:as|anonim|ltd|limited|sti|sirketi|sanayi|san|ticaret|tic|inc|gmbh|merkezi|"
    r"salonu|klinik|klinigi|poliklinik|poliklinigi|eczanesi|eczane|otel|turizm|market|magaza[a-z]*|"
    r"ajans|medya|hizmetleri|grup|group|company|bankasi|dernegi|vakfi|universitesi|hastanesi)(?![a-z])")

# Curated owner/brand groups: subsidiaries, trade names and rebrands that a
# string key can't connect. Patterns run on one folded name part at a time.
# `^` patterns also skip parentheticals, so a seller that mentions a
# marketplace is not merged with it. This list is not exhaustive.
BRAND_GROUPS = {name: re.compile(pattern) for name, pattern in {
    "a101": r"\b(?:yeni magazacilik|a ?101)\b",
    "amazon": r"^amazon (?:turkey|perakende|eu|com)\b",
    "arcelik": r"^(?:arcelik|beko|grundig)\b",
    "akbank": r"\bakbank\b",
    "arabam": r"^arabam\b",
    "ak_gida": r"\b(?:ak gida|lactalis)\b",
    "bim": r"\bbim birlesik\b",
    "bosch": r"\b(?:bosch|bsh)\b",
    "boyner": r"\b(?:boyner|morhipo)\b",
    "carrefour": r"\bcarrefour(?:sa)?\b",
    "ciceksepeti": r"^cicek ?sepeti",
    "coca_cola": r"\bcoca ?cola\b",
    "colgate": r"\bcolgate\b",
    "deha_madame_coco": r"\b(?:deha magazacilik|madame coco)\b",
    "denizbank": r"\bdenizbank\b",
    "digiturk_bein": r"\b(?:krea icerik|digiturk|bein)\b",
    "dogus_n11": r"^(?:n11|dogus planet)\b",
    "doganlar_dogtas": r"\b(?:doganlar mobilya|dogtas)\b",
    "efes": r"\b(?:efes pazarlama|anadolu efes)\b",
    "ehm_english_home": r"\b(?:ehm magazacilik|english home)\b",
    "enpara": r"\benpara\b",
    "enuygun": r"\b(?:enuygun|wingie)\b",
    "eti": r"^eti (?:gida|makine|pazarlama)\b",
    "ets": r"\b(?:ets ersoy|etstur|ets tur)\b",
    "flo": r"\b(?:flo magazacilik|ziylan)\b",
    "garanti": r"\bgaranti (?:bankasi|bbva|odeme|dijital|emeklilik)\b",
    "getir": r"^getir\b",
    "google": r"^google (?:reklamcilik|rek|ireland|llc|inc)\b",
    "gratis": r"^gratis\b",
    "gsk_haleon": r"\b(?:haleon|glaxosmithkline tuketici|gsk tuketici)\b",
    "halkbank": r"\bhalk ?bank",
    "hayat_kimya": r"\bhayat kimya\b",
    "hepsiburada": r"^(?:d ?market|hepsiburada)\b",
    "ihlas": r"\bihlas (?:pazarlama|haber|ev|yayin|gazetecilik)",
    "istikbal_boydak": r"\b(?:istikbal|bellona|mondi mobilya|boydak)\b",
    "iyzico": r"\b(?:iyzi odeme|iyzico)\b",
    "jnj": r"\b(?:jntl|johnson (?:and )?johnson)\b",
    "jolly": r"\b(?:jolly tur|club jolly)",
    "karaca": r"\bkaraca (?:zuccaciye|home)\b",
    "koctas": r"\bkoctas\b",
    "lc_waikiki": r"\b(?:lc ?waikiki|lcw)\b",
    "loreal": r"\bl ?oreal\b",
    "mavi": r"\bmavi giyim\b",
    "mcdonalds": r"\b(?:anadolu restoran|mc ?donald)",
    "media_markt": r"\bmedia ?markt\b",
    "migros": r"\b(?:migros|macro ?center|tansas)\b",
    "nestle": r"\bnestle\b",
    "obilet": r"\bobilet\b",
    "otokoc": r"\botokoc\b",
    "pegasus": r"^pegasus\b",
    "pepsico": r"\b(?:frito ?lay|pepsi ?co|pepsi cola)",
    "pinar": r"\bpinar (?:sut|entegre|et|su)\b",
    "renault": r"\b(?:mais motorlu|renault)\b",
    "sahibinden": r"^sahibinden\b",
    "sephora": r"\bsephora\b",
    "setur": r"^setur\b",
    "shell": r"\bshell\b",
    "sok": r"\bsok marketler\b",
    "tab_gida": r"\b(?:tab gida|burger king|popeyes|usta donerci)\b",
    "tatilbudur": r"\btatil ?budur\b",
    "temu": r"\b(?:whaleco|temu)\b",
    "tofas_fiat": r"\b(?:tofas|fiat)\b",
    "trendyol_dsm": r"^(?:dsm (?:grup|danismanlik)|trendyol)\b",
    "turk_telekom": r"\b(?:turk telekom[a-z]*|ttnet|tt mobil|avea|tivibu)\b",
    "turkcell": r"\b(?:turkcell|super ?online|paycell|lifecell (?:dijital|muzik|tv|ventures))\b",
    "turknet": r"\bturk ?net\b",
    "turksat": r"\bturksat\b",
    "ulker": r"\b(?:ulker (?:biskuvi|cikolata|gida|sut)|yildiz holding|pladis)\b",
    "unilever": r"\bunilever\b",
    "vodafone": r"\bvodafone\b",
    "watsons": r"\bwatsons?\b",
    "yatas": r"\b(?:yatas|enza home)\b",
    "yenibiris": r"\byenibiris\b",
    # Same brand word on both sides of the split, checked by hand in this audit.
    "abdulkadir_ozcan": r"\babdulkadir ozcan\b",
    "avva": r"^avva\b",
    "esteworld": r"\besteworld\b",
    "evdiz": r"\bevdiz\b",
    "galatasaray": r"^galatasaray (?:magazacilik|sportif)\b",
    "glohe": r"\bglohe\b",
    "gurgencler": r"\bgurgencler\b",
    "hakmar": r"^hakmar\b",
    "hospitadent": r"\bhospitadent\b",
    "lilium_salon": r"\blilium(?: vip)? guzellik\b",
    "luqqa": r"\bluqqa\b",
    "madrid_coffee": r"\bmadrid coffee\b",
    "mynet": r"^mynet\b",
    "penti": r"^penti\b",
    "rana_salon": r"\brana guzellik\b",
    "remax": r"\bremax\b",
    "sektor_kimya": r"\bsektor kimya\b",
    "taspinar": r"\btaspinar (?:magazacilik|hali)\b",
    "turkuvaz": r"^turkuvaz\b",
    "turyap": r"\bturyap\b",
    "zeos": r"\bzeos\b",
}.items()}

# Hosts many unrelated advertisers appear on. Sharing one proves nothing.
# Matched on the first label, so every country ending counts.
PLATFORMS = frozenset("""instagram facebook twitter x youtube tiktok google linkedin whatsapp pinterest
snapchat twitch kick apple telegram trendyol hepsiburada n11 sahibinden gittigidiyor amazon ciceksepeti
pazarama pttavm epttavm idefix letgo dolap modanisa morhipo koctas booking otelz etstur tatilsepeti
tatilbudur jollytur setur trivago tripadvisor hotels airbnb odamax obilet enuygun turna ucuzabilet
biletall cimri akakce armut yemeksepeti getir doktortakvimi doktorsitesi r10
sikayetvar eksisozluk onedio hurriyet sozcu cnnturk mynet haberturk milliyet sabah ensonhaber
internethaber mevzuat ticaret yandex bing ankaraguzellikmerkezleri neredekal tatil heryerdentatil
agoda hotelscombined bookeder otelpuan tatilvitrini kemer-hotels hotel-istanbul balnet valstur hepsiemlak
hurriyetemlak emlakjet grupanya shopier sanalpazar hangikredi vivense""".split())
# Here the subdomain is the advertiser.
BLOG_HOSTS = frozenset("blogspot wordpress wixsite business".split())
# Second-level public suffixes under .tr: the advertiser is the label before.
_TR_SUFFIXES = frozenset("com net org gov edu gen web k12 bel av dr info biz name tel tv pol bbs".split())
_NOT_HANDLES = frozenset("""p reel reels explore stories watch channel user pages groups profile.php
photo.php share hashtag results search shorts instagram facebook twitter tiktok youtube trendyol
hepsiburada yemeksepeti amazon sahibinden reklam isbirligi tanitim kampanya indirim firsat official
turkiye gmail hotmail outlook""".split())
_HANDLES = (
    re.compile(r"(?:instagram|tiktok|twitter|facebook|youtube)\.com/@?([a-z0-9._]{3,40})"),
    re.compile(r"[\"“”'‘’]{1,2}\s*@?([a-z0-9._]{4,40})\s*[\"“”'‘’]{1,2}\s*(?:[a-z]+\s+){0,3}?"
               r"(?:kullanici|hesab|instagram)"),
    re.compile(r"(?<![a-z0-9._@])@([a-z0-9._]{4,40})"),
)


def _clean(name: str) -> str:
    """Folded respondent without glued complaint text, URLs or placeholders."""
    s = fold(name)
    cut = _TAIL.search(s)
    if cut:
        s = s[:cut.start()]
    s = _URL.sub(" ", s)
    where = _LOCATOR.search(_PARENS.sub(lambda m: " " * len(m.group(0)), s))
    if where:
        s = s[:where.start()]
    s = re.sub(r"\s+", " ", s).strip(" ,;:.-–/\"'")
    return "" if s in _PLACEHOLDERS else s


def respondent_names(case: dict) -> list[str]:
    """Names from the respondent field, or glued into the file-number field."""
    out = [_clean(case["respondent"])]
    m = _FILE_NAME.search(fold(case["file_no"]))
    if m:
        out.append(_clean(m.group(1)))
    return list(dict.fromkeys(n for n in out if n))


def decision_names(case: dict) -> list[str]:
    """Advertisers the decision text names ("reklam veren X hakkında")."""
    out = []
    for m in _DECISION_NAME.finditer(fold(case.get("decision", ""))):
        name = re.split(r"\s+(?:ve|ile)\s+mecra|\s+adli\s+(?:firma|sirket|sahis)", m.group(1))[0]
        name = re.sub(r"^(?:konumundaki|olan)\s+", "", name)
        if _LOCATOR.search(name):  # "... adresli internet sitesi", not a name
            continue
        name = _clean(name)
        if name:
            out.append(name)
    return list(dict.fromkeys(out))


def name_tokens(name: str) -> list[str]:
    s = _LEGAL_ABBR.sub(" ", fold(name))
    return [_ABBREV.get(t, t) for t in re.findall(r"[a-z0-9]+", s) if t not in _LEGAL]


def _core(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t not in _GENERIC and t not in _TITLES]


def name_keys(name: str) -> dict:
    """Comparable forms of one respondent name.

    keys    ("name", first three words), ("core", distinctive words), ("person", ...)
    joined  several distinctive words run together: "Aksu Vital" -> "aksuvital..."
    solo    a name with one distinctive word: "Fritolay"
    trade   the distinctive words of a parenthetical trade name
    """
    s = fold(name)
    outer = _PARENS.sub(" ", s)
    tokens = name_tokens(outer) or name_tokens(s)
    core = _core(tokens)
    keys, joined, solo, trade = set(), set(), set(), set()
    if _core(tokens[:3]):
        keys.add(("name", " ".join(tokens[:3])))
    if len(core) >= 2 and len("".join(core)) >= 8:
        keys.add(("core", " ".join(sorted(core))))
        joined.add("".join(core))
    elif len(core) == 1 and len(core[0]) >= 6:
        # One distinctive word: a second, ordinary word has to agree too.
        context = {t for t in tokens if t in _GENERIC and t not in _WEAK}
        keys.update(("core", f"{core[0]} + {t}") for t in context or {""})
        solo.add(core[0])
    inners = re.findall(r"\(([^()]*)\)?", s)
    for inner in inners:
        c = "".join(_core(name_tokens(inner)))
        if len(c) >= 8:
            trade.add(c)
        if _LEGAL_FORM.search(inner) and _core(name_tokens(inner)[:3]):
            keys.add(("name", " ".join(name_tokens(inner)[:3])))  # "Person (Company Ltd.)"
    person_tokens = [t for t in name_tokens(outer) if t not in _TITLES]
    person = (tuple(person_tokens) if not _BUSINESS.search(outer) and 2 <= len(person_tokens) <= 4
              and all(t.isalpha() for t in person_tokens) else None)
    if person:
        keys.add(("person", " ".join(sorted(person))))
    company = (("".join(tokens[:3]), tokens[0])
               if _BUSINESS.search(s) and _core(tokens[:3]) else None)
    brands = set()
    for text, anchored in [(outer, True)] + [(inner, False) for inner in inners]:
        for part in re.split(r"\s+[-–—]\s*|\s*[-–—]\s+|\s*/\s*|[,;]|\s+ile\s+", text):
            flat = " ".join(re.findall(r"[a-z0-9]+", part))
            brands.update(b for b, pattern in BRAND_GROUPS.items()
                          if (anchored or not pattern.pattern.startswith("^")) and pattern.search(flat))
    return {"keys": keys, "joined": joined, "solo": solo, "trade": trade, "person": person,
            "company": company, "brands": brands}


def domains(case: dict) -> set[str]:
    """Registrable domains of the advertiser's own pages (platforms excluded)."""
    texts = [fold(case[k]) for k in ("respondent", "file_no", "ad_description")]
    findings = fold(case["findings"])
    # In findings, only a site the text calls the advertiser's own.
    texts += [m.group(1) for m in re.finditer(
        r"(?:firmaya|sirkete|kurulusa|sahsa) ait\s+([^\s]{4,80})", findings)]
    out = set()
    for text in texts:
        for m in _URL.finditer(text):
            host = re.sub(r"^(?:https?:/+)?(?:www\d?\.)?", "", m.group(0)).split("/")[0].strip(".-")
            labels = host.split(".")
            if len(labels) < 2 or not all(labels):
                continue
            n = 3 if labels[-1] == "tr" and labels[-2] in _TR_SUFFIXES else 2
            if len(labels) < n:
                continue
            domain = ".".join(labels[-n:])
            if labels[-n] in BLOG_HOSTS:
                if len(labels) > n:
                    out.add(".".join(labels[-n - 1:]))
            elif len(labels[-n]) >= 3 and labels[-n] not in PLATFORMS and not domain.endswith(".gov.tr"):
                out.add(domain)
    return out


def handles(case: dict) -> set[str]:
    """Social accounts named as the advertiser's or tagged in the ad."""
    out = set()
    for k in ("respondent", "file_no", "ad_description", "findings"):
        text = fold(case[k])
        for pattern in _HANDLES:
            for m in pattern.finditer(text):
                h = m.group(1).strip("._")
                if len(h) >= 4 and h not in _NOT_HANDLES and not h.endswith((".com", ".com.tr", ".net")):
                    out.add(h)
    return out


def file_numbers(case: dict) -> set[str]:
    s = re.sub(r"\s*/+\s*", "/", case["file_no"])
    return {f"{y}/{int(n)}" for y, n in
            re.findall(r"(?<!\d)((?:19|20)\d\d)/(\d{1,6})(?!\d)", s)}


def features(case: dict, role: str) -> dict:
    """role 'eval' reads the decision only when no respondent name survives."""
    names = respondent_names(case)
    if role == "pool" or not names:
        names = list(dict.fromkeys(names + decision_names(case)))
    parsed = [name_keys(n) for n in names]
    tokens = masked_words(case["findings"])
    body = masked_words(case["ad_description"] + " " + case["findings"])
    return {
        "names": names,
        "repo_key": advertiser_key(case["respondent"]),
        **{k: set().union(*(p[k] for p in parsed)) for k in ("keys", "joined", "solo", "trade")},
        "persons": {p["person"] for p in parsed if p["person"]},
        "companies": {p["company"] for p in parsed if p["company"]},
        "brands": set().union(*(p["brands"] for p in parsed)),
        "domains": domains(case),
        "handles": handles(case),
        "files": file_numbers(case),
        "shingles": shingles(tokens),
        "body": " ".join(body) if len(body) >= EXACT_MIN_WORDS else "",
    }


# --------------------------------------------------- match against calib/test

def _trigrams(s: str) -> set[str]:
    return {s[i:i + 3] for i in range(len(s) - 2)}


class EvalIndex:
    """Everything a training case may not share with calib or test."""

    def __init__(self, cases: list[dict]):
        self.exact = collections.defaultdict(set)   # (signal, value) -> eval case IDs
        self.persons = collections.defaultdict(list)  # surname -> [(tokens, case ID)]
        self.companies = {}                          # squashed name -> (first token, case ID)
        self.grams = collections.defaultdict(set)    # trigram -> squashed names
        self.shingles = {}                           # (case ID, record) -> shingle set
        self.inverted = collections.defaultdict(set)
        for record, c in enumerate(cases):
            f, cid = features(c, "eval"), c["case_id"]
            add = lambda signal, value: self.exact[signal, value].add(cid)
            add("case_id", cid)
            if f["repo_key"]:
                add("repo_key", f["repo_key"])
            for signal, value in f["keys"]:
                add(signal, value)
            for signal in ("joined", "solo", "trade"):
                for value in f[signal]:
                    add(signal, value)
            for signal, field in (("brand", "brands"), ("domain", "domains"),
                                  ("handle", "handles"), ("file_no", "files")):
                for value in f[field]:
                    add(signal, value)
            for p in f["persons"]:
                self.persons[p[-1]].append((frozenset(p), cid))
            for squash, head in f["companies"]:
                self.companies[squash] = min((head, cid), self.companies.get(squash, (head, cid)))
                for g in _trigrams(squash):
                    self.grams[g].add(squash)
            if f["body"]:
                add("same_text", f["body"])
            self.shingles[cid, record] = f["shingles"]
            for s in f["shingles"]:
                self.inverted[s].add((cid, record))

    def match(self, case: dict, f: dict | None = None) -> dict:
        """-> {signal: (eval case ID, shared value)} for every signal that fires."""
        f = f or features(case, "pool")
        hits = {}

        def check(signal, value, key=None):
            ids = self.exact.get((key or signal, value))
            if ids and signal not in hits:
                hits[signal] = (min(ids), value if signal != "same_text" else "")

        check("case_id", case["case_id"])
        if f["repo_key"]:
            check("repo_key", f["repo_key"])
        for signal, value in sorted(f["keys"]):
            check(signal, value)
        # "Aksu Vital" and "Aksuvital": run-together words on either side.
        for mine, theirs in (("joined", "joined"), ("joined", "solo"), ("solo", "joined")):
            for value in sorted(f[mine]):
                check("core", value, key=theirs)
        for value in sorted(f["trade"]):
            for theirs in ("trade", "joined", "solo"):
                check("trade_name", value, key=theirs)
        for value in sorted(f["joined"] | f["solo"]):
            check("trade_name", value, key="trade")
        for signal, field in (("brand", "brands"), ("domain", "domains"),
                              ("handle", "handles"), ("file_no", "files")):
            for value in sorted(f[field]):
                check(signal, value)
        for p in sorted(f["persons"]):
            # Same surname, and every other name of one appears in the other.
            for other, cid in sorted(self.persons.get(p[-1], []), key=lambda x: x[1]):
                if "person" not in hits and min(len(other), len(p)) >= 2 and (
                        other <= set(p) or set(p) <= other):
                    hits["person"] = (cid, " ".join(p))
        for squash, head in sorted(f["companies"]):
            if len(squash) < 10 or "fuzzy" in hits:
                continue
            grams = _trigrams(squash)
            near = collections.Counter(s for g in grams for s in self.grams.get(g, ()))
            for other, shared in sorted(near.items()):
                if other == squash or shared < len(grams) * 0.5:
                    continue
                other_head, cid = self.companies[other]
                if (difflib.SequenceMatcher(None, head, other_head, autojunk=False).ratio() >= 0.85
                        and difflib.SequenceMatcher(None, squash, other, autojunk=False).ratio() >= 0.88):
                    hits["fuzzy"] = (cid, f"{squash}~{other}")
                    break
        if f["body"]:
            check("same_text", f["body"])
        candidates = collections.Counter(
            key for s in f["shingles"] for key in self.inverted.get(s, ()))
        best = None
        for key, shared in candidates.items():
            other = self.shingles[key]
            jac = shared / (len(f["shingles"]) + len(other) - shared)
            cont = shared / min(len(f["shingles"]), len(other))
            if jac >= NEAR_JACCARD or (cont >= NEAR_CONTAINMENT and shared >= NEAR_MIN_SHARED):
                score = (max(jac, cont), key)
                if best is None or score > best:
                    best = score
        if best:
            hits["near_text"] = (best[1][0], f"{best[0]:.2f}")
        return hits


def main_signal(hits: dict) -> str:
    return next(s for s in SIGNALS if s in hits)


# ------------------------------------------------------------- training pool

def clean_file_no(file_no: str) -> str:
    s = re.sub(r"\s*/+\s*", "/", file_no).strip(" :.")
    m = re.match(r"(?:D-)?\d{4,6}/\d{1,6}(?:-(?:\d{1,3}|[IVX]{1,4}))?", s)
    if m:
        return m.group(0)
    first = s.split()[0] if s.split() else ""
    return re.sub(r"[^0-9A-Za-z/\-]+", "", first) or "unknown"


def prepare_old_cases(old_cases: list[dict]) -> list[dict]:
    """In-range meetings with clean case IDs and corrected bulletin dates.

    The parser sometimes leaves a respondent name or URL inside `file_no`, which
    then ends up in `case_id`. Only the ID is cleaned; every other field stays.
    """
    out = []
    for c in old_cases:
        if not OLD_MEETINGS[0] <= c["meeting"] <= OLD_MEETINGS[1]:
            continue
        c = dict(c)
        c["case_id"] = f"rk{c['meeting']}-{clean_file_no(c['file_no']).replace('/', '-')}"
        wrong, right = DATE_CORRECTIONS.get(c["meeting"], (None, None))
        if wrong and c["meeting_date"] == wrong:
            c["meeting_date"] = right
        out.append(c)
    return out


def decision_ids(cases: list[dict]) -> list[str]:
    """The per-decision IDs `build_examples` assigns, in case order."""
    seen = collections.Counter()
    out = []
    for c in cases:
        seen[c["case_id"]] += 1
        n = seen[c["case_id"]]
        out.append(c["case_id"] if n == 1 else f"{c['case_id']}#{n}")
    return out


def row_decision(row: dict) -> str:
    return row["id"].rsplit(":", 1)[0]


class _Union:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _identity(f: dict) -> set:
    """Keys strong enough to say two pool cases have the same advertiser."""
    return ({k for k in f["keys"]} | {("brand", b) for b in f["brands"]})


def redecision_clusters(pool: dict, feats: dict) -> list[list[str]]:
    """Cases that are one matter decided more than once, in different meetings.

    A file number alone is not enough: the old bulletins reuse numbers for
    unrelated files, so the findings must overlap too. A second pass links the
    same advertiser's near-identical findings under different numbers.
    """
    union = _Union()
    by_file = collections.defaultdict(list)
    by_advertiser = collections.defaultdict(list)
    for did, c in pool.items():
        for number in sorted(feats[did]["files"]):
            by_file[number].append(did)
        for key in sorted(_identity(feats[did])):
            by_advertiser[key].append(did)

    def pairs(group):
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if pool[a]["meeting"] != pool[b]["meeting"]:
                    yield a, b

    for group in by_file.values():
        for a, b in pairs(group):
            cont = overlap(feats[a]["shingles"], feats[b]["shingles"])[1]
            same = _identity(feats[a]) & _identity(feats[b])
            if cont >= SAME_FILE_CONTAINMENT or (same and cont >= SAME_FILE_SAME_ADVERTISER_CONTAINMENT):
                union.join(a, b)
    raw = {}
    for group in by_advertiser.values():
        for a, b in pairs(group):
            for did in (a, b):
                if did not in raw:  # numbers kept: another price or date is another ad
                    raw[did] = shingles(words(pool[did]["findings"]))
            if overlap(raw[a], raw[b])[0] >= CROSS_FILE_JACCARD:
                union.join(a, b)
    clusters = collections.defaultdict(list)
    for did in pool:
        if did in union.parent:
            clusters[union.find(did)].append(did)
    return [v for v in clusters.values() if len(v) > 1]


def _clip(s: str, n: int) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0]


def model_input(row: dict) -> str:
    """What the model can tell two rows of one rule apart by (the prompt clips)."""
    return " ".join(words(_clip(row["ad_description"], 600) + " " + _clip(row["ad_text"], AD_CHAR_LIMIT)))


def dedupe_rows(rows: list[dict]) -> tuple[list[dict], list[tuple[dict, str]]]:
    """One row per (rule, model input). Contradictory labels remove every copy."""
    groups = collections.defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["rule"], model_input(r)].append(i)
    drop = {}
    for members in groups.values():
        if len(members) == 1:
            continue
        if len({rows[i]["label"] for i in members}) > 1:
            drop.update({i: "conflicting_input" for i in members})
        else:
            keep = max(members, key=lambda i: (rows[i]["meeting"], i))
            drop.update({i: "duplicate_input" for i in members if i != keep})
    return ([r for i, r in enumerate(rows) if i not in drop],
            [(rows[i], drop[i]) for i in sorted(drop)])


def advertiser_groups(pool: dict, feats: dict, ids: list[str]) -> dict[str, str]:
    """One `group` per connected advertiser, so a dev holdout can't split one."""
    union = _Union()
    for did in ids:
        node = ("case", did)
        union.find(node)
        for key in sorted(_identity(feats[did]) | {("domain", d) for d in feats[did]["domains"]}):
            union.join(node, key)
    members = collections.defaultdict(list)
    for did in ids:
        members[union.find(("case", did))].append(did)
    out = {}
    for group in members.values():
        names = collections.Counter(
            v for did in group for signal, v in feats[did]["keys"] if signal == "name")
        label = (min(names.items(), key=lambda kv: (-kv[1], kv[0]))[0] if names
                 else min(pool[did]["case_id"] for did in group))
        # Two components can share a most-common name; keep their labels apart.
        out.update({did: label for did in group})
    seen = collections.defaultdict(set)
    for did in ids:
        seen[out[did]].add(union.find(("case", did)))
    for label, roots in seen.items():
        if len(roots) > 1:
            order = sorted(roots, key=lambda r: min(members[r]))
            for n, root in enumerate(order[1:], 2):
                out.update({did: f"{label} ~{n}" for did in members[root]})
    return out


# ---------------------------------------------------------------------- build

def build_candidate(old_cases: list[dict], current_cases: list[dict],
                    base_train: list[dict]) -> dict:
    """Old meetings plus the released train rows, filtered against calib/test.

    Returns the candidate rows in meeting order, one record per excluded case or
    row, and summary counts. Calib and test are inputs only: nothing here
    rewrites them.
    """
    old = prepare_old_cases(old_cases)
    eval_cases = [c for c in current_cases if c["meeting"] >= EVAL_FIRST_MEETING]
    index = EvalIndex(eval_cases)

    old_ids = decision_ids(old)
    current_ids = decision_ids(current_cases)
    if set(old_ids) & set(current_ids):
        raise ValueError("Old and current decision IDs collide")
    cases = dict(zip(old_ids + current_ids, old + current_cases))

    old_rows = [r for r in build_examples(old + current_cases) if r["meeting"] <= OLD_MEETINGS[1]]
    old_with_rows = {row_decision(r) for r in old_rows}
    base_ids = {row_decision(r) for r in base_train}
    missing = base_ids - set(current_ids)
    if missing:
        raise ValueError(f"Train rows without a source case: {sorted(missing)[:3]}")
    if any(cases[d]["meeting"] >= EVAL_FIRST_MEETING for d in base_ids):
        raise ValueError("The base train split contains a calib/test meeting")

    # Every old case with text, including those the repo key already removed, and
    # every released train case. build_examples only emits rows for the former
    # when the label is usable.
    pool = {d: c for d, c in zip(old_ids, old) if c["findings"]}
    pool.update({d: cases[d] for d in current_ids if d in base_ids})
    feats = {d: features(c, "pool") for d, c in pool.items()}
    leaks = {d: index.match(c, feats[d]) for d, c in pool.items()}

    clusters = redecision_clusters(pool, feats)
    for cluster in clusters:  # one matter: if any decision leaks, all of it does
        flagged = sorted(d for d in cluster if leaks[d])
        if flagged:
            evidence = leaks[flagged[0]][main_signal(leaks[flagged[0]])][0]
            for d in cluster:
                if not leaks[d]:
                    leaks[d] = {"linked_redecision": (evidence, pool[flagged[0]]["case_id"])}

    removed = {}  # decision ID -> (reason, eval case ID, detail)
    for d, hits in leaks.items():
        if hits:
            signal = main_signal(hits)
            removed[d] = ("leak:" + signal, hits[signal][0], hits[signal][1])
    for d, c in pool.items():
        f = feats[d]
        if d not in removed and not (f["names"] or f["domains"] or f["handles"]):
            removed[d] = ("unverifiable_advertiser", "", "")

    has_rows = {d for d in pool if d in old_with_rows or d in base_ids}
    records = {}
    for d in pool:
        if d in removed or d not in has_rows:
            continue
        c = pool[d]
        key = (c["meeting"], clean_file_no(c["file_no"]), fold(c["respondent"]),
               fold(c["findings"]), fold(c["decision"]))
        if key in records:
            removed[d] = ("duplicate_record", "", pool[records[key]]["case_id"])
        else:
            records[key] = d
    for cluster in clusters:
        live = [d for d in cluster if d not in removed and d in has_rows]
        if not live:
            continue
        latest = max(pool[d]["meeting"] for d in live)
        keep = min((d for d in live if pool[d]["meeting"] == latest), key=lambda d: pool[d]["case_id"])
        for d in live:
            if pool[d]["meeting"] < latest:
                removed[d] = ("superseded_decision", "", pool[keep]["case_id"])

    rows = [r for r in old_rows if row_decision(r) not in removed]
    rows += [r for r in base_train if row_decision(r) not in removed]
    rows, dropped_rows = dedupe_rows(rows)
    ids = list(dict.fromkeys(row_decision(r) for r in rows))
    groups = advertiser_groups(pool, feats, ids)
    rows = [dict(r, group=groups[row_decision(r)]) for r in rows]

    exclusions = []
    for d in pool:
        if d in removed and (d in has_rows or d in old_ids):
            reason, evidence, detail = removed[d]
            exclusions.append({
                "decision_id": d, "meeting": pool[d]["meeting"],
                "source": "old" if pool[d]["meeting"] <= OLD_MEETINGS[1] else "base_train",
                "reason": reason, "eval_case_id": evidence, "detail": detail,
                "signals": sorted(leaks[d]),
            })
    for r, reason in dropped_rows:
        exclusions.append({
            "decision_id": row_decision(r), "meeting": r["meeting"],
            "source": "old" if r["meeting"] <= OLD_MEETINGS[1] else "base_train",
            "reason": reason, "rule": r["rule"], "eval_case_id": "", "detail": "", "signals": [],
        })

    stats = _stats(old_cases, old, pool, leaks, removed, old_rows, base_train, rows, dropped_rows)
    stats["calib_vs_test"] = eval_overlap(current_cases)
    stats["input_audit"] = audit_inputs(old_cases, current_cases, pool, feats, clusters)
    return {"rows": rows, "exclusions": exclusions, "stats": stats}


def audit_inputs(old_cases, current_cases, pool, feats, clusters) -> dict:
    """Defects in the inputs, counted before any filtering."""
    in_range = [c for c in old_cases if OLD_MEETINGS[0] <= c["meeting"] <= OLD_MEETINGS[1]]
    parts = {"old": in_range, "current": current_cases}
    out = {}

    for name, cases in parts.items():
        by_id = collections.defaultdict(list)
        for c in cases:
            by_id[c["case_id"]].append(c)
        repeated = [v for v in by_id.values() if len(v) > 1]
        out[f"{name}_duplicate_case_ids"] = {
            "ids": len(repeated), "extra_records": sum(len(v) - 1 for v in repeated),
            "exact_copies": sum(len(v) - len({(c["respondent"], c["findings"], c["decision"]) for c in v})
                                for v in repeated)}
        out[f"{name}_names"] = {
            "empty_respondent": sum(not c["respondent"].strip() for c in cases),
            "complaint_text_in_respondent": sum(bool(_TAIL.search(fold(c["respondent"]))) for c in cases),
            "name_or_url_in_file_no": sum(bool(_TAIL.search(fold(c["file_no"]))) for c in cases),
            # URL, handle or "Belirsiz" only: matched by account or site, if at all.
            "no_name_recoverable": sum(not (respondent_names(c) or decision_names(c)) for c in cases)}
        out[f"{name}_names"]["no_name_site_or_account"] = sum(
            not (respondent_names(c) or decision_names(c) or domains(c) or handles(c)) for c in cases)

    # A file number used in more than one meeting, among cases that could train.
    cluster_of = {d: n for n, cluster in enumerate(clusters) for d in cluster}
    numbers = collections.defaultdict(list)
    for d in pool:
        for number in feats[d]["files"]:
            numbers[number].append(d)
    reused = {n: v for n, v in numbers.items() if len({pool[d]["meeting"] for d in v}) > 1}
    linked = {}
    for n, v in reused.items():
        groups = collections.defaultdict(list)
        for d in v:
            if d in cluster_of:
                groups[cluster_of[d]].append(d)
        linked[n] = [g for g in groups.values() if len({pool[d]["meeting"] for d in g}) > 1]

    def conflicted(ids, rule):
        return len({rule_label(pool[d], rule) for d in ids} - {None}) > 1

    eval_numbers = set().union(*(file_numbers(c) for c in current_cases
                                 if c["meeting"] >= EVAL_FIRST_MEETING))
    out["file_numbers"] = {
        "reused_across_meetings": len(reused),
        "with_a_linked_redecision": sum(bool(g) for g in linked.values()),
        "unrelated_cases_only": sum(not g for g in linked.values()),
        "verdict_conflict_any": sum(conflicted(v, "genel") for v in reused.values()),
        "verdict_conflict_within_redecision": sum(
            any(conflicted(g, "genel") for g in linked[n]) for n in reused),
        "rule_conflicts_within_redecision": {
            rule: sum(any(conflicted(g, rule) for g in linked[n]) for n in reused) for rule in RULES},
        "training_numbers_also_in_calib_or_test": len(set(numbers) & eval_numbers),
    }

    corrected = {m: right for m, (_, right) in DATE_CORRECTIONS.items()}
    meeting_dates = {}
    for c in in_range + current_cases:
        meeting_dates[c["meeting"]] = c["meeting_date"]
    ordered = sorted(meeting_dates)
    out["dates"] = {
        "meetings_out_of_order": [
            {"meeting": m, "date": meeting_dates[m], "previous": meeting_dates[p],
             "corrected_to": corrected.get(m)}
            for p, m in zip(ordered, ordered[1:]) if meeting_dates[m] <= meeting_dates[p]]}
    for name, cases in parts.items():
        dated = [(c, corrected.get(c["meeting"], c["meeting_date"])) for c in cases]
        out["dates"][f"{name}_ad_date_after_meeting"] = sum(
            bool(c["ad_date"]) and c["ad_date"] > day for c, day in dated)
        out["dates"][f"{name}_ad_date_impossible"] = sorted(
            {c["ad_date"] for c, _ in dated if c["ad_date"] and not "2000" <= c["ad_date"][:4] <= "2027"})
        out["dates"][f"{name}_file_year_after_meeting"] = sum(
            any(int(n[:4]) > int(day[:4]) for n in file_numbers(c)) for c, day in dated)
        out["dates"][f"{name}_file_no_without_year"] = sum(not file_numbers(c) for c, _ in dated)

    penalty = re.compile(r"(?:durdurma|idari para) ceza")
    out["findings_cite_an_earlier_penalty"] = {
        "old": sum(bool(penalty.search(fold(c["findings"]))) for c in in_range),
        **{s: sum(bool(penalty.search(fold(c["findings"]))) for c in current_cases
                  if split_of(c["meeting"]) == s) for s in SPLITS}}
    return out


def eval_overlap(current_cases: list[dict]) -> dict:
    """Calib cases that share a signal with test. Reported only: both are frozen."""
    calib = [c for c in current_cases
             if split_of(c["meeting"]) == "calib" and c["findings"]]
    index = EvalIndex([c for c in current_cases if split_of(c["meeting"]) == "test"])
    # build_examples already drops calib cases whose repo key is in test.
    hits = [index.match(c, features(c, "eval")) for c in calib]
    hits = [h for h in hits if "repo_key" not in h]
    return {"calib_cases_checked": len(hits),
            "calib_cases_matching_test": sum(bool(h) for h in hits),
            "by_signal": {s: sum(s in h for h in hits) for s in SIGNALS if any(s in h for h in hits)}}


def class_counts(rows: list[dict]) -> dict:
    """Per rule: the rarer class, as rows, distinct cases and distinct advertisers."""
    out = {}
    for rule in RULES:
        sub = [r for r in rows if r["rule"] == rule]
        n = collections.Counter(r["label"] for r in sub)
        rare = 0 if rule == "genel" else 1
        picked = [r for r in sub if r["label"] == rare]
        out[rule] = {"rare_label": rare, "rows": len(picked),
                     "unique_cases": len({r["case_id"] for r in picked}),
                     "unique_inputs": len({model_input(r) for r in picked}),
                     "unique_advertisers": len({r["group"] for r in picked}),
                     "other_label_rows": len(sub) - len(picked), "positive": n[1], "negative": n[0]}
    return out


def _stats(old_all, old, pool, leaks, removed, old_rows, base_train, rows, dropped_rows) -> dict:
    count = collections.Counter
    source = lambda d: "old" if pool[d]["meeting"] <= OLD_MEETINGS[1] else "base_train"
    out = {
        "old_input_cases": len(old_all),
        "old_cases_in_meeting_range": len(old),
        "old_cases_with_findings": sum(1 for d in pool if source(d) == "old"),
        "base_train_cases": sum(1 for d in pool if source(d) == "base_train"),
        "base_train_rows": len(base_train),
        "old_rows_after_repo_key_only": len(old_rows),
        "candidate_rows": len(rows),
        "candidate_rows_by_source": dict(count(
            "old" if r["meeting"] <= OLD_MEETINGS[1] else "base_train" for r in rows)),
        "candidate_cases": len({r["case_id"] for r in rows}),
        "candidate_advertiser_groups": len({r["group"] for r in rows}),
        "dropped_rows": dict(count(reason for _, reason in dropped_rows)),
    }
    for name in ("old", "base_train"):
        ids = [d for d in pool if source(d) == name]
        flagged = [d for d in ids if leaks[d]]
        out[f"{name}_cases_removed"] = dict(sorted(count(
            removed[d][0] for d in ids if d in removed).items()))
        out[f"{name}_leaking_cases"] = len(flagged)
        out[f"{name}_leaking_cases_by_signal"] = {
            s: sum(s in leaks[d] for d in flagged) for s in SIGNALS if any(s in leaks[d] for d in flagged)}
        out[f"{name}_leaking_beyond_repo_key"] = sum("repo_key" not in leaks[d] for d in flagged)
    leaking = {d for d in pool if leaks[d] and source(d) == "base_train"}
    out["base_train_leaking_rows"] = sum(row_decision(r) in leaking for r in base_train)
    out["rare_class"] = {
        "base_train_released": class_counts(base_train),
        "candidate_old_part": class_counts([r for r in rows if r["meeting"] <= OLD_MEETINGS[1]]),
        "candidate_base_part": class_counts([r for r in rows if r["meeting"] > OLD_MEETINGS[1]]),
        "candidate_total": class_counts(rows),
    }
    return out
