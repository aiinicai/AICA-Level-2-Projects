"""Line icons for the sidebar / cards (drawn at 4x, downsampled for smooth edges)."""
import math, os, sys
import cairocffi as cairo
from PIL import Image
import numpy as np

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
K = 4                     # supersampling
COLORS = {"muted": "#8592AB", "accent": "#06B6D4", "white": "#FFFFFF"}


def render(name, draw, size=22, colors=("muted", "accent")):
    for cname in colors:
        px = size * K
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
        c = cairo.Context(s)
        c.scale(px / 24, px / 24)                 # draw on a 24-unit grid
        h = COLORS[cname].lstrip("#")
        rgb = tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        c.set_source_rgb(*rgb)
        c.set_line_width(1.9)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        draw(c)
        arr = np.frombuffer(bytes(s.get_data()), np.uint8).reshape(px, px, 4).astype(np.float32)
        a = arr[..., 3:4] / 255
        rgbv = np.where(a > 0, arr[..., :3] / np.maximum(a, 1e-6), 0)
        img = np.concatenate([rgbv[..., ::-1], arr[..., 3:4]], axis=2).clip(0, 255).astype(np.uint8)
        Image.fromarray(img, "RGBA").resize((size, size), Image.LANCZOS).save(f"{OUT}/{name}_{cname}.png")


def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    c.close_path()


def merge(c):
    c.move_to(6, 3); c.line_to(6, 9); c.curve_to(6, 13, 12, 13, 12, 17); c.line_to(12, 21)
    c.move_to(18, 3); c.line_to(18, 9); c.curve_to(18, 13, 12, 13, 12, 17)
    c.stroke()
    c.move_to(9, 18.5); c.line_to(12, 21.5); c.line_to(15, 18.5); c.stroke()


def split(c):
    c.move_to(12, 3); c.line_to(12, 7); c.curve_to(12, 11, 6, 11, 6, 15); c.line_to(6, 21)
    c.move_to(12, 7); c.curve_to(12, 11, 18, 11, 18, 15); c.line_to(18, 21)
    c.stroke()
    for x in (6, 18):
        c.move_to(x - 2.6, 18.6); c.line_to(x, 21.2); c.line_to(x + 2.6, 18.6); c.stroke()


def redact(c):
    c.move_to(12, 2.6)
    c.curve_to(15, 4.4, 17.5, 5, 20, 5.2)
    c.curve_to(20, 13, 17.5, 18.5, 12, 21.4)
    c.curve_to(6.5, 18.5, 4, 13, 4, 5.2)
    c.curve_to(6.5, 5, 9, 4.4, 12, 2.6)
    c.close_path(); c.stroke()
    rrect(c, 7.6, 10.2, 8.8, 3.4, 1.1); c.fill()


def compress(c):
    for (x0, y0, x1, y1, hx, hy) in ((3, 3, 9.5, 9.5, -1, -1), (21, 21, 14.5, 14.5, 1, 1),
                                     (21, 3, 14.5, 9.5, 1, -1), (3, 21, 9.5, 14.5, -1, 1)):
        c.move_to(x0, y0); c.line_to(x1, y1); c.stroke()
        c.move_to(x1 + hx * 0, y1 + hy * 4.5); c.line_to(x1, y1); c.line_to(x1 + hx * 4.5, y1); c.stroke()


def excel(c):
    rrect(c, 3, 4, 18, 16, 2.6); c.stroke()
    c.move_to(3, 9.3); c.line_to(21, 9.3)
    c.move_to(3, 14.6); c.line_to(21, 14.6)
    c.move_to(9.5, 4); c.line_to(9.5, 20)
    c.stroke()


def doc(c):
    c.move_to(6, 2.5); c.line_to(14, 2.5); c.line_to(19, 7.5); c.line_to(19, 21.5)
    c.line_to(6, 21.5); c.close_path(); c.stroke()
    c.move_to(14, 2.5); c.line_to(14, 7.5); c.line_to(19, 7.5); c.stroke()
    for y in (12, 15.5):
        c.move_to(9, y); c.line_to(16, y); c.stroke()


def lock(c):
    rrect(c, 5, 10.5, 14, 10.5, 2.2); c.stroke()
    c.move_to(8, 10.5); c.line_to(8, 7.5); c.arc(12, 7.5, 4, math.pi, 0); c.line_to(16, 10.5); c.stroke()


def pages(c):
    for (x, y) in ((3.5, 3.5), (13, 3.5), (3.5, 13), (13, 13)):
        rrect(c, x, y, 7.5, 7.5, 1.6); c.stroke()


def protect(c):
    rrect(c, 4.5, 10.5, 15, 10.5, 2.4); c.stroke()
    c.move_to(8, 10.5); c.line_to(8, 7.6); c.arc(12, 7.6, 4, math.pi, 0); c.line_to(16, 10.5); c.stroke()
    c.arc(12, 15.2, 1.5, 0, 2 * math.pi); c.fill()
    c.move_to(12, 16); c.line_to(12, 18.2); c.stroke()


def stamp(c):
    c.arc(12, 5.6, 2.8, 0, 2 * math.pi); c.stroke()
    c.move_to(10.6, 8.2); c.line_to(10.2, 12.4); c.move_to(13.4, 8.2); c.line_to(13.8, 12.4); c.stroke()
    rrect(c, 4.5, 12.4, 15, 4.8, 1.6); c.stroke()
    c.move_to(5, 20.4); c.line_to(19, 20.4); c.stroke()


render("pages", pages)
render("protect", protect)
render("stamp", stamp)
render("merge", merge)
render("split", split)
render("redact", redact)
render("compress", compress)
render("excel", excel)
render("doc", doc, size=34, colors=("accent",))
render("lock", lock, size=14, colors=("muted",))
print(sorted(os.listdir(OUT)))
