"""Generate the application icon (PNG + ICO) and splash image with Pillow. Run once; outputs are committed."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "docvault" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def icon(size=512):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 6
    for i in range(size):  # vertical gradient
        t = i / size
        col = (int(37 + 22 * t), int(99 - 40 * t), int(235 - 60 * t), 255)
        d.line([(0, i), (size, i)], fill=col)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], r, fill=255)
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    s = size
    shield = [(s * .5, s * .16), (s * .78, s * .26), (s * .76, s * .55), (s * .5, s * .84), (s * .24, s * .55),
              (s * .22, s * .26)]
    d.polygon(shield, fill=(255, 255, 255, 235))
    # document lines inside the shield
    for k, w in enumerate((0.30, 0.26, 0.30, 0.18)):
        y = s * (0.34 + k * 0.08)
        d.rounded_rectangle([s * .35, y, s * (.35 + w), y + s * .035], s * .015, fill=(37, 99, 235, 255))
    # check mark
    d.line([(s * .43, s * .66), (s * .49, s * .72), (s * .61, s * .58)], fill=(34, 197, 94, 255), width=int(s * .045),
           joint="curve")
    return img


def main():
    ic = icon()
    ic.save(ASSETS / "docvault.png")
    ic.save(ROOT / "assets" / "docvault.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    ic.resize((256, 256)).save(ROOT / "assets" / "docvault_256.png")
    sp = Image.new("RGB", (640, 300), (27, 29, 34))
    d = ImageDraw.Draw(sp)
    sp.paste(ic.resize((150, 150)), (40, 75), ic.resize((150, 150)))
    try:
        f1 = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 40)
        f2 = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 16)
    except OSError:
        f1 = f2 = ImageFont.load_default()
    d.text((215, 95), "DocVault AI", fill=(230, 232, 236), font=f1)
    d.text((217, 150), "Intelligent Document Audit, Organisation", fill=(154, 163, 178), font=f2)
    d.text((217, 172), "& Continuous Monitoring System", fill=(154, 163, 178), font=f2)
    d.text((217, 210), "Local · Offline · Human-in-the-loop", fill=(59, 130, 246), font=f2)
    sp.save(ASSETS / "splash.png")
    print("assets written to", ASSETS)


if __name__ == "__main__":
    main()
