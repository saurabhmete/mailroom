"""Render synthetic letters to clean pages, then degrade them into phone-photo-like JPGs.

Usage: python make_letters.py
Writes letters/clean/<id>.png, letters/<id>.jpg, letters/<id>.expected.json
Seeded, so output is reproducible.
"""
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from letters_spec import LETTERS, RECIPIENT

HERE = Path(__file__).parent
OUT = HERE / "letters"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
W, H = 1240, 1754  # A4 at 150 dpi
MARGIN = 150


def font(size, bold=False):
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def wrap(draw, text, fnt, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def render_clean(letter) -> Image.Image:
    img = Image.new("RGB", (W, H), (252, 252, 250))
    d = ImageDraw.Draw(img)
    body_f, small_f, bold_f = font(23), font(18), font(25, bold=True)
    # sender block top right, small sender line above the address window
    y = 90
    for i, line in enumerate(letter["sender"]):
        d.text((W - MARGIN, y), line, font=font(20, bold=(i == 0)), fill=(40, 40, 40), anchor="ra")
        y += 28
    d.text((MARGIN, 270), " · ".join(letter["sender"][:2]), font=small_f, fill=(90, 90, 90))
    y = 310
    for line in RECIPIENT:
        d.text((MARGIN, y), line, font=body_f, fill=(20, 20, 20))
        y += 34
    d.text((W - MARGIN, 470), letter["place_date"], font=body_f, fill=(20, 20, 20), anchor="ra")
    y = 540
    d.text((MARGIN, y), letter["subject"], font=bold_f, fill=(10, 10, 10))
    y += 70
    max_w = W - 2 * MARGIN
    for item in letter["body"]:
        if isinstance(item, tuple):
            _, a, b = item
            d.text((MARGIN + 20, y), a, font=body_f, fill=(20, 20, 20))
            d.text((W - MARGIN - 20, y), b, font=body_f, fill=(20, 20, 20), anchor="ra")
            d.line([(MARGIN + 20, y + 34), (W - MARGIN - 20, y + 34)], fill=(215, 215, 215), width=1)
            y += 44
        else:
            for line in wrap(d, item, body_f, max_w):
                d.text((MARGIN, y), line, font=body_f, fill=(20, 20, 20))
                y += 34
            y += 22
    d.text((W // 2, H - 60), "Seite 1 von 1", font=small_f, fill=(120, 120, 120), anchor="ma")
    return img


def degrade(clean: Image.Image, rng: random.Random) -> Image.Image:
    """Fake a phone photo: desk background, tilt/perspective, uneven light, blur, noise, JPEG."""
    pad = 220
    canvas = Image.new("RGB", (W + 2 * pad, H + 2 * pad), (78 + rng.randint(-15, 15), 62, 48))
    canvas.paste(clean, (pad, pad))
    # perspective warp: shift the four corners a little
    cw, ch = canvas.size
    j = lambda m: rng.uniform(-m, m)
    m = 70
    quad = [(j(m), j(m)), (j(m), ch + j(m)), (cw + j(m), ch + j(m)), (cw + j(m), j(m))]
    warped = canvas.transform((cw, ch), Image.QUAD, [c for p in quad for c in p], Image.BICUBIC, fillcolor=(60, 50, 40))
    warped = warped.rotate(rng.uniform(-3.5, 3.5), resample=Image.BICUBIC, fillcolor=(60, 50, 40))
    arr = np.asarray(warped).astype(np.float32)
    # uneven lighting: linear gradient + a soft shadow band
    yy, xx = np.mgrid[0:ch, 0:cw]
    angle = rng.uniform(0, 2 * np.pi)
    grad = (np.cos(angle) * xx / cw + np.sin(angle) * yy / ch)
    light = 1.0 + 0.22 * (grad - grad.mean())
    shadow_x = rng.uniform(0.2, 0.8) * cw
    light *= 1 - 0.18 * np.exp(-((xx - shadow_x) ** 2) / (2 * (cw * 0.12) ** 2))
    arr *= light[..., None] * rng.uniform(0.82, 1.0)
    arr += np.random.default_rng(rng.randint(0, 10**6)).normal(0, 5, arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.7, 1.4)))
    return img


def main():
    (OUT / "clean").mkdir(parents=True, exist_ok=True)
    for i, letter in enumerate(LETTERS):
        rng = random.Random(1000 + i)
        clean = render_clean(letter)
        clean.save(OUT / "clean" / f"{letter['id']}.png")
        photo = degrade(clean, rng)
        photo.save(OUT / f"{letter['id']}.jpg", quality=72)
        (OUT / f"{letter['id']}.expected.json").write_text(
            json.dumps(letter["expected"], ensure_ascii=False, indent=2), encoding="utf-8")
        print("wrote", letter["id"], photo.size)


if __name__ == "__main__":
    sys.exit(main())
