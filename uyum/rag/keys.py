"""A stricter advertiser key than uyum.dataset.advertiser_key (MET-45 leak audit, MET-46 part 7).

advertiser_key misses "A. Ş." with a space, abbreviations such as "Hizm." and trade names in brackets,
so the same advertiser can sit in train and test. The retrieval index drops every decision whose advertiser
shares this key with the ad being checked.
"""
from __future__ import annotations

import re

# Legal-form and generic trade words.
LEGAL = {"a", "ş", "aş", "as", "ltd", "şti", "sti", "anonim", "limited", "şirketi", "sirketi", "sanayi", "ticaret",
         "ve", "san", "tic", "ith", "ihr", "ithalat", "ihracat", "pazarlama", "hizmetleri", "hizm", "turizm", "tekstil",
         "mağazacılık", "gıda", "inşaat", "otomotiv", "elektronik", "bilişim", "teknoloji", "iç", "dış", "ins", "co",
         "inc", "llc", "gmbh"}
COMPANY = re.compile(r"a\.?\s?ş|ltd|şirket|ticaret|sanayi|limited")


def strict_key(name: str) -> str:
    s = re.sub(r"\(.*?\)", " ", (name or "").lower())
    toks = [t for t in re.sub(r"[^a-z0-9çğıöşü]+", " ", s).split() if t not in LEGAL and len(t) > 1]
    return " ".join(toks[:2])


def is_company(name: str) -> bool:
    """Only company names are matched: two people called 'Ayşe Yılmaz' are not one advertiser."""
    return bool(COMPANY.search((name or "").lower()))


def shared(name_a: str, name_b: str) -> bool:
    ka, kb = strict_key(name_a), strict_key(name_b)
    return bool(ka) and ka == kb and is_company(name_a) and is_company(name_b)
