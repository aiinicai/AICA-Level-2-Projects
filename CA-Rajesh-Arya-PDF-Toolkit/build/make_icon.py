"""Draw the PDF Toolkit app icon (1024 px, macOS squircle) and export PNGs + .icns."""
import math, os, sys
import cairocffi as cairo
from PIL import Image, ImageFilter, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "icon"
os.makedirs(OUT, exist_ok=True)
S = 1024
FONT = "/usr/share/fonts/truetype/google-fonts/ofl/firasans/FiraSans-Black.ttf"


def surface():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    return s, cairo.Context(s)


def to_pil(surf):
    buf = surf.get_data()
    img = Image.frombuffer("RGBA", (S, S), bytes(buf), "raw", "BGRA", 0, 1)
    # cairo uses premultiplied alpha - undo it
    r, g, b, a = img.split()
    import numpy as np
    arr = np.asarray(img).astype("float32")
    alpha = arr[..., 3:4] / 255.0
    arr[..., :3] = np.where(alpha > 0, arr[..., :3] / np.maximum(alpha, 1e-6), 0)
    return Image.fromarray(arr.clip(0, 255).astype("uint8"), "RGBA")


def squircle(ctx, cx, cy, r, n=5.0, steps=720):
    for i in range(steps + 1):
        t = 2 * math.pi * i / steps
        c, s = math.cos(t), math.sin(t)
        x = cx + r * math.copysign(abs(c) ** (2 / n), c)
        y = cy + r * math.copysign(abs(s) ** (2 / n), s)
        (ctx.move_to if i == 0 else ctx.line_to)(x, y)
    ctx.close_path()


