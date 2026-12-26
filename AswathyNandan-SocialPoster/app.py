"""SocialPoster: prepare one post for Instagram, Facebook, LinkedIn and X.

Run with start.bat (Windows) or:  python app.py
Then open http://127.0.0.1:5000 in your browser. It only runs on this computer.
"""
import io
import json
import os
import secrets
import re
import subprocess
import sys
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from threading import Timer

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, send_from_directory, url_for
from werkzeug.utils import secure_filename

import processor as p
import publisher as pub

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"
UPLOADS = BASE / "uploads"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB per post


def settings():
    return p.load_json("config.json", {})


def contacts():
    if not (BASE / "contacts.json").exists():
        return p.load_json("contacts.example.json", [])
    return p.load_json("contacts.json", [])


@app.route("/")
def index():
    cfg = settings()
    return render_template("index.html", contacts=contacts(), platforms=p.PLATFORMS,
                           labels=p.LABELS, cfg=cfg["platforms"], layouts=p.COLLAGE_LAYOUTS, fits=p.FIT_MODES)


@app.route("/prepare", methods=["POST"])
def prepare():
    cfg = settings()["platforms"]
    people = contacts()
    caption = request.form.get("caption", "")
    hashtags = request.form.get("hashtags", "")
    tagged = request.form.getlist("tag")
    tag_photo_field = {pid: f"photo_{pid}" for pid in tagged}

    # People added just for this post. Ticking "save" also keeps them for next time.
    for n in range(int(request.form.get("new_count", "0") or 0)):
        name = request.form.get(f"new_name_{n}", "").strip()
        if not name:
            continue
        handles = {pl: request.form.get(f"new_{pl}_{n}", "").strip().lstrip("@") for pl in p.PLATFORMS}
        pid = re.sub(r"[^a-z0-9]+", "", name.lower()) or uuid.uuid4().hex[:6]
        while any(x["id"] == pid for x in people):
            pid += "1"
        person = {"id": pid, "name": name, **handles}
        if request.form.get(f"new_save_{n}"):
            p.save_json("contacts.json", contacts() + [person])
        people.append(person)
        tagged.append(pid)
        tag_photo_field[pid] = f"new_photo_{n}"

    chosen = [pl for pl in p.PLATFORMS if request.form.get(f"use_{pl}")] or p.PLATFORMS

    files = [f for f in request.files.getlist("photos") if f and f.filename]
    if not files:
        return render_template("index.html", contacts=people, platforms=p.PLATFORMS, labels=p.LABELS,
                               cfg=cfg, layouts=p.COLLAGE_LAYOUTS, fits=p.FIT_MODES, error="Please add at least one photo.", form=request.form)

    # Name the post folder by date and the first words of the caption.
    slug = re.sub(r"[^a-z0-9]+", "-", caption.lower())[:30].strip("-") or "post"
    post_id = f"{datetime.now():%Y-%m-%d_%H%M%S}_{slug}"
    post_dir = OUTPUT / post_id
    upload_dir = UPLOADS / post_id
    upload_dir.mkdir(parents=True, exist_ok=True)

    paths, groups, file_to_path = [], {}, {}
    for i, f in enumerate(files, start=1):
        ext = Path(f.filename).suffix.lower()
        if ext not in ALLOWED:
            continue
        dest = upload_dir / f"{i:02d}_{secure_filename(f.filename) or uuid.uuid4().hex + ext}"
        f.save(dest)
        group = request.form.get(f"group_{i - 1}", "").strip()
        if group:
            groups[len(paths)] = group
        file_to_path[i] = len(paths)
        paths.append(dest)
    if not paths:
        return render_template("index.html", contacts=people, platforms=p.PLATFORMS, labels=p.LABELS,
                               cfg=cfg, layouts=p.COLLAGE_LAYOUTS, fits=p.FIT_MODES, error="Those files aren't photos I can read (use JPG or PNG).",
                               form=request.form)

    def pick(value, allowed, default):
        return value if value in allowed else default

    collage_options = {g: {"layout": pick(request.form.get(f"layout_{g}"), p.COLLAGE_LAYOUTS, "auto"),
                           "fit": pick(request.form.get(f"fit_{g}"), p.FIT_MODES, "fill")}
                       for g in set(groups.values())}
    single_fit = pick(request.form.get("single_fit"), p.FIT_MODES, "fill")

    # Which photo each tagged person is in (for Instagram photo tags).
    tag_photos = {}
    for pid in tagged:
        try:
            number = int(request.form.get(tag_photo_field.get(pid, ""), "1") or 1)
        except ValueError:
            number = 1
        tag_photos[pid] = file_to_path.get(number, 0)

    results = []
    for pl in chosen:
        out = post_dir / pl
        images, photo_notes, slides, slide_info = p.prepare_photos(paths, pl, cfg[pl], groups, out,
                                                                   collage_options, single_fit)
        text, notes = p.build_caption(pl, caption, hashtags, tagged, people, cfg[pl])
        notes = photo_notes + notes
        (out / "caption.txt").write_text(text, encoding="utf-8")
        extra = {}
        if pl == "instagram":
            extra["photo_tags"] = p.instagram_photo_tags(tag_photos, people, slides)
            (out / "tags.json").write_text(json.dumps(extra["photo_tags"], indent=2), encoding="utf-8")
        results.append({"platform": pl, "label": p.LABELS[pl], "images": images, "caption": text,
                        "count": p.x_length(text) if pl == "x" else len(text),
                        "limit": cfg[pl]["caption_limit"], "notes": notes, "slides": slide_info, **extra})

    manifest = {r["platform"]: {"images": r["images"], "caption": r["caption"], "notes": r["notes"],
                                "photo_tags": r.get("photo_tags", []), "slides": r["slides"]} for r in results}
    # Remember the original photos, so slides can be re-cropped from the preview page.
    (post_dir / "sources.json").write_text(json.dumps([str(x.relative_to(BASE)) for x in paths]), encoding="utf-8")
    (post_dir / "post.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return redirect(url_for("view_post", post_id=post_id))


def _load_post(post_id):
    post_dir = OUTPUT / secure_filename(post_id)
    if not (post_dir / "post.json").exists():
        abort(404)
    manifest = json.loads((post_dir / "post.json").read_text(encoding="utf-8"))
    posted_file = post_dir / "posted.json"
    posted = json.loads(posted_file.read_text(encoding="utf-8")) if posted_file.exists() else {}
    return post_dir, manifest, posted


@app.route("/post/<post_id>")
def view_post(post_id):
    post_dir, manifest, posted = _load_post(post_id)
    cfg = settings()["platforms"]
    acc = pub.load_accounts()
    ready = {
        "facebook": bool(acc.get("facebook_page_id") and acc.get("facebook_page_token")),
        "instagram": bool(acc.get("instagram_account_id") and acc.get("facebook_page_token")),
        "x": bool(acc.get("x_oauth2_refresh") or acc.get("x_oauth2_access")) or
             all(acc.get(k) for k in ("x_api_key", "x_api_secret", "x_access_token", "x_access_secret")),
        "linkedin": bool(acc.get("linkedin_organization_id") and acc.get("linkedin_access_token")),
    }
    results = []
    for pl, item in manifest.items():
        results.append({"platform": pl, "label": p.LABELS[pl], "images": item["images"],
                        "slides": item.get("slides", []), "size": cfg[pl]["size"],
                        "caption": item["caption"], "photo_tags": item.get("photo_tags"),
                        "count": p.x_length(item["caption"]) if pl == "x" else len(item["caption"]),
                        "limit": cfg[pl]["caption_limit"], "notes": item.get("notes", []),
                        "posted": posted.get(pl), "ready": ready[pl]})
    return render_template("result.html", post_id=post_id, results=results, folder=str(post_dir),
                           linkedin_url=linkedin_compose_url(acc), layouts=p.COLLAGE_LAYOUTS, fits=p.FIT_MODES)


@app.route("/publish/<post_id>/<platform>", methods=["POST"])
def publish(post_id, platform):
    if platform not in p.PLATFORMS:
        abort(404)
    post_dir, manifest, posted = _load_post(post_id)
    if platform not in manifest:
        return jsonify(ok=False, error="This post wasn't prepared for that platform.")
    if posted.get(platform) and not request.args.get("again"):
        return jsonify(ok=False, error="Already posted. Open the link to see it.", already=True)
    item = manifest[platform]
    caption = request.form.get("caption", item["caption"])
    try:
        result = pub.publish(platform, [post_dir / platform / n for n in item["images"]],
                             caption, item.get("photo_tags"))
    except pub.PostError as e:
        return jsonify(ok=False, error=str(e))
    except Exception as e:  # network problems etc.
        return jsonify(ok=False, error=f"Something went wrong: {e}")
    posted[platform] = {**result, "at": datetime.now().isoformat(timespec="seconds")}
    (post_dir / "posted.json").write_text(json.dumps(posted, indent=2), encoding="utf-8")
    return jsonify(ok=True, **result)


@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    acc = pub.load_accounts()
    message = None
    if request.method == "POST":
        for fields in pub.ACCOUNT_FIELDS.values():
            for key, _ in fields:
                if key in request.form:
                    acc[key] = request.form[key].strip()
        pub.save_accounts(acc)
        message = "Saved."
    return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, message=message, x_callback=X_CALLBACK)


