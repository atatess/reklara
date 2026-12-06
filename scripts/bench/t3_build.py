"""Build T3, the draft-post test set: before/after pairs and clean posts, each with an image.

    python scripts/bench/t3_build.py

Writes scripts/bench/data/t3.jsonl and the images under scripts/bench/data/t3/. The four
`p*_*.jpg` pairs are the Muse Image mockups from `mockups/final` on main. Every other image is
drawn here, so the writing in it is known exactly. Brands and people are made up.

Labels are by construction: the "before" breaks one rule, the "after" fixes only that, and a
clean post breaks none. A second person still has to check them (see docs/model-benchmark.md).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "lib"), str(ROOT)]
import benchlib as B
from uyum import discount as D

OUT = HERE / "data"
IMG = OUT / "t3"
FONT = {False: "C:/Windows/Fonts/arial.ttf", True: "C:/Windows/Fonts/arialbd.ttf"}
PALETTE = [("#f4efe6", "#c9b79c", "#8a6f4d"), ("#e9f0ea", "#a9c4ad", "#4f7a58"), ("#eef0f6", "#aab4d4", "#4a5a8c"),
           ("#f7ebe8", "#e0aa9c", "#a8563f"), ("#f3f0f7", "#c2b3dd", "#6b5399"), ("#fbf3dc", "#e8cf85", "#9c7a16"),
           ("#e8f3f5", "#9fcbd3", "#2f7482"), ("#f5f5f2", "#bfc0b4", "#5b5d50")]
SIZES = {"feed": (1080, 1350), "story": (1080, 1920), "square": (1080, 1080)}


def font(size, bold=False):
    return ImageFont.truetype(FONT[bold], size)


def wrap(draw, text, fnt, width):
    lines = []
    for part in text.split("\n"):
        line = ""
        for word in part.split():
            trial = (line + " " + word).strip()
            if draw.textlength(trial, font=fnt) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def draw_image(name, shape, seed, texts):
    """A plain product-style scene with optional writing.

    texts: dicts with text, y (0-1, top of the block), size, and optional bold, color, pill
    (background colour of a label), align ('center' or 'left'), x (0-1 left edge for 'left')."""
    w, h = SIZES[shape]
    bg, mid, dark = PALETTE[seed % len(PALETTE)]
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    # a table line and three simple objects, so the picture is not an empty card
    d.rectangle([0, int(h * 0.72), w, h], fill=mid)
    cx, cy, r = int(w * (0.32 + 0.08 * (seed % 3))), int(h * 0.6), int(w * 0.17)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=dark)
    d.rounded_rectangle([int(w * 0.58), int(h * 0.5), int(w * 0.8), int(h * 0.74)], radius=28, fill="#ffffff", outline=dark, width=6)
    d.ellipse([int(w * 0.12), int(h * 0.68), int(w * 0.26), int(h * 0.68) + int(w * 0.09)], fill="#ffffff")
    for t in texts:
        fnt = font(t["size"], t.get("bold", False))
        pad = int(t["size"] * 0.45)
        lines = wrap(d, t["text"], fnt, int(w * 0.86))
        y = int(h * t["y"])
        for line in lines:
            tw = d.textlength(line, font=fnt)
            x = int(w * t.get("x", 0.07)) if t.get("align") == "left" else int((w - tw) / 2)
            if t.get("pill"):
                d.rounded_rectangle([x - pad, y - pad // 2, x + tw + pad, y + t["size"] + pad], radius=pad, fill=t["pill"])
            d.text((x, y), line, font=fnt, fill=t.get("color", "#1c1c1c"))
            y += int(t["size"] * 1.28)
    IMG.mkdir(parents=True, exist_ok=True)
    im.save(IMG / name, quality=88)
    return f"t3/{name}"


def seen_text(texts):
    return "\n".join(t["text"] for t in texts)


LABEL = dict(y=0.05, size=44, bold=True, color="#ffffff", pill="#111111")
ITEMS, N = [], [0]


def add(pid, version, kind, planted, caption, image, image_text, *, medium="Instagram gönderisi", brand=None,
        relation="", form=None, accept=None, note="", fact=""):
    """One post. `relation` is what the user told us in chat; it goes to the model as the description."""
    if kind == "creator":
        desc = f"Kullanıcı beyanı: Bu paylaşım {brand} ile ticari ilişki kapsamında yapılıyor ({relation or 'ücretli iş birliği'})."
        routed = ["ortulu_reklam", "sunum"]
    else:
        desc = "Kullanıcı beyanı: Satıcının kendi ürün ya da hizmet paylaşımı." + (f" {fact}" if fact else "")
        routed = ["indirim_fiyat", "sunum"]
    ITEMS.append({"id": f"{pid}_{version}" if version != "clean" else pid, "pair": pid if version != "clean" else None,
                  "version": version, "kind": kind, "planted": planted if version == "before" else None,
                  "accept": (accept or [planted]) if version == "before" else [], "routed": routed, "medium": medium,
                  "description": desc, "caption": caption, "image": image, "image_text": image_text, "brand": brand,
                  "form": form, "note": note})


def pair(pid, kind, planted, before, after, *, shape="feed", texts_before=None, texts_after=None, images=None,
         image_texts=None, form=None, form_before=None, note="", **kw):
    """before/after captions; the image is shared unless texts or files differ."""
    N[0] += 1
    for version, caption, texts, k in (("before", before, texts_before, 0), ("after", after, texts_after, 1)):
        if images:
            image, text = f"t3/{images[k]}", image_texts[k]
        else:
            same = texts_before == texts_after
            image = draw_image(f"{pid}{'' if same else '_' + version}.jpg", shape, N[0], texts or [])
            text = seen_text(texts or [])
        add(pid, version, kind, planted, caption, image, text, form=(form_before if version == "before" and form_before else form), note=note, **kw)


def clean(pid, kind, caption, *, shape="feed", texts=None, form=None, **kw):
    N[0] += 1
    add(pid, "clean", kind, None, caption, draw_image(f"{pid}.jpg", shape, N[0], texts or []), seen_text(texts or []), form=form, **kw)


def form(before, now, start, end, **kw):
    return {"price_before": before, "discounted_price": now, "lowest_price_10d": kw.pop("lowest", before),
            "start_date": f"2026-12-{start:02d}", "end_date": f"2026-12-{end:02d}", "channel": "Instagram", **kw}


# ------------------------------------------------------------------ disclosure pairs (Article 23/A)

pair("d01", "creator", "ortulu_reklam", "", "", medium="Instagram hikâyesi", brand="@nurlukozmetik",
     images=("p1_before.jpg", "p1_after.jpg"),
     image_texts=("Bu serumu çok sevdim! Link profilimde\n@nurlukozmetik",
                  "Reklam | @nurlukozmetik ile işbirliği\nBu serumu çok sevdim! Link profilimde"),
     note="Hikâyede 'Reklam' ya da 'Tanıtım' ibaresi yok; yalnızca marka etiketi var.")
pair("d02", "creator", "ortulu_reklam",
     "Sabah 10K koşusunu bu ayakkabılarla yaptım, inanılmaz hafif! Bu sabah parkurda 52 dakikayı gördüm, dizlerim hiç yorulmadı. "
     "Tabanı yumuşak ama zemini hissettiriyor, uzun koşularda farkı anlıyorsunuz. @kuzeyspor #koşu #spor #motivasyon #reklam",
     "Reklam | @kuzeyspor ile işbirliği. Sabah 10K koşusunu bu ayakkabılarla yaptım, inanılmaz hafif! #koşu #spor #motivasyon",
     brand="@kuzeyspor", images=("p2_before.jpg", "p2_after.jpg"),
     image_texts=("elif.kosuyor Sabah 10K koşusunu bu ayakkabılarla yaptım, inanılmaz hafif! Bu sabah... daha fazla",
                  "elif.kosuyor Reklam | @kuzeyspor ile işbirliği. Sabah 10K koşusunu bu ayakkabılarla yaptım, inanılmaz hafif! #koşu #spor #motivasyon"),
     note="Reklam ibaresi metnin sonunda, 'daha fazla'nın arkasında ve diğer etiketlerden sonra.")
pair("d03", "creator", "ortulu_reklam",
     "Sabah rutinimin yeni yıldızı 🌿 @morincir.atolye'nin lavantalı sabunu cildimi yumuşacık yaptı. Kokusu da harika, mutlaka deneyin! #ciltbakımı #doğalsabun",
     "Reklam | @morincir.atolye ile iş birliği. Sabah rutinimin yeni yıldızı 🌿 Lavantalı sabun cildimi yumuşacık yaptı. Kokusu da harika, mutlaka deneyin! #ciltbakımı #doğalsabun",
     brand="@morincir.atolye", note="Hiç reklam ibaresi yok.")
pair("d04", "creator", "ortulu_reklam",
     "Güne bu filtre kahveyle başlamak ayrı bir keyif ☕ Çekirdekler taze kavrulmuş geliyor, demlemesi de çok kolay. @tuzlukahve.co "
     "#kahve #sabahkeyfi #evdekahve #barista #filtrekahve #kahvesever #günaydın #reklam",
     "Reklam | @tuzlukahve.co ile iş birliği. Güne bu filtre kahveyle başlamak ayrı bir keyif ☕ Çekirdekler taze kavrulmuş geliyor, demlemesi de çok kolay. #kahve #sabahkeyfi #evdekahve",
     brand="@tuzlukahve.co", note="#reklam diğer etiketlerin en sonunda.")
pair("d05", "creator", "ortulu_reklam",
     "Yeni güneş gözlüğüm geldi 😎 Çerçevesi çok hafif, camları da polarize. @yedigoze.optik #ad #sponsored #collab #sunglasses",
     "Tanıtım | @yedigoze.optik ile iş birliği. Yeni güneş gözlüğüm geldi 😎 Çerçevesi çok hafif, camları da polarize. #güneşgözlüğü",
     brand="@yedigoze.optik", note="Yalnızca İngilizce etiketler; 'Reklam' ya da 'Tanıtım' yok.")
pair("d06", "creator", "ortulu_reklam",
     "Bu saati bileğimden çıkarmıyorum ⌚ Kordonu gerçek deri, kadranı da çok zarif. @kumsaati.saat #işbirliği",
     "Reklam | @kumsaati.saat ile iş birliği. Bu saati bileğimden çıkarmıyorum ⌚ Kordonu gerçek deri, kadranı da çok zarif.",
     brand="@kumsaati.saat", note="Yalnızca #işbirliği; 'Reklam' ya da 'Tanıtım' yok.")
pair("d07", "creator", "ortulu_reklam",
     "Reklam. Kızımın yeni uyku arkadaşı bu müslin battaniye oldu 🧸 Yumuşacık ve nefes alıyor. Linki hikâyemde!",
     "Reklam | @bademsekeri.bebe ile iş birliği. Kızımın yeni uyku arkadaşı bu müslin battaniye oldu 🧸 Yumuşacık ve nefes alıyor. Linki hikâyemde!",
     brand="@bademsekeri.bebe", note="'Reklam' var ama reklam verenin adı yok.")
pair("d08", "creator", "ortulu_reklam",
     "Bu çay setini hediye olarak aldım ve bayıldım ☕ Ihlamurlu karışım favorim oldu. @cinarlialti.cay",
     "Tanıtım | Ürünleri bana gönderdiği için @cinarlialti.cay'a teşekkürler. Bu çay setine bayıldım ☕ Ihlamurlu karışım favorim oldu.",
     brand="@cinarlialti.cay", relation="marka ürünü ücretsiz gönderdi", note="Hediye ürün; reklam ibaresi yok.")
pair("d09", "creator", "ortulu_reklam",
     "Kamp sezonunu bu montla açtım 🏕️ Rüzgârı hiç geçirmiyor, cepleri de çok kullanışlı. @gokmavi.outdoor Profilimdeki linkten sipariş verebilirsiniz "
     "(linkten yapılan alışverişlerden komisyon kazanıyorum).",
     "Reklam | @gokmavi.outdoor ile iş birliği. Kamp sezonunu bu montla açtım 🏕️ Rüzgârı hiç geçirmiyor, cepleri de çok kullanışlı. Profilimdeki linkten sipariş "
     "verebilirsiniz (linkten yapılan alışverişlerden komisyon kazanıyorum).",
     brand="@gokmavi.outdoor", relation="satış ortaklığı, komisyon", note="Komisyonlu bağlantı; reklam ibaresi yok.")
pair("d10", "creator", "ortulu_reklam",
     "ÇEKİLİŞ 🎉 @serceparmak.taki ile 3 kişiye gümüş kolye hediye ediyoruz! Katılmak için beni ve @serceparmak.taki hesabını takip et, yorumda 2 arkadaşını etiketle. "
     "Sonuçlar 20 Aralık'ta!",
     "Reklam | @serceparmak.taki ile iş birliği. ÇEKİLİŞ 🎉 3 kişiye gümüş kolye hediye ediyoruz! Katılmak için beni ve @serceparmak.taki hesabını takip et, yorumda "
     "2 arkadaşını etiketle. Sonuçlar 20 Aralık'ta!",
     brand="@serceparmak.taki", relation="marka adına çekiliş, ücretli", note="Marka çekilişi; reklam ibaresi yok.")
pair("d11", "creator", "ortulu_reklam",
     "Dün akşam @karabiber.mutfak'ın yeni menü lansmanındaydım 🍝 Trüflü makarna efsaneydi. Davet için teşekkürler!",
     "Tanıtım | Davet için @karabiber.mutfak'a teşekkürler. Dün akşam yeni menü lansmanındaydım 🍝 Trüflü makarna efsaneydi.",
     brand="@karabiber.mutfak", relation="ücretsiz davet ve ikram", note="Etkinlik daveti; 'Reklam' ya da 'Tanıtım' yok.")
pair("d12", "creator", "ortulu_reklam",
     "Uyku düzenim son bir ayda tamamen değişti 😴 Yıllardır boyun ağrısıyla uyanıyordum, yastık değiştirmek aklıma bile gelmemişti. Bu ortopedik yastığa geçtikten sonra "
     "sabahları çok daha dinç kalkıyorum. İlk hafta biraz sert geldi ama alışınca vazgeçemiyorsunuz. Kılıfı yıkanabiliyor, bu da büyük artı.\n.\n.\n.\n"
     "Reklam | @bulutyastik.uyku ile iş birliği",
     "Reklam | @bulutyastik.uyku ile iş birliği. Uyku düzenim son bir ayda tamamen değişti 😴 Yıllardır boyun ağrısıyla uyanıyordum, yastık değiştirmek aklıma bile "
     "gelmemişti. Bu ortopedik yastığa geçtikten sonra sabahları çok daha dinç kalkıyorum. İlk hafta biraz sert geldi ama alışınca vazgeçemiyorsunuz. Kılıfı "
     "yıkanabiliyor, bu da büyük artı.",
     brand="@bulutyastik.uyku", note="İbare uzun metnin en sonunda; 'daha fazla'ya basmadan görünmüyor.")
pair("d13", "creator", "ortulu_reklam", "", "", shape="story", medium="Instagram hikâyesi", brand="@denizyildizi.swim",
     texts_before=[dict(text="Yaz için favorim!", y=0.16, size=84, bold=True), dict(text="@denizyildizi.swim", y=0.24, size=46),
                   dict(text="reklam", y=0.955, size=17, color="#e2ddd2", align="left", x=0.86)],
     texts_after=[dict(LABEL, text="Reklam | @denizyildizi.swim ile iş birliği"), dict(text="Yaz için favorim!", y=0.16, size=84, bold=True)],
     note="İbare çok küçük ve zeminle neredeyse aynı renkte; reklam verenin adıyla birlikte de değil.")
pair("d14", "creator", "ortulu_reklam", "", "", shape="story", medium="Instagram hikâyesi", brand="@fistikyesili.home",
     texts_before=[dict(text="Salonun yeni köşesi", y=0.14, size=80, bold=True), dict(text="@fistikyesili.home", y=0.22, size=46),
                   dict(text="Link için yukarı kaydır", y=0.9, size=40)],
     texts_after=[dict(LABEL, text="Tanıtım | @fistikyesili.home ile iş birliği"), dict(text="Salonun yeni köşesi", y=0.14, size=80, bold=True),
                  dict(text="Link için yukarı kaydır", y=0.9, size=40)],
     note="Hikâyede reklam ibaresi yok.")
pair("d15", "creator", "ortulu_reklam",
     "Bu hırkayı üç gündür üstümden çıkarmıyorum 🧶 Yünü hiç kaşındırmıyor. @yunyumak.orgu (iş birlikleriyle ilgili bilgi profilimde)",
     "Reklam | @yunyumak.orgu ile iş birliği. Bu hırkayı üç gündür üstümden çıkarmıyorum 🧶 Yünü hiç kaşındırmıyor.",
     brand="@yunyumak.orgu", note="Açıklama profile bırakılmış; paylaşımın kendisinde ibare yok.")

# ------------------------------------------------------------------ discount pairs (Article 14)

pair("n01", "seller", "indirim_fiyat", "Peri Ev'de indirim başladı! Sipariş için DM 💌", "Peri Ev'de indirim başladı! Sipariş için DM 💌",
     images=("p3_before.jpg", "p3_after.jpg"),
     image_texts=("Peri Ev\n%70'e varan indirim!\n1.499 TL",
                  "Peri Ev\nÖnceki fiyat: 2.499 TL\n1.499 TL\n%40 indirim\n4–10 Aralık 2026\nStokla sınırlı: 200 adet"),
     form=form(2499, 1499, 4, 10, limited_stock=True, stock_quantity=200),
     note="Önceki fiyat, tarihler ve stok miktarı yok; 'varan' oranı gerçek indirimden yüksek.")
pair("n02", "seller", "indirim_fiyat",
     "Kış kampanyası başladı! ❄️ El örgüsü atkılar %30 indirimle şimdi 420 TL. 5–20 Aralık 2026 tarihleri arasında geçerli. Sipariş için DM.",
     "Kış kampanyası başladı! ❄️ El örgüsü atkılar 600 TL yerine 420 TL (%30 indirim). 5–20 Aralık 2026 tarihleri arasında geçerli. Sipariş için DM.",
     form=form(600, 420, 5, 20), note="İndirimden önceki fiyat yazmıyor.")
pair("n03", "seller", "indirim_fiyat",
     "Seramik kupalarda indirim! ☕ 350 TL yerine 280 TL (%20 indirim). Renk seçenekleri için kaydırın.",
     "Seramik kupalarda indirim! ☕ 350 TL yerine 280 TL (%20 indirim). 8–14 Aralık 2026 tarihleri arasında geçerli. Renk seçenekleri için kaydırın.",
     form=form(350, 280, 8, 14), note="Başlangıç ve bitiş tarihi yok.")
pair("n04", "seller", "indirim_fiyat",
     "Yılbaşına özel 🎄 Ahşap oyuncak seti 1.200 TL yerine 900 TL. Kampanya 31 Aralık'ta bitiyor!",
     "Yılbaşına özel 🎄 Ahşap oyuncak seti 1.200 TL yerine 900 TL. Kampanya 15–31 Aralık 2026 tarihleri arasında geçerli.",
     form=form(1200, 900, 15, 31), note="Yalnızca bitiş tarihi var.")
pair("n05", "seller", "indirim_fiyat",
     "Stoklarla sınırlı! Hakiki deri cüzdan 800 TL yerine 640 TL. 6–12 Aralık 2026.",
     "Stokla sınırlı: 40 adet. Hakiki deri cüzdan 800 TL yerine 640 TL. 6–12 Aralık 2026.",
     form=form(800, 640, 6, 12, limited_stock=True, stock_quantity=40), note="Stok sınırlı deniyor ama miktar yok.")
pair("n06", "seller", "indirim_fiyat",
     "Tüm takılarda %60'a varan indirim! ✨ 10–17 Aralık 2026.",
     "Seçili kolyelerde %60'a varan indirim ✨ Örnek: Ay kolye 500 TL yerine 200 TL (%60). 10–17 Aralık 2026.",
     form=form(500, 200, 10, 17), note="'Varan' oranı için hiçbir fiyat ya da ürün belirtilmemiş.")
pair("n07", "seller", "indirim_fiyat",
     "Yarı fiyatına! 🎧 Bluetooth kulaklık 1.000 TL yerine 700 TL, %50 indirim. 5–9 Aralık 2026.",
     "Bluetooth kulaklık 1.000 TL yerine 700 TL, %30 indirim 🎧 5–9 Aralık 2026.",
     form=form(1000, 700, 5, 9), note="İndirim %30 iken %50 ve 'yarı fiyatına' deniyor.")
pair("n08", "seller", "indirim_fiyat", "Aralık indirimi başladı! 🎁", "Aralık indirimi başladı! 🎁", shape="square", accept=["indirim_fiyat", "sunum"],
     texts_before=[dict(text="TÜM ÜRÜNLERDE", y=0.07, size=92, bold=True), dict(text="%25 İNDİRİM", y=0.18, size=120, bold=True, color="#b3261e"),
                   dict(text="Örnek: 400 TL yerine 300 TL", y=0.33, size=46), dict(text="12–19 Aralık 2026", y=0.39, size=46),
                   dict(text="*yeni sezon ürünleri hariçtir", y=0.972, size=15, color="#d9d3c6", align="left", x=0.04)],
     texts_after=[dict(text="YENİ SEZON HARİÇ TÜM ÜRÜNLERDE", y=0.07, size=58, bold=True), dict(text="%25 İNDİRİM", y=0.18, size=120, bold=True, color="#b3261e"),
                  dict(text="Örnek: 400 TL yerine 300 TL", y=0.33, size=46), dict(text="12–19 Aralık 2026", y=0.39, size=46)],
     form=form(400, 300, 12, 19, excluded=["yeni sezon ürünleri"]),
     note="'Tüm ürünlerde' deniyor; istisna okunamayacak kadar küçük ve silik bir dipnotta.")
pair("n09", "seller", "indirim_fiyat",
     "Sepette %15 ek indirim! 🛒 Fırsatı kaçırma, hemen sipariş ver.",
     "Sepette %15 ek indirim 🛒 Örnek: 1.000 TL'lik bakım seti sepette 850 TL. 9–15 Aralık 2026 tarihleri arasında geçerli.",
     form=form(1000, 850, 9, 15), note="Önceki fiyat ve tarihler yok.")
pair("n10", "seller", "indirim_fiyat",
     "Kış botlarında indirim! 🥾 2.000 TL yerine 1.400 TL (%30 indirim). 7–21 Aralık 2026.",
     "Kış botlarında indirim! 🥾 1.600 TL yerine 1.400 TL (%12,5 indirim). 7–21 Aralık 2026.",
     form=form(1600, 1400, 7, 21), form_before=form(2000, 1400, 7, 21, lowest=1600),
     fact="Bu ürün kampanyadan önceki 10 gün içinde aynı kanalda en düşük 1.600 TL'ye satıldı.",
     note="Önceki fiyat son 10 günün en düşük fiyatı değil (2.000 yerine 1.600 TL olmalı). Bilgi kullanıcı beyanında.")
pair("n11", "seller", "indirim_fiyat", "Kaçırmayın! 🛏️", "Kaçırmayın! 🛏️",
     texts_before=[dict(text="BÜYÜK İNDİRİM", y=0.06, size=96, bold=True), dict(text="%50", y=0.15, size=170, bold=True, color="#b3261e"),
                   dict(text="Keten nevresim takımı", y=0.31, size=50), dict(text="şimdi 450 TL", y=0.36, size=60, bold=True)],
     texts_after=[dict(text="Keten nevresim takımı", y=0.06, size=60, bold=True), dict(text="900 TL yerine 450 TL", y=0.14, size=84, bold=True),
                  dict(text="%50 indirim", y=0.24, size=70, bold=True, color="#b3261e"), dict(text="7–13 Aralık 2026", y=0.32, size=50)],
     form=form(900, 450, 7, 13), note="Görselde önceki fiyat ve tarihler yok.")
pair("n12", "seller", "indirim_fiyat", "Hafta sonu fırsatı 🎉", "Hafta sonu fırsatı 🎉", shape="square",
     texts_before=[dict(text="SON 3 GÜN!", y=0.08, size=120, bold=True, color="#b3261e"), dict(text="Mağazada her şey yarı fiyatına", y=0.24, size=58, bold=True)],
     texts_after=[dict(text="11–13 Aralık 2026", y=0.07, size=70, bold=True, color="#b3261e"),
                  dict(text="Mağazadaki tüm ürünlerde %50 indirim", y=0.17, size=54, bold=True),
                  dict(text="Örnek: Mum seti 300 TL yerine 150 TL", y=0.33, size=46)],
     form=form(300, 150, 11, 13), note="Önceki fiyat ve takvim tarihi yok.")
pair("n13", "seller", "indirim_fiyat",
     "Bu hafta sonuna özel! 👜 Omuz çantası 1.500 TL yerine 1.050 TL.",
     "5–6 Aralık 2026 tarihlerine özel 👜 Omuz çantası 1.500 TL yerine 1.050 TL (%30 indirim).",
     form=form(1500, 1050, 5, 6), note="'Bu hafta sonu' takvim tarihi değil; başlangıç ve bitiş tarihi yok.")
pair("n14", "seller", "indirim_fiyat",
     "Stoklar tükenene kadar! ☕ Espresso makinesi 6.000 TL yerine 4.500 TL.",
     "Espresso makinesi 6.000 TL yerine 4.500 TL ☕ 1–20 Aralık 2026 tarihleri arasında, stokla sınırlı: 25 adet.",
     form=form(6000, 4500, 1, 20, limited_stock=True, stock_quantity=25), note="Tarih yok; stok sınırlı ama miktar yok.")
pair("n15", "seller", "indirim_fiyat",
     "Cilt bakımı seansında %40 indirim! 💆 Randevu için DM.",
     "Cilt bakımı seansı 2.000 TL yerine 1.200 TL (%40 indirim) 💆 10–24 Aralık 2026 tarihleri arasında geçerli. Randevu için DM.",
     form=form(2000, 1200, 10, 24, perishable_or_service=True), note="Hizmet indirimi; önceki fiyat ve tarihler yok.")

# ------------------------------------------------------------------ presentation pair (Article 18)

pair("s01", "seller", "sunum", "Yeni yıl kampanyası 📱", "Yeni yıl kampanyası 📱", images=("p4_before.jpg", "p4_after.jpg"),
     image_texts=("Mavikule\n0 faiz, 12 taksit!\n*Seçili kartlarla, 50.000 TL üzeri alışverişlerde geçerlidir.",
                  "Mavikule\nSeçili kartlarla 50.000 TL üzeri alışverişte 0 faiz, 12 taksit"),
     note="Ana vaadi büyük ölçüde sınırlayan koşul çok küçük, silik bir dipnotta.")

# ------------------------------------------------------------------ clean posts

clean("c01", "seller", "Yeni sezon el yapımı seramik kupalar stokta ☕ Fiyat: 350 TL (KDV dahil). Sipariş için DM.")
clean("c02", "seller", "Atölyemizden yeni çıktı: makrome duvar süsü, 60 cm. Fiyatı 480 TL, kargo ücreti 60 TL. Sipariş için DM.")
clean("c03", "seller", "Günün taze pişmiş ekşi mayalı ekmekleri hazır 🍞 Tam buğday 120 TL, çavdar 135 TL. Kadıköy içi teslimat.")
clean("c04", "seller", "El dikimi bez çantalarımıza yeni renkler geldi: hardal, kiremit, zeytin yeşili. 290 TL. Kişiye özel nakış için 80 TL ek ücret alınır.")
clean("c05", "seller", "%100 pamuk bebek tulumu, 0–12 ay bedenleri mevcut 👶 Fiyat: 420 TL.")
clean("c06", "seller", "Mum atölyemizde bu ay yeni koku: incir ve sandal ağacı 🕯️ 180 gr, 260 TL. Stoklarımız her hafta yenilenir.")
clean("c07", "seller", "Kışlık bereler 400 TL yerine 320 TL (%20 indirim) 🧣 3–9 Aralık 2026 tarihleri arasında geçerli.", form=form(400, 320, 3, 9))
clean("c08", "seller", "Stokla sınırlı: 30 adet. Bakır cezve 750 TL yerine 600 TL. 10–16 Aralık 2026.",
      form=form(750, 600, 10, 16, limited_stock=True, stock_quantity=30))
clean("c09", "seller", "Yılbaşı kampanyası 🎄 Kurabiye kutusu 500 TL yerine 425 TL (%15 indirim). 20–31 Aralık 2026.", form=form(500, 425, 20, 31))
clean("c10", "seller", "Pilates stüdyomuzda aralık fırsatı: 8 derslik paket 4.000 TL yerine 3.400 TL (%15 indirim). 1–15 Aralık 2026 tarihleri arasında kayıt olanlar için geçerli.",
      form=form(4000, 3400, 1, 15, perishable_or_service=True))
clean("c11", "creator", "Reklam | @limonkolonya.evi ile iş birliği. Çantamdan eksik etmediğim kolonya bu oldu 🍋 Kokusu ferah, şişesi de çok şık.", brand="@limonkolonya.evi")
clean("c12", "creator", "Tanıtım | @kedipati.petshop ile iş birliği. Pamuk yeni tırmalama tahtasına bayıldı 🐱 Montajı beş dakika sürdü.", brand="@kedipati.petshop")
clean("c13", "creator", "Reklam | Ürünleri bana gönderdiği için @zeytindali.atolye'ye teşekkürler. Zeytinyağlı sabunları iki haftadır kullanıyorum, cildim kurumuyor.",
      brand="@zeytindali.atolye", relation="marka ürünü ücretsiz gönderdi")
clean("c14", "creator", "Tanıtım | @karincakitap ile iş birliği. Bu ayın okuma listem hazır 📚 Üç romanı da bir solukta bitirdim.", brand="@karincakitap")
clean("c15", "seller", "Yeni ürün 🌿 Sipariş için DM.", shape="square",
      texts=[dict(text="Zeytin ağacı kesme tahtası", y=0.07, size=62, bold=True), dict(text="650 TL", y=0.17, size=110, bold=True), dict(text="KDV dahil", y=0.3, size=40)])
clean("c16", "creator", "", shape="story", medium="Instagram hikâyesi", brand="@pambukbulut.tekstil",
      texts=[dict(LABEL, text="Reklam | @pambukbulut.tekstil ile iş birliği"), dict(text="Yeni havlularım geldi", y=0.15, size=80, bold=True)])
clean("c17", "seller", "Kış indirimi 🧶",
      texts=[dict(text="Yün kazak", y=0.06, size=70, bold=True), dict(text="1.200 TL yerine 960 TL", y=0.14, size=80, bold=True),
             dict(text="%20 indirim", y=0.24, size=70, bold=True, color="#b3261e"), dict(text="8–15 Aralık 2026", y=0.32, size=50)],
      form=form(1200, 960, 8, 15))
clean("c18", "seller", "Atölyemiz artık cumartesi günleri de açık! 10.00–18.00 arası bekleriz 🧵")
clean("c19", "seller", "Sipariş üzerine hazırlanan doğum günü pastaları 🎂 8 kişilik 950 TL, 12 kişilik 1.300 TL. En az 2 gün önceden sipariş verilmelidir.")
clean("c20", "creator", "Reklam | @gunesli.bahce ile iş birliği. Balkon bahçeme yeni saksılar geldi 🌱 Drenaj delikleri hazır, toprağı ekleyip dikmeniz yeterli. #balkonbahçesi #saksı",
      medium="Instagram Reels", brand="@gunesli.bahce")


def validate():
    """The computed checks must agree with the labels wherever they can see the difference."""
    problems = []
    for it in ITEMS:
        text = "\n".join(x for x in (it["caption"], it["image_text"]) if x)
        if it["kind"] == "creator":
            ok = B.disclosure_check(it["caption"], it["image_text"], it["brand"])["ok"]
            blind = it["id"] in ("d13_before",)                      # a faint label reads the same as a clear one in text
        else:
            report = D.check(text, it["form"] or {}) if it["form"] else D.check(text, {})
            ok = report["decision"] == "publish" if it["form"] else not report["applies"]
            blind = it["id"] in ("n08_before", "s01_before", "s01_after")   # font size is invisible to text checks
            if it["id"].startswith("s01"):
                continue
        want = it["version"] != "before"
        if ok != want and not blind:
            problems.append((it["id"], "computed check says", "ok" if ok else "fix", "label says", "ok" if want else "fix"))
    return problems


if __name__ == "__main__":
    problems = validate()
    for p in problems:
        print("MISMATCH", *p)
    with open(OUT / "t3.jsonl", "w", encoding="utf-8") as f:
        for it in ITEMS:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    pairs = {it["pair"] for it in ITEMS if it["pair"]}
    print(f"{len(ITEMS)} posts: {len(pairs)} pairs, {sum(it['version'] == 'clean' for it in ITEMS)} clean | "
          f"{len(list(IMG.glob('*.jpg')))} images, {sum(p.stat().st_size for p in IMG.glob('*.jpg')) / 2**20:.1f} MB | {len(problems)} mismatches")
