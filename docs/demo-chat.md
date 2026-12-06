# Demo chat: the candle ad

The Instagram DM and website demos both run this flow through `uyum.channels.handle()`
([MET-29](https://linear.app/meta26isik/issue/MET-29)). The persona is a candle shop
([small-sellers.md](small-sellers.md)). The ad is the one the Board stopped at meeting 363.

## The conversation

The discount checks need no model, so this runs anywhere (see "Run it" below).

> **Satıcı:** Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç.
>
> **Bot:** İndirimden önceki fiyat kaç TL?
> **Satıcı:** 400 TL
>
> **Bot:** İndirimli fiyat kaç TL?
> **Satıcı:** 200
>
> **Bot:** Kampanya hangi tarihler arasında? (ör. 5-12 Aralık)
> **Satıcı:** 5-12 Aralık
>
> **Bot:** Kampanyadan önceki 10 günde, indirimi yaptığınız satış kanalındaki en düşük fiyat kaç TL?
> **Satıcı:** 400
>
> **Bot:** İndirimin dışında kalan ürün var mı? Varsa virgülle yazın, yoksa "yok" yazın.
> **Satıcı:** kokulu mumlar, tütsüler
>
> **Bot:** Sonuç: Düzeltme gerekiyor. Fiyat bilgisi ve indirimli satış reklamları. İlgili madde: Madde 14/1.
>
> Önerilen metin:
> Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç.
> İndirimden önceki fiyat: 400 TL · Kampanya: 5–12 Aralık
> Bu metni yeniden kontrol ettik: sorun kalmadı.
>
> Benzer karar: Vasfi Bilgiç Sebra Home İnşaat, 363. toplantı, durdurma
>
> Bu bir ön kontroldür, hukuki görüş değildir.

## Where each part comes from

| Part of the reply | Comes from |
| --- | --- |
| The five questions, one at a time | `channels/questions.py`, over the Article 14 form ([MET-19](https://linear.app/meta26isik/issue/MET-19)) |
| Verdict and article | `Checker.check()` with the Article 14 checks, `uyum/discount.py` |
| Corrected caption and its re-check | `uyum/fixtext.py` ([MET-20](https://linear.app/meta26isik/issue/MET-20)) |
| Closest Board decision | `uyum/similar.py`, BM25 over `data/cases.jsonl` ([MET-21](https://linear.app/meta26isik/issue/MET-21)) |
| The reply text | `channels/base.py` |

## What to say on stage

- The ad promised 50% off everything, hid two exclusions, and gave no price or dates. The
  corrected caption adds exactly the missing pieces and keeps the seller's own words.
- The re-check is the same Article 14 check run on the new text, not a promise.
- The Board stopped Sebra Home for the same ad. That is the closest decision, found by keywords.

## Run it

```python
from datetime import date
from uyum import serve
from uyum.channels import ChannelInput, handle, answer

cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
checker = serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})   # no model needed
inp = ChannelInput("instagram_dm", rules=["indirim_fiyat"],
                   caption="Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç.")
reply = handle(inp, checker.check)           # reply.question is the next question
answer(inp, reply.question["field"], "400 TL")   # store the seller's message, then call handle() again
```

The website channel does the same over JSON: `uyum.channels.web.respond(payload, checker.check)`.

## Known limits

- **A person's name can stay.** Individuals are hidden ("Şahıs işletmesi") when the Board writes
  them as "Ad SOYAD". A name inside a trade name cannot be told apart, so the demo line shows
  "Vasfi Bilgiç Sebra Home İnşaat". Decide before the pitch whether to show it, or to special-case it.
- **`#reklam @markaadı` is a placeholder** until the channel passes `brand`. Over HTTP, `brand` is
  not wired yet.
- **The disclosure re-check needs the model**, so it only works on the Colab G4 or with a real
  checkpoint. The discount path above does not.
- **Without the campaign form, discount ads still escalate.** A plain, non-discount ad is also sent to
  review for `indirim_fiyat` until the routing in PR #24 is in.
- **Videos are not checked.** The reply says so ([MET-33](https://linear.app/meta26isik/issue/MET-33)).
- **Not yet reviewed by a lawyer:** the template wording and our reading of Article 14.