@app.route("/settings/meta-connect", methods=["POST"])
def meta_connect():
    acc = pub.load_accounts()
    app_id = request.form.get("meta_app_id", "").strip() or acc.get("meta_app_id")
    secret = request.form.get("meta_app_secret", "").strip() or acc.get("meta_app_secret")
    token = request.form.get("user_token", "").strip()
    acc["meta_app_id"], acc["meta_app_secret"] = app_id, secret
    pub.save_accounts(acc)
    try:
        pages = pub.meta_connect(token, app_id, secret, acc, request.form.get("page_id", ""))
    except pub.PostError as e:
        return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, error=str(e))
    except Exception as e:
        return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, error=f"Something went wrong: {e}")
    if len(pages) == 1:
        _use_page(acc, pages[0])
        return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS,
                               message=_page_message(pages[0]))
    # Several Pages: keep them briefly so the person can pick one.
    app.config["PENDING_PAGES"] = pages
    return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, pages=pages)


def _use_page(acc, page):
    acc["facebook_page_id"] = page["id"]
    acc["facebook_page_token"] = page["access_token"]
    acc["instagram_account_id"] = (page.get("instagram_business_account") or {}).get("id", "")
    pub.save_accounts(acc)


def _page_message(page):
    ig = page.get("instagram_business_account")
    text = f"Connected to Facebook Page \"{page['name']}\"."
    text += f" Instagram @{ig.get('username')} found and connected." if ig else \
        " No Instagram business account is linked to this Page yet, so Instagram posting won't work until you link one."
    return text


