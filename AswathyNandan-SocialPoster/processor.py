"""Photo and caption preparation for SocialPoster.

Everything here runs locally with Pillow. No API, no internet.
"""
import json
import math
import re
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

try:  # iPhone photos (.heic); optional
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

BASE = Path(__file__).resolve().parent
PLATFORMS = ["instagram", "facebook", "linkedin", "x"]
LABELS = {"instagram": "Instagram", "facebook": "Facebook", "linkedin": "LinkedIn", "x": "X (Twitter)"}


def load_json(name, default):
    path = BASE / name
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(name, data):
    with open(BASE / name, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- photos

def open_photo(path):
    """Open a photo, fix phone rotation, and convert to RGB."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        background = Image.new("RGB", img.size, "white")
        rgba = img.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        img = background
    return img


def smart_crop_box(img, width, height, steps=24):
    """Where to crop the photo to get the shape width:height.

    Picks the busiest part of the photo (most edges: people, buildings, text).
    For tall photos it leans toward the top, where heads and tower tops usually
    are. Returns (left, top, crop_width, crop_height) in photo pixels.
    """
    target_ratio = width / height
    src_w, src_h = img.size
    if src_w / src_h > target_ratio:
        crop_w, crop_h = round(src_h * target_ratio), src_h
    else:
        crop_w, crop_h = src_w, round(src_w / target_ratio)

    # Score candidate windows on a small edge map, for speed.
    scale = 200 / max(src_w, src_h)
    small = img.convert("L").resize((max(1, round(src_w * scale)), max(1, round(src_h * scale))))
    edges = small.filter(ImageFilter.FIND_EDGES)
    sw, sh = round(crop_w * scale), round(crop_h * scale)
    max_x, max_y = max(0, edges.width - sw), max(0, edges.height - sh)

    # One side of the crop always matches the photo, so we only slide along
    # the other side (left-right for wide photos, up-down for tall ones).
    best, best_score = (0, 0), -1.0
    if max_x or max_y:
        for i in range(steps + 1):
            x = round(max_x * i / steps)
            y = round(max_y * i / steps)
            box = (x, y, x + max(1, sw), y + max(1, sh))
            score = ImageStat.Stat(edges.crop(box)).mean[0]
            if max_y:
                score *= 1 - 0.7 * i / steps           # tall photo: strongly prefer the top
            else:
                score *= 1 - 0.3 * abs(i - steps / 2) / steps   # wide photo: prefer the centre
            if score > best_score:
                best_score, best = score, (x, y)

    left = max(0, min(round(best[0] / scale), src_w - crop_w))
    top = max(0, min(round(best[1] / scale), src_h - crop_h))
    return left, top, crop_w, crop_h


def smart_crop(img, width, height):
    """Crop to width:height around the main subject, then resize."""
    left, top, cw, ch = smart_crop_box(img, width, height)
    return img.crop((left, top, left + cw, top + ch)).resize((width, height), Image.LANCZOS)


def crop_to_box(img, box, width, height):
    """Crop using a box chosen by the person: {"x","y","w","h"} as fractions
    (0 to 1) of the photo. The box is forced to the right shape and kept
    inside the photo."""
    src_w, src_h = img.size
    target_ratio = width / height
    bw = max(1.0, float(box["w"]) * src_w)
    bh = bw / target_ratio
    if bh > src_h:
        bh = src_h
        bw = bh * target_ratio
    if bw > src_w:
        bw = src_w
        bh = bw / target_ratio
    cx = (float(box["x"]) + float(box["w"]) / 2) * src_w
    cy = (float(box["y"]) * src_h) + bh / 2
    left = min(max(0, cx - bw / 2), src_w - bw)
    top = min(max(0, cy - bh / 2), src_h - bh)
    region = img.crop((round(left), round(top), round(left + bw), round(top + bh)))
    return region.resize((width, height), Image.LANCZOS)


def box_fraction(img, box):
    left, top, cw, ch = box
    return {"x": left / img.width, "y": top / img.height, "w": cw / img.width, "h": ch / img.height}


def fit_whole(img, width, height, background="blur"):
    """Show the whole photo, nothing cut off. The empty space around it is
    filled with a soft blurred copy of the photo, or a plain colour."""
    img_ratio = img.width / img.height
    if img_ratio > width / height:
        w, h = width, max(1, round(width / img_ratio))
    else:
        w, h = max(1, round(height * img_ratio)), height
    if background == "blur":
        small = smart_crop(img, max(1, width // 8), max(1, height // 8))
        canvas = small.filter(ImageFilter.GaussianBlur(6)).resize((width, height), Image.BILINEAR)
        canvas = Image.blend(canvas, Image.new("RGB", (width, height), "white"), 0.25)
    else:
        canvas = Image.new("RGB", (width, height), background)
    canvas.paste(img.resize((w, h), Image.LANCZOS), ((width - w) // 2, (height - h) // 2))
    return canvas


def fit_photo(img, width, height, fit="fill"):
    """fill: crop to fill the space.  whole: whole photo, blurred edges.
    whole_white: whole photo, white edges."""
    if fit == "whole":
        return fit_whole(img, width, height, "blur")
    if fit == "whole_white":
        return fit_whole(img, width, height, "white")
    return smart_crop(img, width, height)


COLLAGE_LAYOUTS = {
    "auto": "Auto (best fit for these photos)",
    "grid": "Grid",
    "row": "Side by side",
    "column": "Stacked (one above the other)",
    "big_left": "One big on the left, rest on the right",
    "big_top": "One big on top, rest below",
}
FIT_MODES = {
    "fill": "Crop to fill the space",
    "whole": "Show whole photo (blurred edges)",
    "whole_white": "Show whole photo (white edges)",
}


def _rows_cells(x, y, w, h, n, cols, gap):
    """n cells in rows of `cols`; a shorter last row is stretched to full width."""
    rows = math.ceil(n / cols)
    ch = (h - gap * (rows - 1)) / rows
    cells = []
    for r in range(rows):
        in_row = min(cols, n - r * cols)
        cw = (w - gap * (in_row - 1)) / in_row
        for c in range(in_row):
            cells.append((round(x + c * (cw + gap)), round(y + r * (ch + gap)), round(cw), round(ch)))
    return cells


def _layout_cells(layout, n, width, height, gap):
    if n == 1:
        return [(0, 0, width, height)]
    if layout == "row":
        return _rows_cells(0, 0, width, height, n, n, gap)
    if layout == "column":
        return _rows_cells(0, 0, width, height, n, 1, gap)
    if layout in ("big_left", "big_top"):
        rest = n - 1
        if layout == "big_left":
            big_w = round((width - gap) * 0.6)
            side_cols = 1 if rest <= 3 else 2
            return [(0, 0, big_w, height)] + _rows_cells(big_w + gap, 0, width - big_w - gap, height, rest, side_cols, gap)
        big_h = round((height - gap) * 0.6)
        below_cols = rest if rest <= 4 else math.ceil(rest / 2)
        return [(0, 0, width, big_h)] + _rows_cells(0, big_h + gap, width, height - big_h - gap, rest, below_cols, gap)
    # grid
    cols = math.ceil(math.sqrt(n))
    return _rows_cells(0, 0, width, height, n, cols, gap)


def _crop_loss(images, cells):
    """How badly the photos' shapes match their cells (0 = perfect)."""
    return sum(abs(math.log((w / h) / (img.width / img.height))) for img, (_, _, w, h) in zip(images, cells))


def best_layout(images, width, height, gap=8):
    """Try every arrangement and pick the one that cuts the least off the photos."""
    n = len(images)
    candidates = []
    for cols in range(1, n + 1):
        candidates.append(_rows_cells(0, 0, width, height, n, cols, gap))
    if n >= 3:
        candidates.append(_layout_cells("big_left", n, width, height, gap))
        candidates.append(_layout_cells("big_top", n, width, height, gap))
    return min(candidates, key=lambda cells: _crop_loss(images, cells))


def collage(images, width, height, layout="auto", fit="fill", gap=8, background="white"):
    """Arrange several photos into one image of the given size."""
    if len(images) == 1:
        return fit_photo(images[0], width, height, fit)
    if layout == "auto":
        cells = best_layout(images, width, height, gap)
    else:
        cells = _layout_cells(layout, len(images), width, height, gap)
    canvas = Image.new("RGB", (width, height), background)
    for img, (x, y, w, h) in zip(images, cells):
        canvas.paste(fit_photo(img, w, h, fit), (x, y))
    return canvas


def plan_slides(count, groups, max_images):
    """Decide what each slide is: one photo, or several photos as a collage.

    count       number of photos, in upload order
    groups      {photo position (0-based): collage name}, e.g. {2: "A", 3: "A", 7: "B"}.
                Photos not listed are posted as they are.
    max_images  most slides the platform allows

    Returns (slides, note). Each slide is a list of photo positions.
    Each collage appears where its first photo was. If there are still too
    many slides, the first ones stay as they are and the rest are joined into
    one collage at the end, so no photo is left out.
    """
    members = {}
    for i in sorted(groups):
        if 0 <= i < count and groups[i]:
            members.setdefault(groups[i], []).append(i)
    slides = []
    for i in range(count):
        name = groups.get(i)
        if name and name in members:
            if members[name][0] == i:
                slides.append(members[name])
        else:
            slides.append([i])

    note = None
    if len(slides) > max_images:
        keep = slides[:max_images - 1]
        rest = [i for slide in slides[max_images - 1:] for i in slide]
        slides = keep + [rest]
        note = (f"This platform allows {max_images} slides, so the last {len(rest)} "
                f"photos were combined into one collage at the end.")
    return slides, note


def render_slide(images, info, width, height):
    """Make one slide image from its settings (see prepare_photos)."""
    photos = [images[i] for i in info["photos"]]
    if len(photos) == 1:
        if info.get("fit", "fill") == "fill" and info.get("crop"):
            return crop_to_box(photos[0], info["crop"], width, height)
        return fit_photo(photos[0], width, height, info.get("fit", "fill"))
    return collage(photos, width, height, info.get("layout", "auto"), info.get("fit", "fill"))


def prepare_photos(photo_paths, platform, settings, groups, out_dir, collage_options=None, single_fit="fill"):
    """Write the photos for one platform.

    Returns (file names, notes, slides, slide_info). slide_info keeps, for each
    slide, what it was made from (photos, fit, crop box or collage layout), so
    it can be adjusted and remade later from the preview page.

    collage_options  {collage name: {"layout": ..., "fit": ...}}
    single_fit       how photos that are not in a collage are fitted
    """
    collage_options = collage_options or {}
    width, height = settings["size"]
    images = [open_photo(p) for p in photo_paths]
    out_dir.mkdir(parents=True, exist_ok=True)

    slides, note = plan_slides(len(images), groups, settings["max_images"])
    notes = [note] if note else []
    written, slide_info = [], []
    for n, slide in enumerate(slides, start=1):
        if len(slide) == 1:
            img = images[slide[0]]
            info = {"name": f"{n:02d}.jpg", "photos": slide, "fit": single_fit, "crop": None}
            if single_fit == "fill":
                info["crop"] = box_fraction(img, smart_crop_box(img, width, height))
            if min(img.width / width, img.height / height) < 0.5 and max(img.width, img.height) < 800:
                notes.append(f"Photo {slide[0] + 1} is small ({img.width}×{img.height} pixels), so it may look "
                             f"blurry. A larger copy of it would look sharper.")
        else:
            same = all(groups.get(i) == groups.get(slide[0]) for i in slide)
            opts = collage_options.get(groups.get(slide[0]), {}) if same else {}
            info = {"name": f"{n:02d}_collage.jpg", "photos": slide,
                    "layout": opts.get("layout", "auto"), "fit": opts.get("fit", "fill")}
        render_slide(images, info, width, height).save(out_dir / info["name"], "JPEG", quality=90, optimize=True)
        written.append(info["name"])
        slide_info.append(info)
    # The same small photo would be reported once per platform; keep one note each.
    return written, list(dict.fromkeys(notes)), slides, slide_info


# ---------------------------------------------------------------- captions

PLACEHOLDER = re.compile(r"@\{([^}]+)\}")


def handle_for(person, platform):
    """The way to mention a person on a platform: @handle, or their plain name."""
    handle = (person.get(platform) or "").strip().lstrip("@")
    return f"@{handle}" if handle else person["name"]


def find_person(contacts, key):
    key = key.strip().lower()
    for person in contacts:
        if person["id"].lower() == key or person["name"].lower() == key:
            return person
    return None


def clean_hashtags(text):
    tags = []
    for word in re.split(r"[\s,]+", text or ""):
        word = word.strip().lstrip("#")
        if word:
            tags.append("#" + re.sub(r"[^\w]", "", word))
    return [t for t in tags if len(t) > 1]


def x_length(text):
    """Approximate X's character count: links count as 23, emoji as 2."""
    text = re.sub(r"https?://\S+", "x" * 23, text)
    return sum(2 if ord(ch) > 0x2FFF else 1 for ch in text)


def build_caption(platform, caption, hashtags, tagged_ids, contacts, settings):
    """Return (caption_text, notes) for one platform."""
    notes = []

    def replace(match):
        person = find_person(contacts, match.group(1))
        if not person:
            notes.append(f"Unknown person '{match.group(1)}' left as plain text.")
            return match.group(1)
        return handle_for(person, platform)

    body = PLACEHOLDER.sub(replace, caption.strip())

    # People ticked in "Tag people" who aren't already mentioned in the text.
    in_text = {m.group(1).strip().lower() for m in PLACEHOLDER.finditer(caption)}
    extra = []
    for pid in tagged_ids:
        person = find_person(contacts, pid)
        if person and person["id"].lower() not in in_text and person["name"].lower() not in in_text:
            extra.append(handle_for(person, platform))
    mentions = ("With " + ", ".join(extra)) if extra else ""

    tags = clean_hashtags(hashtags)
    limit_tags = settings.get("max_hashtags")
    if limit_tags is not None and len(tags) > limit_tags:
        notes.append(f"Only the first {limit_tags} hashtags kept ({platform} limit).")
        tags = tags[:limit_tags]

    def assemble(b, m, t):
        parts = [b]
        if m:
            parts.append(m)
        if t:
            parts.append(" ".join(t))
        return "\n\n".join(p for p in parts if p)

    text = assemble(body, mentions, tags)
    limit = settings["caption_limit"]
    count = x_length if platform == "x" else len

    if count(text) > limit:
        # First drop hashtags from the end, then shorten the body.
        before = len(tags)
        while tags and count(assemble(body, mentions, tags)) > limit:
            tags.pop()
        if count(assemble(body, mentions, tags)) > limit:
            room = limit - count(assemble("", mentions, tags)) - (2 if (mentions or tags) else 0) - 1
            short = body
            while short and count(short) > room:
                short = short[:-1]
            body = short.rstrip() + "…"
        text = assemble(body, mentions, tags)
        if len(tags) < before:
            notes.append(f"Removed {before - len(tags)} hashtag(s) to make room.")
        notes.append(f"Shortened to fit the {limit}-character limit. Please check it reads well.")
    return text, notes


def instagram_photo_tags(tag_photos, contacts, slides):
    """Tags placed on the Instagram photos (used for one-click posting in Phase 2).

    tag_photos  {person id: uploaded photo position (0-based)} for each tagged person
    slides      the Instagram slides, as returned by prepare_photos

    Each person is tagged on the slide that holds their photo. People on the
    same slide are spread along its lower part; positions can be adjusted in
    tags.json before posting.
    """
    by_slide = {}
    for pid, photo in tag_photos.items():
        person = find_person(contacts, pid)
        if not person or not (person.get("instagram") or "").strip():
            continue
        slide = next((n for n, s in enumerate(slides, start=1) if photo in s), 1)
        by_slide.setdefault(slide, []).append(person)
    tags = []
    for slide, people in sorted(by_slide.items()):
        for i, person in enumerate(people):
            tags.append({
                "photo": slide,
                "username": person["instagram"].strip().lstrip("@"),
                "x": round((i + 1) / (len(people) + 1), 2),
                "y": 0.85,
            })
    return tags
