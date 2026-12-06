"""Copy the chosen Muse Image mockups to mockups/final/ and build before/after boards (MET-11).

    python scripts/mockup_boards.py

Needs Pillow. Picks are listed in PAIRS below; change them there.
"""

import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "mockups"
RAW, FINAL = ROOT / "raw", ROOT / "final"

# id: (before file, after file, rule line)
PAIRS = {
    "p1": ("p1_before_2.jpg", "p1_after_3.jpg", "Influencer story: missing ad disclosure (Art. 23/A)"),
    "p2": ("p2_before_1.jpg", "p2_after_2.jpg", "Influencer post: disclosure hidden behind \"daha fazla\" (Art. 23/A)"),
    "p3": ("p3_before_1.jpg", "p3_after_2.jpg", "Discount ad: no previous price, dates or stock (Art. 14)"),
    "p4": ("p4_before_1.jpg", "p4_after_1.jpg", "Footnote cancels the main promise (Art. 18)"),
}
SINGLES = {"c1_concept": "c1_concept_3.jpg"}

FONTS = ["C:/Windows/Fonts/arialbd.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size):
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def board(before, after, rule, out, height=1400, pad=60):
    ims = [Image.open(p).convert("RGB") for p in (before, after)]
    ims = [i.resize((round(i.width * height / i.height), height), Image.LANCZOS) for i in ims]
    head, foot = 110, 120
    width = sum(i.width for i in ims) + pad * 3
    canvas = Image.new("RGB", (width, height + head + foot + pad), "white")
    draw = ImageDraw.Draw(canvas)
    x = pad
    for im, label, colour in zip(ims, ("Before: flagged", "After: compliant"), ("#c0392b", "#1e8449")):
        draw.text((x, pad // 2), label, font=font(56), fill=colour)
        canvas.paste(im, (x, head))
        x += im.width + pad
    draw.text((pad, head + height + 30), rule, font=font(44), fill="#222222")
    draw.text((pad, head + height + 90), "Fictional brand. Generated with Muse Image.", font=font(30), fill="#777777")
    canvas.save(out, quality=92)


def main():
    FINAL.mkdir(exist_ok=True)
    for pid, (before, after, rule) in PAIRS.items():
        shutil.copy(RAW / before, FINAL / f"{pid}_before.jpg")
        shutil.copy(RAW / after, FINAL / f"{pid}_after.jpg")
        board(RAW / before, RAW / after, rule, FINAL / f"{pid}_board.jpg")
    for name, src in SINGLES.items():
        shutil.copy(RAW / src, FINAL / f"{name}.jpg")
    print("\n".join(sorted(p.name for p in FINAL.iterdir())))


if __name__ == "__main__":
    main()