@app.route("/settings/meta-page", methods=["POST"])
def meta_page():
    acc = pub.load_accounts()
    pages = app.config.pop("PENDING_PAGES", [])
    page = next((x for x in pages if x["id"] == request.form.get("page_id")), None)
    if not page:
        return redirect(url_for("settings_page"))
    _use_page(acc, page)
    return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, message=_page_message(page))


X_CALLBACK = "http://127.0.0.1:5000/x/callback"


@app.route("/x/connect", methods=["POST"])
def x_connect():
    """Save the Client ID/Secret, then send the person to X to log in and allow the app."""
    acc = pub.load_accounts()
    for key in ("x_client_id", "x_client_secret"):
        if request.form.get(key, "").strip():
            acc[key] = request.form[key].strip()
    pub.save_accounts(acc)
    if not acc.get("x_client_id"):
        return render_template("settings.html", acc=acc, groups=pub.ACCOUNT_FIELDS, x_callback=X_CALLBACK,
                               error="Enter the X Client ID first.")
    state, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(48)
    app.config["X_PENDING"] = {"state": state, "verifier": verifier}
    return redirect(pub.x_authorize_url(acc, X_CALLBACK, state, verifier))


@app.route("/x/callback")
def x_callback():
    acc = pub.load_accounts()
    pending = app.config.pop("X_PENDING", None)

    def page(**kw):
        return render_template("settings.html", acc=pub.load_accounts(), groups=pub.ACCOUNT_FIELDS,
                               x_callback=X_CALLBACK, **kw)

    if request.args.get("error"):
        return page(error=f"X didn't connect: {request.args.get('error_description') or request.args['error']}")
    if not pending or request.args.get("state") != pending["state"]:
        return page(error="That X login didn't match this session. Click Connect X account again.")
    try:
        pub.x_exchange_code(acc, request.args.get("code", ""), pending["verifier"], X_CALLBACK)
        message = pub.test_connection("x", pub.load_accounts())
    except pub.PostError as e:
        return page(error=str(e))
    except Exception as e:
        return page(error=f"Something went wrong: {e}")
    return page(message=message)


@app.route("/settings/test/<platform>", methods=["POST"])
def test_platform(platform):
    try:
        return jsonify(ok=True, message=pub.test_connection(platform, pub.load_accounts()))
    except pub.PostError as e:
        return jsonify(ok=False, message=str(e))
    except Exception as e:
        return jsonify(ok=False, message=f"Something went wrong: {e}")


@app.route("/output/<post_id>/<platform>/<name>")
def output_file(post_id, platform, name):
    if platform not in p.PLATFORMS:
        abort(404)
    return send_from_directory(OUTPUT / secure_filename(post_id) / platform, secure_filename(name))


