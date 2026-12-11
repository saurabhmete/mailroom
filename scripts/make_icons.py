"""Draw the app icons (a teal tile with a white envelope) into frontend/public/icons/.

    python scripts/make_icons.py

Drawn at 4x and scaled down, so edges are smooth. The 'maskable' icon keeps the artwork inside the central 80%, because
Android crops adaptive icons to a circle, squircle or rounded square and would otherwise cut the envelope."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "frontend" / "public" / "icons"
TEAL = (15, 118, 110, 255)
WHITE = (255, 255, 255, 255)


def draw(size: int, *, maskable: bool) -> Image.Image:
    s = size * 4
    img = Image.new("RGBA", (s, s), TEAL if maskable else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if not maskable:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=TEAL)
    pad = s * (0.30 if maskable else 0.20)              # margin around the envelope
    left, right = pad, s - pad
    top, bottom = s * 0.50 - (right - left) * 0.34, s * 0.50 + (right - left) * 0.34
    stroke = max(4, int(s * 0.045))
    d.rounded_rectangle([left, top, right, bottom], radius=int(s * 0.04), outline=WHITE, width=stroke)
    flap_y = top + (bottom - top) * 0.62
    flap = [(left + stroke, top + stroke), ((left + right) / 2, flap_y), (right - stroke, top + stroke)]
    d.line(flap, fill=WHITE, width=stroke, joint="curve")
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, maskable in [("icon-192.png", 192, False), ("icon-512.png", 512, False), ("icon-maskable-512.png", 512, True),
                                 ("apple-touch-icon.png", 180, True)]:
        draw(size, maskable=maskable).save(OUT / name, optimize=True)
        print("wrote", OUT / name)
