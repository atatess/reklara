"""A corrected caption for a "fix" verdict (MET-20), built from templates.

Templates are safer than generated text: the seller sees exactly which pieces we added, and the
wording is fixed in advance. Two rule families have one:

* discount (`indirim_fiyat`): adds only what the Article 14 checks found missing, in one line,
  e.g. "İndirimden önceki fiyat: 400 TL · Kampanya: 5–12 Aralık · Kokulu mumlar hariç".
* influencer disclosure (`ortulu_reklam`): puts "#reklam @markaadı" in front of the caption.

`discount_fix` re-checks the corrected caption with the same Article 14 checks and returns the
result, so the seller can see that it passes. The disclosure re-check needs the model, so
`uyum.serve.Checker` does it.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace

from . import discount as D

MONTHS_TR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
             "Eylül", "Ekim", "Kasım", "Aralık")
DEFAULT_BRAND = "@markaadı"
# The checks a template can repair. Anything else (dates in the wrong order, "%70'e varan")
# needs the seller's decision, so no caption is offered.
FIXABLE = {"price_before_stated", "dates_stated", "stock_quantity_stated", "reference_price",
           "percent_not_overstated", "exclusions_disclosed"}
_PERCENT = re.compile(D._PERCENT.pattern, re.IGNORECASE)


def _price(x: float) -> str:
    """400 -> '400', 1250.5 -> '1.250,50' (the way the checks read prices)."""
    if float(x).is_integer():
        return f"{int(x):,}".replace(",", ".")
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _date_range(start, end) -> str:
    """5 Dec - 12 Dec 2026 -> '5–12 Aralık'; across months '28 Kasım – 5 Aralık'."""
    if start.year != end.year:
        return f"{start.day} {MONTHS_TR[start.month - 1]} {start.year} – {end.day} {MONTHS_TR[end.month - 1]} {end.year}"
    if start.month != end.month:
        return f"{start.day} {MONTHS_TR[start.month - 1]} – {end.day} {MONTHS_TR[end.month - 1]}"
    return f"{start.day}–{end.day} {MONTHS_TR[end.month - 1]}"


def _capitalize(s: str) -> str:
    return (s[:1].replace("i", "İ").replace("ı", "I").upper() + s[1:]) if s else s


def discount_fix(text: str, form: D.DiscountForm | dict) -> dict | None:
    """The corrected caption for a discount ad, or None when no template can fix it.

    None means the campaign form is incomplete (ask the seller first, the report lists what is
    missing), the ad is not a discount ad, or a failed check needs the seller's decision.
    """
    form = D.DiscountForm.from_dict(form) if isinstance(form, dict) else form
    # `_PERCENT` backtracks over a long run of white space for seconds (see `D._lower`). Collapse
    # only runs of 8 or more, so single line breaks and the visible text stay as written.
    text = re.sub(r"\s{8,}", "\n\n", text)
    report = D.check(text, form)
    if not report["applies"] or report["missing"]:
        return None
    changes = []

    # 14(3): the price before the discount is the lowest price of the last 10 days on this channel.
    failed = {c["id"] for c in report["checks"] if c["ok"] is False}
    if "reference_price" in failed:
        changes.append(f"İndirim öncesi fiyat {_price(form.price_before)} TL yerine son 10 günün en "
                       f"düşük fiyatı olan {_price(form.lowest_price_10d)} TL yazıldı.")
        form = replace(form, price_before=form.lowest_price_10d)

    # 14(2): never promise more than the real discount (rounded down).
    actual = form.actual_percent()
    caption = text
    if actual is not None:
        rate = math.floor(actual)

        def lower(m: re.Match) -> str:
            claimed = float((m.group(1) or m.group(2) or m.group(3)).replace(",", "."))
            return f"%{rate}" if claimed > actual + 0.5 else m.group(0)

        caption = _PERCENT.sub(lower, text)
        if caption != text:
            changes.append(f"İndirim oranı gerçek indirime göre %{rate} olarak düzeltildi.")

    report = D.check(caption, form)
    failed = {c["id"] for c in report["checks"] if c["ok"] is False}
    if failed - FIXABLE:
        return None
    parts = []
    if "price_before_stated" in failed:
        parts.append(f"İndirimden önceki fiyat: {_price(form.price_before)} TL")
        changes.append("İndirimden önceki fiyat eklendi.")
    if "dates_stated" in failed:
        parts.append(f"Kampanya: {_date_range(form.start_date, form.end_date)}")
        changes.append("Kampanya tarihleri eklendi.")
    if "stock_quantity_stated" in failed:
        parts.append(f"Stok: {form.stock_quantity} adet")
        changes.append("Stok miktarı eklendi.")
    if "exclusions_disclosed" in failed:
        parts.append(f"{_capitalize(', '.join(form.excluded))} hariç")
        changes.append("Kapsam dışı ürünler eklendi.")
    if parts:
        caption = caption.rstrip() + "\n" + " · ".join(parts)
    if caption == text:
        return None  # nothing a template can change

    recheck = D.check(caption, form)
    return {"caption": caption, "changes": changes,
            "recheck": {"decision": recheck["decision"], "passes": recheck["decision"] == "publish",
                        "failed": [c["message"] for c in recheck["checks"] if c["ok"] is False]}}


def disclosure_fix(text: str, brand: str = "") -> dict | None:
    """'#reklam @marka' in front of the caption. None if the caption already starts with it."""
    handle = brand.strip() or DEFAULT_BRAND
    handle = handle if handle.startswith("@") else "@" + handle
    if re.search(r"#\s*(?:reklam|işbirliği)\b", text, re.IGNORECASE):
        return None
    tagged = re.search(r"(?<![\w.])" + re.escape(handle) + r"(?![\w]|\.[\w])", text, re.IGNORECASE)
    tag = "#reklam" if tagged else f"#reklam {handle}"
    return {"caption": f"{tag}\n{text.strip()}".strip(),
            "changes": [f"Başa \"{tag}\" etiketi eklendi."]}
