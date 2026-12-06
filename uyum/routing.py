"""Which rule families apply to an ad, decided from cheap cues before any model call.

A rule is skipped only when we can show it has nothing to look at. The cues err on the
side of applying. If the writing in an image is unknown (no OCR text was sent), no rule
is skipped for lack of a cue.

The cues are word lists, so a claim phrased some other way is missed. Have them checked
against labelled real ads.
"""

from __future__ import annotations

import re

from . import discount as D

_PRICE_CUES = re.compile(r"indirim|kampanya|fırsat|fiyat|ucuz|bedava|ücretsiz|hediye|taksit|peşin|"
                         r"al\s+\d+\s+öde|yarı\s*fiyat|sepette|outlet|sale\b|\btl\b|₺")
_CLAIM_CUES = re.compile(r"\ben\s+\w+|(?<!\.\.\. )(?<!… )\bdaha\s+\w+|numara|#\s*1\b|\bno\.?\s*1\b|lider|\btek\b|\bilk\b|"
                         r"%\s*100|yüzde\s*yüz|klinik|kanıtl|test\s+edil|onaylı|garanti|doktor|uzman|"
                         r"dermatolo|tavsiye|doğal|organik|mucize|kesin|rakipsiz|eşsiz|benzersiz")
_FOOTNOTE_CUES = re.compile(r"\*|koşul|şartl|geçerli|detaylı\s+bilgi|ayrıntılı\s+bilgi|sınırlı")


def skip_reason(rule: str, written: str, complete: bool, image: bool,
                sponsorship_confirmed: bool | None, has_record: bool, has_form: bool) -> str | None:
    """Why `rule` does not apply, or None if it does.

    `written` is all the text we have from the ad; `complete` says whether that is all
    the writing the ad shows.
    """
    t = D._lower(written)
    if has_record:
        return None
    if rule == "ortulu_reklam" and sponsorship_confirmed is False:
        return "Ticari ilişki olmadığı bildirildi."
    if rule == "sunum" and not image and not _FOOTNOTE_CUES.search(t):
        return "Görsel yok; metinde dipnot ya da koşul ifadesi bulunamadı."
    if not complete:
        return None
    if rule == "indirim_fiyat" and not (has_form or _PRICE_CUES.search(t) or D.percents(t) or D.money(t)):
        return "Reklam yazılarında fiyat ya da indirim ifadesi bulunamadı."
    if rule == "ispat" and not _CLAIM_CUES.search(t):
        return "Reklam yazılarında kanıt gerektiren bir iddia ifadesi bulunamadı."
    return None
