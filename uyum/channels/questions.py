"""The discount form as chat questions, asked one at a time (MET-29).

The Article 14 checks (`uyum.discount`) need a few facts the ad does not show. A chat channel
cannot show a form, so `next_question` names the one question to ask next and `apply_answer`
turns the seller's reply into form fields. The channel keeps the answers between messages: it
passes the form dict it holds so far to `handle()` and stores the updated one.
"""

from __future__ import annotations

import re
from datetime import date

from .. import discount as D

QUESTIONS = {
    "price_before": "İndirimden önceki fiyat kaç TL?",
    "discounted_price": "İndirimli fiyat kaç TL?",
    "dates": "Kampanya hangi tarihler arasında? (ör. 5-12 Aralık)",
    "lowest_price_10d": "Kampanyadan önceki 10 günde, indirimi yaptığınız satış kanalındaki en düşük fiyat kaç TL?",
    "stock_quantity": "İndirimli stok kaç adet?",
    "excluded": "İndirimin dışında kalan ürün var mı? Varsa virgülle yazın, yoksa \"yok\" yazın.",
}
# One question can fill several form fields: the two dates are asked together.
FIELD_TO_QUESTION = {"price_before": "price_before", "discounted_price": "discounted_price",
                     "start_date": "dates", "end_date": "dates", "lowest_price_10d": "lowest_price_10d",
                     "stock_quantity": "stock_quantity"}
_ASCII = str.maketrans({"ş": "s", "ı": "i", "ğ": "g", "ü": "u", "ö": "o", "ç": "c"})
_MONTH_NUMBER = {name: i + 1 for i, name in enumerate(
    ("ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik"))}
_MONTH = "(" + "|".join(_MONTH_NUMBER) + ")"
_RANGE = re.compile(rf"(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s+{_MONTH}(?:\s+(\d{{4}}))?")
_TEXT_DATE = re.compile(rf"(\d{{1,2}})\s+{_MONTH}(?:\s+(\d{{4}}))?")
_NUM_DATE = re.compile(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?")
_NO = {"yok", "yoktur", "hayır", "hayir", "hiçbiri", "hicbiri", "değil"}


def next_question(caption: str, form: dict | None) -> dict | None:
    """The next question for a discount ad, or None when the ad is not a discount ad or the
    form is complete. `form` holds the answers so far (None if there are none)."""
    form = dict(form or {})
    report = D.check(caption, form)
    if not report["applies"]:
        return None
    asked = []
    for name in report["missing"]:
        key = FIELD_TO_QUESTION[name]
        if key not in asked:
            asked.append(key)
    # A blanket claim ("Her şeyde %50") hides exclusions, but only the seller knows them.
    if not asked and "excluded" not in form and D._BLANKET.search(D._lower(caption)):
        asked.append("excluded")
    return {"field": asked[0], "text": QUESTIONS[asked[0]]} if asked else None


def _to_date(day: str, month: str, year: str | None, today: date) -> date:
    return date(int(year) if year else today.year, int(month), int(day))


def _dates(text: str, today: date) -> dict:
    t = D._lower(text).translate(_ASCII)
    if m := _RANGE.search(t):
        d1, d2, month, year = m.groups()
        start = _to_date(d1, _MONTH_NUMBER[month], year, today)
        end = _to_date(d2, _MONTH_NUMBER[month], year, today)
    else:
        found = [(int(d), _MONTH_NUMBER[mo], y) for d, mo, y in _TEXT_DATE.findall(t)]
        if len(found) < 2:
            found = [(int(d), int(mo), y) for d, mo, y in _NUM_DATE.findall(t)]
        if len(found) != 2:
            raise ValueError("Başlangıç ve bitiş tarihini birlikte yazın (ör. 5-12 Aralık).")
        (d1, m1, y1), (d2, m2, y2) = found
        start, end = _to_date(d1, m1, y1, today), _to_date(d2, m2, y2, today)
        if not y2 and end < start:
            end = end.replace(year=end.year + 1)   # "28 Aralık - 5 Ocak"
    return {"start_date": start, "end_date": end}


def apply_answer(form: dict | None, question: str, answer: str, today: date | None = None) -> dict:
    """The form with the seller's answer added. Raises ValueError when the reply cannot be read,
    so the channel can ask the same question again."""
    form = dict(form or {})
    today = today or date.today()
    answer = answer.strip()
    if question == "dates":
        form.update(_dates(answer, today))
    elif question == "excluded":
        no = D._lower(answer).strip(" .!") in _NO
        form["excluded"] = [] if no else [x.strip() for x in re.split(r",|;|\s+ve\s+", answer) if x.strip()]
    elif question in ("price_before", "discounted_price", "lowest_price_10d", "stock_quantity"):
        m = re.search(r"\d[\d.,]*", answer)
        if not m:
            raise ValueError("Bir sayı yazın.")
        number = D._number(m.group(0).rstrip(".,"))
        form[question] = int(number) if question == "stock_quantity" else number
    else:
        raise ValueError(f"Unknown question: {question}")
    return form
