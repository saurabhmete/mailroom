"""Draw the demo letters as page images (run on the host: needs Pillow and the DejaVu fonts).
    python tools/demo/make_letters.py            -> tools/demo/out/<key>.jpg"""
import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from demo import ADDRESS, Letter, build, de  # noqa: E402

F, B = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font = lambda size, bold=False: ImageFont.truetype(B if bold else F, size)  # noqa: E731


def draw(letter: Letter, path: Path) -> None:
    im = Image.new("RGB", (1240, 1754), (252, 251, 248))
    d = ImageDraw.Draw(im)
    d.text((100, 90), letter.sender, font=font(34, True), fill=letter.accent)
    d.text((100, 135), letter.sender_line, font=font(19), fill=(70, 70, 70))
    d.line((100, 175, 1140, 175), fill=letter.accent, width=3)
    y = 260
    for line in ADDRESS:
        d.text((100, y), line, font=font(26), fill="black")
        y += 38
    d.text((1140, 260), f"Musterstadt, {de(letter.letter_date)}", font=font(24), fill="black", anchor="ra")
    d.text((1140, 300), letter.ref, font=font(22), fill=(70, 70, 70), anchor="ra")
    d.text((100, 520), letter.subject, font=font(30, True), fill="black")
    y = 590
    for line in letter.body:
        d.text((100, y), line, font=font(24), fill="black")
        y += 38
    d.line((100, 1640, 1140, 1640), fill=(160, 160, 160), width=1)
    d.text((100, 1655), "MUSTERBRIEF – frei erfunden, nur zum Testen. Keine echte Behörde, keine echten Daten.", font=font(17), fill=(120, 120, 120))
    if letter.blurry:
        im = im.filter(ImageFilter.GaussianBlur(7))
    im.save(path, "JPEG", quality=88)


if __name__ == "__main__":
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    for letter in build(date.today()):
        draw(letter, out / f"{letter.key}.jpg")
        print("wrote", out / f"{letter.key}.jpg")
