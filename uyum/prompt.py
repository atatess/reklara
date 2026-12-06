"""The one prompt every stage shares: zero-shot readout, probe, LoRA and serving.

Changing the wording here changes what the adapter was trained on, so retrain
after editing.
"""

from __future__ import annotations

from .rules import rule_card

YES, NO = "EVET", "HAYIR"

SYSTEM = (
    "Sen Uyum'sun: Türkiye'de yayınlanacak ticari reklamları Ticari Reklam ve Haksız "
    "Ticari Uygulamalar Yönetmeliği'ne göre denetleyen bir karar modelisin. "
    f"Sana bir kural ve bir reklam verilir. Yalnızca {YES} ya da {NO} yaz."
)

AD_CHAR_LIMIT = 2500


def _clip(s: str, n: int) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def user_text(example: dict) -> str:
    """example needs: rule, and any of medium, ad_description, ad_text."""
    lines = ["KURAL", rule_card(example["rule"]), "", "REKLAM"]
    if example.get("medium"):
        lines.append(f"Mecra: {example['medium']}")
    if example.get("ad_description"):
        lines.append(f"Tanım: {_clip(example['ad_description'], 600)}")
    if example.get("ad_text"):
        lines.append(f"İçerik: {_clip(example['ad_text'], AD_CHAR_LIMIT)}")
    if example.get("ocr_text"):
        lines.append(f"Görselden okunan metin: {_clip(example['ocr_text'], AD_CHAR_LIMIT)}")
    if example.get("image"):
        lines.append("Reklam görseli ektedir.")
    lines += ["", f"SORU: Bu reklam yukarıdaki kuralı ihlal ediyor mu? Yalnızca {YES} ya da {NO} yaz."]
    return "\n".join(lines)


def messages(example: dict) -> list[dict]:
    content = []
    if example.get("image"):
        content.append({"type": "image"})
    content.append({"type": "text", "text": user_text(example)})
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": content},
    ]
