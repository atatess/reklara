"""Discount ads under Article 14 (as amended 1 July 2026), checked without the model.

The seller fills a short form (prices, dates, stock, exclusions) and we compare it with
the ad text. The result is publish or fix, with each failed check named.

`text` is everything the ad shows in writing: the caption plus any text in the image.
The checks only read that text, so a price that appears only in the image must be typed
into it by the caller.

Our reading of Article 14 follows `data/regulation/articles.json`. Have a lawyer or
mentor check it before relying on it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

MONTHS = ("ocak", "şubat", "subat", "mart", "nisan", "mayıs", "mayis", "haziran", "temmuz",
          "ağustos", "agustos", "eylül", "eylul", "ekim", "kasım", "kasim", "aralık", "aralik")
_MONTH = "(?:" + "|".join(MONTHS) + ")"

_AMOUNT = r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?"
# A bare number is matched from its first digit only: retried at each digit, a long run takes seconds.
_MONEY = re.compile(rf"(?:₺\s*({_AMOUNT})|(?<!\d)(?<!\d[.,])({_AMOUNT})\s*(?:tl\b|₺|lira\b|try\b))")
# Percentages that describe the product, not a discount: "%100 soya", "%100 pamuk".
_MATERIAL = (r"\s*['’]?\w{0,3}\s+(?:pamuk|soya|doğal|bitkisel|saf\b|orijinal|organik|yerli|keten|ipek|yün|"
             r"el\s+yapımı|vegan|garanti|memnuniyet)")
_PERCENT = re.compile(rf"(?:%\s*(\d+(?:[.,]\d+)?)|(?<!\d)(\d+(?:[.,]\d+)?)\s*%|yüzde\s*(\d+(?:[.,]\d+)?))(?!\d)(?!{_MATERIAL})")
_UP_TO = re.compile(r"(?:%\s*(\d+)|yüzde\s*(\d+)|(?<!\d)(\d+)\s*%)\s*['’]?\s*\w{0,3}\s+(?:varan|kadar)")
_DISCOUNT_WORDS = re.compile(r"indirim|yarı\s*fiyat|\d\s*(?:tl|₺)?\s*yerine|(?<!kargo )bedava|sepette|outlet|sale\b")
_NUM_DATE = re.compile(r"(?<![\d.,])(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?![\d.,]*\s*(?:tl|₺))(?![\d])")
_TEXT_RANGE = re.compile(rf"(?<!\d)(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s+{_MONTH}")
_TEXT_DATE = re.compile(rf"(?<![\d\-–])(\d{{1,2}})\s+{_MONTH}")
_BLANKET = re.compile(r"her\s*şey|tüm\s+ürün|bütün\s+ürün|tüm\s+mağaza|mağazanın\s+tamamı|"
                      r"her\s+üründe|tüm\s+sepet|sitedeki\s+her|tüm\s+kategori|bütün\s+kategori")
_EXCLUSION = re.compile(r"hariç|dahil\s+değil|geçerli\s+değil|kapsam\s+dışı|kapsamında\s+değil")
_LIMITED = re.compile(r"stok(?:lar)?(?:la)?\s*sınırlı|sınırlı\s*(?:sayıda|stok|adet|sayı)|tükenene\s+kadar")
_QUANTITY = re.compile(r"(?<![\d.,])(\d+)\s*(?:adet|ürün|tane|parça|kişi)|son\s+(\d+)(?!\d)(?!\s*(?:gün|saat|hafta|dakika))")


def _lower(text: str) -> str:
    """Lower case the Turkish way, each run of white space made one space.

    The patterns here backtrack over a long run of spaces for minutes, holding the whole process.
    """
    return " ".join(text.split()).replace("İ", "i").replace("I", "ı").lower()


def _number(s: str) -> float:
    return float(s.replace(".", "").replace(",", ".")) if re.search(r"\.\d{3}", s) else float(s.replace(",", "."))


def money(text: str) -> list[float]:
    """Amounts written with TL, ₺ or lira: '1.250,50 TL' -> 1250.5."""
    return [_number(a or b) for a, b in _MONEY.findall(_lower(text))]


def percents(text: str) -> list[float]:
    return [float((a or b or c).replace(",", ".")) for a, b, c in _PERCENT.findall(_lower(text))]


def up_to_claims(text: str) -> list[float]:
    """'%70'e varan', '%50'ye kadar': the top rate the ad promises."""
    return [float(a or b or c) for a, b, c in _UP_TO.findall(_lower(text))]


def date_mentions(text: str) -> int:
    """How many calendar dates the text names. '1-15 Aralık' counts as two."""
    t = _lower(text)
    n = sum(1 for d, m, _ in _NUM_DATE.findall(t) if 1 <= int(d) <= 31 and 1 <= int(m) <= 12)
    n += 2 * len(_TEXT_RANGE.findall(t))
    n += len(_TEXT_DATE.findall(_TEXT_RANGE.sub(" ", t)))
    return n


def _date(v) -> date | None:
    if v is None or v == "" or isinstance(v, date):
        return v or None
    return date.fromisoformat(str(v))


# The note on a discount judged from the ad alone, without the seller's price records.
UNVERIFIED_PRICE = ("Yalnızca reklamda görünenler değerlendirildi; son 10 günün en düşük fiyatı "
                    "doğrulanmadı. Kontrol için kampanya formunu iletin.")

@dataclass
class DiscountForm:
    """What the seller tells us about the campaign. Prices are in TL."""
    price_before: float | None = None       # pre-discount price shown in the ad
    lowest_price_10d: float | None = None   # lowest price on this channel in the 10 days before start
    discounted_price: float | None = None
    discount_percent: float | None = None   # the highest rate actually applied
    start_date: date | None = None
    end_date: date | None = None
    channel: str = ""                       # where the discount runs: "Instagram", "web", "mağaza"
    excluded: list[str] = field(default_factory=list)
    limited_stock: bool = False
    stock_quantity: int | None = None
    perishable_or_service: bool = False     # Article 14(3): reference is the previous price

    @classmethod
    def from_dict(cls, d: dict) -> "DiscountForm":
        unknown = set(d) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"Unknown discount fields: {sorted(unknown)}")
        d = dict(d)
        for k in ("start_date", "end_date"):
            d[k] = _date(d.get(k))
        d["excluded"] = [x.strip() for x in d.get("excluded") or [] if x and x.strip()]
        return cls(**d)

    def actual_percent(self) -> float | None:
        if self.price_before and self.discounted_price is not None and self.price_before > 0:
            return round(100 * (1 - self.discounted_price / self.price_before), 2)
        return self.discount_percent


def _item(cid: str, ok: bool | None, article: str, message: str) -> dict:
    return {"id": cid, "ok": ok, "article": article, "message": message}


def check(text: str, form: DiscountForm | dict) -> dict:
    """Run the Article 14 checks. Returns decision, the checks, and missing form fields."""
    form = DiscountForm.from_dict(form) if isinstance(form, dict) else form
    t = _lower(text)
    claimed = percents(text)
    stated_money = money(text)
    has_discount = bool(claimed or _DISCOUNT_WORDS.search(t) or form.price_before or form.discount_percent
                        or form.discounted_price is not None)
    if not has_discount:
        return {"applies": False, "decision": "publish", "checks": [], "missing": [],
                "note": "Reklamda indirim ifadesi bulunamadı; Madde 14 uygulanmaz."}

    missing = []
    if form.price_before is None:
        missing.append("price_before")
    if form.discounted_price is None and form.discount_percent is None:
        missing.append("discounted_price")
    if form.start_date is None:
        missing.append("start_date")
    if form.end_date is None:
        missing.append("end_date")
    if form.lowest_price_10d is None and not form.perishable_or_service:
        missing.append("lowest_price_10d")
    if form.limited_stock and form.stock_quantity is None:
        missing.append("stock_quantity")

    checks = []

    # 14(1): the ad must state the pre-discount price.
    if form.price_before is not None:
        ok = any(abs(a - form.price_before) < 0.01 for a in stated_money)
    else:
        ok = len({round(a, 2) for a in stated_money}) >= 2
    checks.append(_item("price_before_stated", ok, "14/1",
                        "İndirim öncesi fiyat reklamda yazıyor." if ok else
                        "İndirimden önceki fiyatı reklamda açıkça yazın (ör. \"400 TL yerine 320 TL\")."))

    # 14(1): start and end dates.
    n_dates = date_mentions(text)
    ok = n_dates >= 2
    if ok:
        msg = "Kampanya başlangıç ve bitiş tarihleri reklamda yazıyor."
    elif n_dates == 1:
        msg = "Reklamda yalnızca bir tarih var. Başlangıç ve bitiş tarihlerini birlikte yazın."
    else:
        msg = "Kampanyanın başlangıç ve bitiş tarihlerini reklamda yazın (ör. \"1-15 Aralık 2026\")."
    checks.append(_item("dates_stated", ok, "14/1", msg))
    if form.start_date and form.end_date and form.end_date < form.start_date:
        checks.append(_item("dates_order", False, "14/1", "Bitiş tarihi başlangıç tarihinden önce olamaz."))

    # 14(1): limited stock needs the quantity.
    limited = form.limited_stock or bool(_LIMITED.search(t))
    if limited:
        quantities = {int(a or b) for a, b in _QUANTITY.findall(t)}
        ok = form.stock_quantity in quantities if form.stock_quantity is not None else bool(quantities)
        checks.append(_item("stock_quantity_stated", ok, "14/1",
                            "Sınırlı stok miktarı reklamda yazıyor." if ok else
                            "Stok sınırlıysa indirimli ürün miktarını reklamda yazın (ör. \"50 adet\")."))

    # 14(3) and 14(5): the pre-discount price is the lowest in the 10 days before, on this channel.
    if form.price_before is not None and form.lowest_price_10d is not None and not form.perishable_or_service:
        ok = form.price_before <= form.lowest_price_10d + 0.01
        where = f" ({form.channel})" if form.channel else ""
        checks.append(_item("reference_price", ok, "14/3",
                            "İndirim öncesi fiyat, son 10 günün en düşük fiyatını aşmıyor." if ok else
                            f"İndirim öncesi fiyat, kampanyadan önceki 10 günde bu kanaldaki{where} en düşük "
                            f"fiyat olmalı: {form.lowest_price_10d:g} TL. Başka bir kanalın fiyatı esas alınamaz."))

    # 14(2): the discount must not look bigger than it is.
    actual = form.actual_percent()
    if actual is not None and claimed:
        top = max(claimed)
        ok = top <= actual + 0.5
        checks.append(_item("percent_not_overstated", ok, "14/2",
                            "Reklamdaki indirim oranı gerçek indirimle uyumlu." if ok else
                            f"Reklam %{top:g} indirim diyor, ama gerçek indirim en fazla %{actual:g}."))
    up_to = up_to_claims(text)
    if up_to and actual is None:
        checks.append(_item("up_to_supported", False, "14/2",
                            f"\"%{max(up_to):g}'e varan\" indirim için bu oranın gerçekten uygulandığı "
                            "ürünleri ve oranı formda belirtin."))

    # 14(2): a blanket claim must not hide exclusions.
    if _BLANKET.search(t) and form.excluded:
        ok = bool(_EXCLUSION.search(t))
        checks.append(_item("exclusions_disclosed", ok, "14/2",
                            "Kapsam dışı ürünler reklamda belirtilmiş." if ok else
                            "Reklam her üründe indirim diyor ama şu ürünler hariç: " + ", ".join(form.excluded)
                            + ". İstisnaları yazın ya da ifadeyi daraltın."))

    decision = "fix" if missing or any(c["ok"] is False for c in checks) else "publish"
    return {"applies": True, "decision": decision, "checks": checks, "missing": missing}