def rounded_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def hexrgb(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def shadow_layer(draw_fn, blur, offset=(0, 0), alpha=0.5):
    s, c = surface()
    c.translate(*offset)
    draw_fn(c)
    c.set_source_rgba(0, 0, 0, alpha)
    c.fill()
    return to_pil(s).filter(ImageFilter.GaussianBlur(blur))


CX = CY = 512
R = 412                                     # 824 px squircle, Apple's icon grid

canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
canvas.alpha_composite(shadow_layer(lambda c: squircle(c, CX, CY, R), 14, (0, 12), 0.35))

# ---- background tile -------------------------------------------------------
s, c = surface()
squircle(c, CX, CY, R)
c.clip()
g = cairo.LinearGradient(150, 120, 880, 930)
g.add_color_stop_rgba(0, *hexrgb("#2B2178"))
g.add_color_stop_rgba(0.55, *hexrgb("#121638"))
g.add_color_stop_rgba(1, *hexrgb("#060914"))
c.set_source(g)
c.paint()
for (x, y, rad, col, a) in ((790, 230, 460, "#22D3EE", 0.42), (210, 880, 430, "#D946EF", 0.30),
                            (520, 520, 520, "#3B82F6", 0.10)):
    rg = cairo.RadialGradient(x, y, 0, x, y, rad)
    rg.add_color_stop_rgba(0, *hexrgb(col, a))
    rg.add_color_stop_rgba(1, *hexrgb(col, 0))
    c.set_source(rg)
    c.paint()
# fine tech grid
c.set_line_width(1.2)
for k in range(100, 940, 48):
    c.set_source_rgba(*hexrgb("#7DD3FC", 0.055))
    c.move_to(k, 80); c.line_to(k, 944); c.move_to(80, k); c.line_to(944, k)
    c.stroke()
# circuit traces with nodes
c.set_line_width(4)
for path in (((780, 860), (780, 790), (850, 790), (850, 700)),
             ((700, 900), (700, 830), (640, 830)),
             ((180, 300), (240, 300), (240, 230), (300, 230))):
    c.set_source_rgba(*hexrgb("#22D3EE", 0.32))
    c.move_to(*path[0])
    for p in path[1:]:
        c.line_to(*p)
    c.stroke()
    for p in (path[0], path[-1]):
        c.arc(p[0], p[1], 8, 0, 2 * math.pi)
        c.set_source_rgba(*hexrgb("#67E8F9", 0.55))
        c.fill()
# glassy rim
c.reset_clip()
squircle(c, CX, CY, R - 2)
rim = cairo.LinearGradient(0, 100, 0, 924)
rim.add_color_stop_rgba(0, 1, 1, 1, 0.38)
rim.add_color_stop_rgba(0.35, 1, 1, 1, 0.06)
rim.add_color_stop_rgba(1, 1, 1, 1, 0.12)
c.set_source(rim)
c.set_line_width(4)
c.stroke()
canvas.alpha_composite(to_pil(s))

# ---- document ----------------------------------------------------------------
X0, Y0, W, H, FOLD, RAD = 300, 196, 424, 560, 118, 34
X1, Y1 = X0 + W, Y0 + H


def doc_path(c, dx=0, dy=0):
    x0, y0, x1, y1 = X0 + dx, Y0 + dy, X1 + dx, Y1 + dy
    c.new_sub_path()
    c.move_to(x0 + RAD, y0)
    c.line_to(x1 - FOLD, y0)
    c.line_to(x1, y0 + FOLD)
    c.line_to(x1, y1 - RAD)
    c.arc(x1 - RAD, y1 - RAD, RAD, 0, math.pi / 2)
    c.line_to(x0 + RAD, y1)
    c.arc(x0 + RAD, y1 - RAD, RAD, math.pi / 2, math.pi)
    c.line_to(x0, y0 + RAD)
    c.arc(x0 + RAD, y0 + RAD, RAD, math.pi, 3 * math.pi / 2)
    c.close_path()


canvas.alpha_composite(shadow_layer(doc_path, 26, (0, 22), 0.55))
s, c = surface()
doc_path(c)
paper = cairo.LinearGradient(0, Y0, 0, Y1)
paper.add_color_stop_rgba(0, *hexrgb("#FFFFFF"))
paper.add_color_stop_rgba(1, *hexrgb("#E4EAF5"))
c.set_source(paper)
c.fill_preserve()
c.save()
c.clip()
# text lines
lines = [(0, 0.78), (1, 0.62), (3, 0.70), (4, 0.48)]
for row, frac in lines:
    y = Y0 + 150 + row * 58
    rounded_rect(c, X0 + 58, y, (W - 116) * frac, 20, 10)
    c.set_source_rgba(*hexrgb("#C3CCDD"))
    c.fill()
# redaction bar (row 2)
ry = Y0 + 150 + 2 * 58 - 6
rounded_rect(c, X0 + 58, ry, (W - 116) * 0.88, 32, 8)
c.set_source_rgba(*hexrgb("#0B1020"))
c.fill()
# laser scan band
sy = Y0 + 308
band = cairo.LinearGradient(0, sy - 150, 0, sy)
band.add_color_stop_rgba(0, *hexrgb("#22D3EE", 0))
band.add_color_stop_rgba(1, *hexrgb("#22D3EE", 0.30))
c.rectangle(X0, sy - 150, W, 150)
c.set_source(band)
c.fill()
c.restore()
# fold
c.new_sub_path()
c.move_to(X1 - FOLD, Y0)
c.line_to(X1 - FOLD, Y0 + FOLD - 22)
c.arc_negative(X1 - FOLD + 22, Y0 + FOLD - 22, 22, math.pi, math.pi / 2)
c.line_to(X1, Y0 + FOLD)
c.close_path()
fold = cairo.LinearGradient(X1 - FOLD, Y0 + FOLD, X1 - FOLD / 2, Y0 + FOLD / 2)
fold.add_color_stop_rgba(0, *hexrgb("#B8C3D9"))
fold.add_color_stop_rgba(1, *hexrgb("#F5F8FD"))
c.set_source(fold)
c.fill()
canvas.alpha_composite(to_pil(s))

# laser line with glow
def laser(c):
    c.rectangle(X0 - 40, sy - 5, W + 80, 10)

glow = shadow_layer(laser, 16, (0, 0), 1.0)
gl = Image.new("RGBA", (S, S), (34, 211, 238, 0))
gl.putalpha(glow.split()[3].point(lambda v: int(v * 0.95)))
canvas.alpha_composite(gl)
s, c = surface()
lg = cairo.LinearGradient(X0 - 40, 0, X1 + 40, 0)
lg.add_color_stop_rgba(0, *hexrgb("#22D3EE", 0))
lg.add_color_stop_rgba(0.15, *hexrgb("#A5F3FC", 1))
lg.add_color_stop_rgba(0.85, *hexrgb("#A5F3FC", 1))
lg.add_color_stop_rgba(1, *hexrgb("#22D3EE", 0))
c.rectangle(X0 - 40, sy - 3, W + 80, 6)
c.set_source(lg)
c.fill()
canvas.alpha_composite(to_pil(s))

# ---- PDF badge -----------------------------------------------------------------
BX, BY, BW, BH, BR = 214, 560, 404, 156, 40
canvas.alpha_composite(shadow_layer(lambda c: rounded_rect(c, BX, BY, BW, BH, BR), 20, (0, 16), 0.5))
s, c = surface()
rounded_rect(c, BX, BY, BW, BH, BR)
bg = cairo.LinearGradient(BX, BY, BX + BW, BY + BH)
bg.add_color_stop_rgba(0, *hexrgb("#FF2D55"))
bg.add_color_stop_rgba(1, *hexrgb("#FF7A2F"))
c.set_source(bg)
c.fill_preserve()
hl = cairo.LinearGradient(0, BY, 0, BY + BH)
hl.add_color_stop_rgba(0, 1, 1, 1, 0.28)
hl.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
c.set_source(hl)
c.fill()
canvas.alpha_composite(to_pil(s))
txt = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(txt)
font = ImageFont.truetype(FONT, 124)
l, t, r, b = d.textbbox((0, 0), "PDF", font=font)
tx = BX + (BW - (r - l)) / 2 - l
ty = BY + (BH - (b - t)) / 2 - t
d.text((tx + 2, ty + 5), "PDF", font=font, fill=(120, 0, 30, 110))
d.text((tx, ty), "PDF", font=font, fill=(255, 255, 255, 255))
canvas.alpha_composite(txt)

# ---- sparkles ------------------------------------------------------------------
s, c = surface()
for (x, y, k, a) in ((236, 236, 30, 0.95), (196, 318, 15, 0.7), (790, 470, 20, 0.85)):
    c.move_to(x, y - k)
    c.curve_to(x + k * 0.12, y - k * 0.12, x + k * 0.12, y - k * 0.12, x + k, y)
    c.curve_to(x + k * 0.12, y + k * 0.12, x + k * 0.12, y + k * 0.12, x, y + k)
    c.curve_to(x - k * 0.12, y + k * 0.12, x - k * 0.12, y + k * 0.12, x - k, y)
    c.curve_to(x - k * 0.12, y - k * 0.12, x - k * 0.12, y - k * 0.12, x, y - k)
    c.set_source_rgba(*hexrgb("#E0FBFF", a))
    c.fill()
canvas.alpha_composite(to_pil(s))

canvas.save(f"{OUT}/icon_1024.png")
for size in (512, 256, 128, 64, 44, 32):
    canvas.resize((size, size), Image.LANCZOS).save(f"{OUT}/icon_{size}.png")
canvas.save(f"{OUT}/AppIcon.icns", sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)])
chk = Image.open(f"{OUT}/AppIcon.icns")
print("icns sizes:", sorted(chk.info.get("sizes", [])), "ok")