@app.route("/open/<post_id>", methods=["POST"])
def open_folder(post_id):
    folder = OUTPUT / secure_filename(post_id)
    sub = request.args.get("platform")
    if sub in p.PLATFORMS and (folder / sub).exists():
        folder = folder / sub
    if folder.exists():
        if sys.platform.startswith("win"):
            os.startfile(folder)  # noqa: opens File Explorer
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
    return ("", 204)


def _sources(post_dir):
    f = post_dir / "sources.json"
    return [BASE / s for s in json.loads(f.read_text(encoding="utf-8"))] if f.exists() else []


@app.route("/source/<post_id>/<int:index>")
def source_photo(post_id, index):
    """The original photo (turned the right way up), for the crop editor."""
    post_dir = OUTPUT / secure_filename(post_id)
    sources = _sources(post_dir)
    if not 0 <= index < len(sources):
        abort(404)
    img = p.open_photo(sources[index])
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    buf.seek(0)
    return send_file(buf, mimetype="image/jpeg", max_age=0)


@app.route("/adjust/<post_id>/<platform>/<int:slide>", methods=["POST"])
def adjust_slide(post_id, platform, slide):
    """Remake one slide with the person's choices from the crop editor."""
    if platform not in p.PLATFORMS:
        abort(404)
    post_dir, manifest, posted = _load_post(post_id)
    item = manifest.get(platform)
    if not item or not 0 <= slide < len(item.get("slides", [])):
        return jsonify(ok=False, error="This post was prepared with an older version. Prepare it again to adjust photos.")
    if posted.get(platform):
        return jsonify(ok=False, error="Already posted, so changing the photo here won't change the live post.")
    info = item["slides"][slide]
    data = request.get_json(force=True)
    if data.get("fit") in p.FIT_MODES:
        info["fit"] = data["fit"]
    if data.get("layout") in p.COLLAGE_LAYOUTS:
        info["layout"] = data["layout"]
    if isinstance(data.get("crop"), dict) and len(info["photos"]) == 1:
        try:
            info["crop"] = {k: min(1.0, max(0.0, float(data["crop"][k]))) for k in ("x", "y", "w", "h")}
            info["fit"] = "fill"
        except (KeyError, TypeError, ValueError):
            return jsonify(ok=False, error="Invalid crop box.")
    sources = _sources(post_dir)
    needed = {i: p.open_photo(sources[i]) for i in info["photos"]}
    images = [needed.get(i) for i in range(max(info["photos"]) + 1)]
    width, height = settings()["platforms"][platform]["size"]
    p.render_slide(images, info, width, height).save(post_dir / platform / info["name"], "JPEG", quality=90, optimize=True)
    (post_dir / "post.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return jsonify(ok=True, url=f"/output/{post_id}/{platform}/{info['name']}?v={int(datetime.now().timestamp())}")


@app.route("/mark-posted/<post_id>/<platform>", methods=["POST"])
def mark_posted(post_id, platform):
    """For platforms posted by hand (LinkedIn without API access)."""
    if platform not in p.PLATFORMS:
        abort(404)
    post_dir, manifest, posted = _load_post(post_id)
    posted[platform] = {"id": "", "url": request.form.get("url", "").strip(), "manual": True,
                        "at": datetime.now().isoformat(timespec="seconds")}
    (post_dir / "posted.json").write_text(json.dumps(posted, indent=2), encoding="utf-8")
    return jsonify(ok=True, url=posted[platform]["url"])


def linkedin_compose_url(acc):
    org = str(acc.get("linkedin_organization_id") or "").strip()
    if org:
        return f"https://www.linkedin.com/company/{org}/admin/page-posts/published/?share=true"
    return "https://www.linkedin.com/feed/?shareActive=true"


@app.route("/people", methods=["GET", "POST"])
def people():
    data = contacts()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = request.form.get("name", "").strip()
            if name:
                pid = re.sub(r"[^a-z0-9]+", "", name.lower()) or uuid.uuid4().hex[:6]
                while any(x["id"] == pid for x in data):
                    pid += "1"
                data.append({"id": pid, "name": name,
                             **{pl: request.form.get(pl, "").strip().lstrip("@") for pl in p.PLATFORMS}})
        elif action == "delete":
            data = [x for x in data if x["id"] != request.form.get("id")]
        p.save_json("contacts.json", data)
        return redirect(url_for("people"))
    return render_template("people.html", contacts=data, platforms=p.PLATFORMS, labels=p.LABELS)


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True)
    UPLOADS.mkdir(exist_ok=True)
    if "--no-browser" not in sys.argv:
        Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    print("SocialPoster is running at http://127.0.0.1:5000  (close this window to stop)")
    app.run(host="127.0.0.1", port=5000, debug=False)
