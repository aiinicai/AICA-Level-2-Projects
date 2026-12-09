"""Generate assets/icon.ico (run once; the result is committed). Pillow only."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def draw(size: int) -> Image.Image:
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((s * 0.04, s * 0.04, s * 0.96, s * 0.96), radius=s * 0.2, fill=(31, 78, 121, 255))
    w = s * 0.17
    c = s / 2
    d.rounded_rectangle((c - w / 2, s * 0.2, c + w / 2, s * 0.8), radius=w / 3, fill=(255, 255, 255, 255))     # medical cross
    d.rounded_rectangle((s * 0.2, c - w / 2, s * 0.8, c + w / 2), radius=w / 3, fill=(255, 255, 255, 255))
    pts = [(s * 0.22, s * 0.86), (s * 0.4, s * 0.72), (s * 0.55, s * 0.8), (s * 0.78, s * 0.6)]               # trend line
    d.line(pts, fill=(143, 209, 158, 255), width=int(s * 0.04), joint="curve")
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "assets"
    out.mkdir(exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    draw(256).save(out / "icon.ico", sizes=[(n, n) for n in sizes])
    draw(256).save(out / "icon.png")
    print("wrote", out / "icon.ico")
