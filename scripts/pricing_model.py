"""Pricing model for the Reklara paid pilot (MET-12).

Compares billing units (credits, checks, posts) and tier options under one set of
cost and demand assumptions, and prints the tables used in docs/business-model.md.

    python scripts/pricing_model.py            # all tables
    python scripts/pricing_model.py --json     # bill-by-frequency data for charts

Only the model cost per run is measured (MET-47). Usage frequency, willingness to
pay, conversion and support time are planning assumptions. Change them here and
rerun when pilot data arrives.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field

# ---------------------------------------------------------------- assumptions

VAT = 0.20
FEE_RATE, FEE_FIXED = 0.0429, 0.25  # iyzico commercial offer, per transaction
FIXED_COSTS = 3555.0  # TL a month, no salaries (v4: VPS, domain, backup, iyzico, accountant, other)

# TL per model run, from the v4 token matrix at 50.85 TL/$ (typical = warm cache,
# hard = no cache and long reasoning). MET-47 measured $0.28 for 137 posts,
# about 0.10 TL a post, which matches the typical single-photo figure.
RUN_COST = {
    "text": (0.087, 0.220),
    "photo": (0.115, 0.261),
    "story": (0.115, 0.261),
    "carousel3": (0.346, 0.783),
    "carousel10": (1.154, 2.611),
    "video3": (0.346, 0.783),
}
CREDITS = {"text": 1, "photo": 2, "story": 2, "carousel3": 4, "carousel10": 11, "video3": 4}

# What a small shop sends, by share. Assumption: no data yet.
MIX = {"text": 0.15, "photo": 0.50, "story": 0.15, "carousel3": 0.20}
RUNS_TYPICAL = 1.35  # first check plus the average share of free revisions (v4)
RUNS_HARD = 3.0  # first check plus two full revisions on every post

COST_MIX = sum(share * RUN_COST[kind][0] for kind, share in MIX.items()) * RUNS_TYPICAL
COST_TYPICAL = 0.20  # planning budget per used post; the mix above gives about 0.21
COST_HARD_3IMG = RUN_COST["carousel3"][1] * RUNS_HARD  # the cap: three images a post
CREDITS_PER_POST = sum(share * CREDITS[kind] for kind, share in MIX.items())

# Sellers per 100 who got a useful free result, by in-scope posts a month.
# Assumption: the pilot measures this (pack burn rate).
FREQUENCY = {
    "seyrek": {1: 30, 2: 25, 3: 15, 4: 10, 6: 8, 8: 5, 12: 4, 20: 2, 30: 1},
    "orta": {1: 15, 2: 20, 3: 15, 4: 12, 6: 13, 8: 9, 12: 8, 20: 5, 30: 3},
    "yoğun": {2: 8, 4: 12, 6: 15, 8: 15, 12: 20, 20: 15, 30: 10, 45: 5},
}
WTP_PER_POST = (10, 15, 25, 40)  # TL a seller would pay per checked post. Assumption.


# -------------------------------------------------------------------- offers


@dataclass
class Pack:
    name: str
    price: float
    units: float
    months: float
    support: float = 5.0  # TL of support time per purchase


@dataclass
class Sub:
    name: str
    price: float
    units: float
    support: float = 15.0  # TL of support time per month


@dataclass
class Scheme:
    name: str
    unit: str
    units_per_post: float = 1.0
    free_monthly: float = 0.0  # recurring free units a month
    packs: list[Pack] = field(default_factory=list)
    subs: list[Sub] = field(default_factory=list)


SCHEMES = [
    Scheme(
        "v3 kontrol",
        "kontrol",
        free_monthly=3,  # 10 a month, but only 3 with the fixed caption
        packs=[Pack("Kampanya 149/40", 149, 40, 2)],
        subs=[Sub("Esnaf 299/200", 299, 200)],
    ),
    Scheme(
        "v4 kredi",
        "kredi",
        units_per_post=CREDITS_PER_POST,
        free_monthly=20,
        packs=[Pack("Ek kredi 149/200", 149, 200, 2)],
        subs=[Sub("Esnaf 99/150", 99, 150), Sub("Pro 199/350", 199, 350)],
    ),
    Scheme(
        "Gönderi, paket 6 ay (öneri)",
        "gönderi",
        packs=[Pack("Kampanya 99/10", 99, 10, 6)],
        subs=[Sub("Esnaf 199/30", 199, 30)],
    ),
    Scheme(
        "Gönderi, paket 90 gün",
        "gönderi",
        packs=[Pack("Kampanya 99/10", 99, 10, 3)],
        subs=[Sub("Esnaf 199/30", 199, 30)],
    ),
    Scheme("Yalnız abonelik 149", "gönderi", subs=[Sub("Tek plan 149/60", 149, 60)]),
    Scheme("Gönderi başı 15 TL", "gönderi", packs=[Pack("Tek gönderi", 15, 1, 1, support=0.5)]),
]


def fee(price: float) -> float:
    return price * FEE_RATE + FEE_FIXED


def net(price: float) -> float:
    return price / (1 + VAT)


def pack_month(pack: Pack, units: float) -> tuple[float, float]:
    """Monthly bill and monthly margin before model cost for steady use of a pack."""
    lasts = min(pack.months, pack.units / units)
    bill = pack.price / lasts
    return bill, (net(pack.price) - fee(pack.price) - pack.support) / lasts


def cheapest(scheme: Scheme, posts: float) -> tuple[float, float, str]:
    """Cheapest way to cover `posts` a month: bill, margin before model cost, label."""
    units = posts * scheme.units_per_post - scheme.free_monthly
    if units <= 0:
        return 0.0, 0.0, "ücretsiz"
    options = []
    for pack in scheme.packs:
        bill, margin = pack_month(pack, units)
        options.append((bill, margin, pack.name))
    for sub in scheme.subs:
        margin = net(sub.price) - fee(sub.price) - sub.support
        if units <= sub.units:
            options.append((sub.price, margin, sub.name))
            continue
        for pack in scheme.packs:  # subscription plus packs for the overflow
            bill, extra = pack_month(pack, units - sub.units)
            options.append((sub.price + bill, margin + extra, f"{sub.name} + paket"))
        if not scheme.packs:  # nothing to top up with: the plan is capped
            options.append((sub.price, margin, f"{sub.name} (sınırda)"))
    return min(options)


def simulate(scheme: Scheme, sellers: dict[int, int], wtp: float) -> tuple[int, float, float]:
    """Paying sellers, revenue with VAT and contribution, per 100 sellers a month."""
    paying, revenue, contribution = 0, 0.0, 0.0
    for posts, count in sellers.items():
        bill, margin, _ = cheapest(scheme, posts)
        if bill > 0 and bill / posts <= wtp:
            paying += count
            revenue += count * bill
            contribution += count * (margin - posts * COST_TYPICAL)
        else:  # stays on the recurring free quota, which still costs model runs
            free_posts = min(posts, scheme.free_monthly / scheme.units_per_post)
            contribution -= count * free_posts * COST_TYPICAL
    return paying, revenue, contribution


# -------------------------------------------------------------------- tables


def table(title: str, header: list[str], rows: list[list]) -> None:
    print(f"\n### {title}\n")
    print("| " + " | ".join(str(cell) for cell in header) + " |")
    print("|" + "|".join(" --- " if i == 0 else " ---: " for i in range(len(header))) + "|")
    for row in rows:
        print("| " + " | ".join(str(cell) for cell in row) + " |")


def tl(value: float, digits: int = 0) -> str:
    scale = 10**digits
    value = math.floor(value * scale + 0.5) / scale  # round half up, as in the doc
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(value: float) -> str:
    return f"{'−' if value < 0 else ''}%{abs(value) * 100:.0f}"


def cost_table() -> None:
    rows = []
    for kind, (typical, hard) in RUN_COST.items():
        rows.append([kind, CREDITS[kind], tl(typical, 3), tl(hard, 3), tl(hard * RUNS_HARD, 2)])
    table(
        "Model gideri (TL)",
        ["İçerik", "v4 kredi", "Çağrı, olağan", "Çağrı, zor", "Gönderi, zor + 2 tam revizyon"],
        rows,
    )
    print(
        f"\nOlağan gönderi: bütçe {tl(COST_TYPICAL, 2)} TL"
        f" (karışım, {tl(RUNS_TYPICAL, 2)} çağrı: {tl(COST_MIX, 3)} TL)."
        f" Sınırdaki en pahalı gönderi (3 görsel, zor, 3 çağrı): {tl(COST_HARD_3IMG, 2)} TL."
        f" Karışımda gönderi başına {tl(CREDITS_PER_POST, 2)} kredi."
    )


def exposure_table() -> None:
    """Worst case per plan: whole quota used on the most expensive allowed content."""
    hard_per_credit = max(RUN_COST[kind][1] / CREDITS[kind] for kind in CREDITS)
    plans = [
        ("v3 Esnaf 299 TL, 200 kontrol", 299, 200 * RUN_COST["carousel3"][1]),
        ("v4 Esnaf 99 TL, 150 kredi", 99, 150 * hard_per_credit),
        ("v4 Pro 199 TL, 350 kredi", 199, 350 * hard_per_credit),
        ("Kampanya 99 TL, 10 gönderi", 99, 10 * RUN_COST["carousel3"][1]),
        ("Esnaf 199 TL, 30 gönderi", 199, 30 * RUN_COST["carousel3"][1]),
    ]
    rows = []
    for name, price, one_run in plans:
        cells = [name, tl(net(price) - fee(price), 2)]
        for runs in (1.5, RUNS_HARD):
            left = net(price) - fee(price) - one_run * runs
            cells += [tl(one_run * runs, 2), pct(left / net(price))]
        rows.append(cells)
    table(
        "En kötü durum: tüm hak, en pahalı içerik, önbelleksiz",
        ["Plan", "Komisyon sonrası", "Gider, 1,5 çağrı", "Marj", "Gider, 3 çağrı", "Marj"],
        rows,
    )


def bill_table() -> None:
    posts_list = [1, 2, 3, 4, 6, 8, 12, 20, 30, 45]
    rows = []
    for scheme in SCHEMES:
        rows.append([scheme.name] + [tl(cheapest(scheme, posts)[0]) for posts in posts_list])
    table("Satıcının aylık ödemesi (TL), aylık gönderi sayısına göre", ["Model"] + posts_list, rows)


def simulation_table() -> None:
    for wtp in WTP_PER_POST:
        rows = []
        for scheme in SCHEMES:
            cells = [scheme.name]
            for sellers in FREQUENCY.values():
                paying, revenue, contribution = simulate(scheme, sellers, wtp)
                cells += [paying, tl(revenue), tl(contribution)]
            rows.append(cells)
        header = ["Model"]
        for name in FREQUENCY:
            header += [f"{name}: ödeyen", "ciro", "katkı"]
        table(f"100 satıcı, gönderi başına en çok {wtp} TL ödüyorsa (TL/ay)", header, rows)


def tier_table() -> None:
    tiers = [
        ("Kampanya 99 TL, 10 gönderi", 99, 10, 0.6, 5, 10),
        ("Esnaf 199 TL/ay, 30 gönderi", 199, 30, 0.6, 15, 30),
        ("Ajans 499 TL/marka/ay, 40 gönderi", 499, 40, 0.6, 30, 72),
        ("Ajans pilotu 2.499 TL, 5 marka, 200 gönderi", 2499, 200, 0.6, 150, 360),
    ]
    rows = []
    for name, price, units, use, support, support_hard in tiers:
        typical = net(price) - fee(price) - units * use * COST_TYPICAL - support
        hard = net(price) - fee(price) - units * COST_HARD_3IMG - support_hard
        rows.append(
            [
                name,
                tl(net(price), 2),
                tl(fee(price), 2),
                f"{tl(typical, 2)} ({pct(typical / net(price))})",
                f"{tl(hard, 2)} ({pct(hard / net(price))})",
                tl(price / units, 1),
            ]
        )
    table(
        "Satış başına katkı",
        ["Teklif", "KDV hariç", "Komisyon", "Olağan katkı", "Yoğun katkı", "TL/gönderi"],
        rows,
    )


def price_test_table() -> None:
    rows = []
    for name, base, units, support, prices in (
        ("Kampanya (10 gönderi)", 99, 10, 5, (79, 99, 129, 149)),
        ("Esnaf (30 gönderi)", 199, 30, 15, (149, 199, 249, 299)),
    ):
        def contribution(price: float) -> float:
            return net(price) - fee(price) - units * 0.6 * COST_TYPICAL - support

        for price in prices:
            ratio = contribution(base) / contribution(price)
            rows.append([name, price, tl(contribution(price), 2), pct(ratio)])
    table(
        "Fiyat testi: yeni fiyat, eski fiyatın satışının yüzde kaçını korursa aynı katkıyı verir?",
        ["Teklif", "Fiyat (TL)", "Olağan katkı", "Gereken satış oranı"],
        rows,
    )


def breakeven_table() -> None:
    pack = net(99) - fee(99) - 6 * COST_TYPICAL - 5
    esnaf = net(199) - fee(199) - 18 * COST_TYPICAL - 15
    brand = net(499) - fee(499) - 24 * COST_TYPICAL - 30
    trials = 100 * 3 * COST_TYPICAL  # 100 new free trials a month
    lines = [
        ("Paket alıcısı, 3 ayda bir paket", pack / 3),
        ("Paket alıcısı, 2 ayda bir paket", pack / 2),
        ("Paket alıcısı, ayda bir paket", pack),
        ("Esnaf abonesi", esnaf),
        ("Ajans markası (499 TL)", brand),
    ]
    rows = []
    for name, monthly in lines:
        rows.append(
            [
                name,
                tl(monthly, 1),
                tl(math.ceil((FIXED_COSTS + trials) / monthly)),
                tl(math.ceil((FIXED_COSTS + trials + 60000) / monthly)),
            ]
        )
    table(
        "Başabaş: kaç aktif müşteri gerekir? (sabit gider 3.555 TL + 100 deneme)",
        ["Müşteri", "Aylık katkı (TL)", "Sabit gider", "+ 60.000 TL ekip"],
        rows,
    )


def funnel_table() -> None:
    """New trials a month needed to cover fixed costs once pack buyers reach steady state."""
    pack = net(99) - fee(99) - 6 * COST_TYPICAL - 5
    trial = 3 * COST_TYPICAL
    rows = []
    for convert in (0.05, 0.10, 0.20):
        cells = [pct(convert)]
        for packs_per_buyer in (1.0, 2.0, 4.0):
            per_trial = convert * packs_per_buyer * pack - trial
            cells.append(tl(math.ceil(FIXED_COSTS / per_trial)))
        rows.append(cells)
    table(
        "Sabit gideri yalnız paketle karşılamak için gereken aylık yeni deneme",
        ["Deneme → ilk paket", "Alıcı başına 1 paket", "2 paket", "4 paket"],
        rows,
    )


def chart_data() -> dict:
    posts_list = list(range(1, 41))
    return {
        "posts": posts_list,
        "series": {
            scheme.name: [round(cheapest(scheme, posts)[0], 1) for posts in posts_list]
            for scheme in SCHEMES
        },
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--json" in sys.argv:
        print(json.dumps(chart_data(), ensure_ascii=False))
        return
    cost_table()
    exposure_table()
    bill_table()
    simulation_table()
    tier_table()
    price_test_table()
    breakeven_table()
    funnel_table()


if __name__ == "__main__":
    main()
