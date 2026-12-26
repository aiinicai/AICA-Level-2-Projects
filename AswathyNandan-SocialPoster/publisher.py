"""Phase 2: post prepared files to each platform through its official API.

Account keys live in accounts.json (never share that file). Swap the dummy
accounts for the company ones there; nothing else needs to change.
"""
import base64
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import requests

from requests_oauthlib import OAuth1

BASE = Path(__file__).resolve().parent
ACCOUNTS_FILE = BASE / "accounts.json"
TIMEOUT = 60

ACCOUNT_FIELDS = {
    "meta": [
        ("meta_app_id", "Meta App ID"),
        ("meta_app_secret", "Meta App secret"),
        ("facebook_page_id", "Facebook Page ID"),
        ("facebook_page_token", "Facebook Page access token"),
        ("instagram_account_id", "Instagram business account ID"),
    ],
    "x": [
        ("x_client_id", "OAuth 2.0 Client ID"),
        ("x_client_secret", "OAuth 2.0 Client Secret"),
    ],
    "x_legacy": [
        ("x_api_key", "API Key (Consumer Key)"),
        ("x_api_secret", "API Key Secret"),
        ("x_access_token", "Access Token"),
        ("x_access_secret", "Access Token Secret"),
    ],
    "linkedin": [
        ("linkedin_organization_id", "Company page (organization) ID"),
        ("linkedin_access_token", "Access token (w_organization_social)"),
    ],
}
DEFAULTS = {"graph_version": "v25.0", "linkedin_version": "202611"}


class PostError(Exception):
    """A problem the person can fix, with a plain explanation."""


def load_accounts():
    data = dict(DEFAULTS)
    for fields in ACCOUNT_FIELDS.values():
        for key, _ in fields:
            data.setdefault(key, "")
    if ACCOUNTS_FILE.exists():
        data.update(json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8")))
    return data


def save_accounts(data):
    ACCOUNTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _need(acc, *keys):
    missing = [k for k in keys if not str(acc.get(k, "")).strip()]
    if missing:
        raise PostError("Missing in Settings: " + ", ".join(missing))


def _check(resp, platform):
    """Turn an API error into a readable message."""
    if resp.ok:
        return resp
    try:
        body = resp.json()
    except ValueError:
        body = {"message": resp.text[:300]}
    err = body.get("error", body)
    if isinstance(err, dict):
        msg = err.get("error_user_msg") or err.get("message") or err.get("detail") or json.dumps(err)[:300]
    else:
        msg = str(err)
    if "errors" in body and isinstance(body["errors"], list) and body["errors"]:
        msg = body["errors"][0].get("message") or body["errors"][0].get("detail") or msg
    raise PostError(f"{platform} said: {msg} (HTTP {resp.status_code})")


# ---------------------------------------------------------------- Meta

def _graph(acc):
    return f"https://graph.facebook.com/{acc.get('graph_version') or DEFAULTS['graph_version']}"


META_PERMISSIONS = ["pages_show_list", "pages_read_engagement", "pages_manage_posts",
                    "instagram_basic", "instagram_content_publish", "business_management"]
PAGE_FIELDS = "id,name,access_token,instagram_business_account{id,username}"


def meta_connect(user_token, app_id, app_secret, acc, page_id=""):
    """From a short-lived user token (Graph API Explorer), get a long-lived
    token and list the Pages it manages, with their Instagram accounts.

    Pages are looked for in three places: Pages the person manages directly,
    Pages owned by their Business portfolio, and a Page ID typed by hand."""
    g = _graph(acc)
    r = _check(requests.get(f"{g}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": user_token}, timeout=TIMEOUT), "Facebook")
    token = r.json()["access_token"]

    def get(path, **params):
        params["access_token"] = token
        try:
            resp = requests.get(f"{g}/{path}", params=params, timeout=TIMEOUT)
        except requests.RequestException:
            return {}
        return resp.json() if resp.ok else {}

    pages = get("me/accounts", fields=PAGE_FIELDS).get("data", [])

    if not pages:  # Pages held through a Business portfolio
        for biz in get("me/businesses", fields="id,name").get("data", []):
            for edge in ("owned_pages", "client_pages"):
                for page in get(f"{biz['id']}/{edge}", fields=PAGE_FIELDS).get("data", []):
                    if page.get("access_token") and all(p["id"] != page["id"] for p in pages):
                        pages.append(page)

    if not pages and page_id.strip():
        page = get(page_id.strip(), fields=PAGE_FIELDS)
        if page.get("access_token"):
            pages.append(page)

    if pages:
        return pages

    # Nothing found: explain exactly why.
    me = get("me", fields="name")
    perms = get("me/permissions").get("data", [])
    granted = {p["permission"] for p in perms if p.get("status") == "granted"}
    missing = [p for p in META_PERMISSIONS if p not in granted]
    msg = f"No Facebook Page found for the Facebook account \"{me.get('name', 'unknown')}\". "
    if missing:
        msg += "The token is missing these permissions: " + ", ".join(missing) + ". Add them in Graph API Explorer and generate a new token. "
    else:
        msg += ("All permissions are there, so the Page wasn't shared with the app. Click Generate Access Token, "
                "choose Edit previous settings, and tick the Page. ")
    if page_id.strip():
        msg += "The Page ID you typed couldn't be opened with this login, so check this account is an admin of that Page."
    else:
        msg += "If it still fails, type your Page ID in the box and try again."
    raise PostError(msg)


def _fb_upload_unpublished(acc, path, temporary=False):
    data = {"published": "false", "access_token": acc["facebook_page_token"]}
    if temporary:
        data["temporary"] = "true"
    with open(path, "rb") as f:
        r = requests.post(f"{_graph(acc)}/{acc['facebook_page_id']}/photos", data=data,
                          files={"source": (Path(path).name, f, "image/jpeg")}, timeout=TIMEOUT)
    return _check(r, "Facebook").json()["id"]


def post_facebook(acc, images, caption, **_):
    _need(acc, "facebook_page_id", "facebook_page_token")
    g, page, token = _graph(acc), acc["facebook_page_id"], acc["facebook_page_token"]
    if len(images) == 1:
        with open(images[0], "rb") as f:
            r = requests.post(f"{g}/{page}/photos", data={"message": caption, "access_token": token},
                              files={"source": (Path(images[0]).name, f, "image/jpeg")}, timeout=TIMEOUT)
        post_id = _check(r, "Facebook").json().get("post_id") or r.json()["id"]
    else:
        ids = [_fb_upload_unpublished(acc, p) for p in images]
        data = {"message": caption, "access_token": token}
        for i, pid in enumerate(ids):
            data[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
        post_id = _check(requests.post(f"{g}/{page}/feed", data=data, timeout=TIMEOUT), "Facebook").json()["id"]
    return {"id": post_id, "url": f"https://www.facebook.com/{post_id}"}


def _public_url_via_facebook(acc, path):
    """Instagram must download photos from a public web address. We upload the
    photo to the Facebook Page as a hidden (unpublished) photo and give
    Instagram that photo's address, so no extra hosting is needed."""
    pid = _fb_upload_unpublished(acc, path, temporary=True)
    r = _check(requests.get(f"{_graph(acc)}/{pid}", params={
        "fields": "images", "access_token": acc["facebook_page_token"]}, timeout=TIMEOUT), "Facebook")
    imgs = sorted(r.json().get("images", []), key=lambda x: x.get("width", 0), reverse=True)
    if not imgs:
        raise PostError("Facebook didn't return a web address for the photo, so Instagram can't fetch it.")
    return imgs[0]["source"]


def _ig_wait(acc, container_id, token):
    for _ in range(30):
        r = _check(requests.get(f"{_graph(acc)}/{container_id}", params={
            "fields": "status_code,status", "access_token": token}, timeout=TIMEOUT), "Instagram")
        status = r.json().get("status_code")
        if status in ("FINISHED", "PUBLISHED"):
            return
        if status in ("ERROR", "EXPIRED"):
            raise PostError(f"Instagram couldn't process a photo: {r.json().get('status', status)}")
        time.sleep(2)
    raise PostError("Instagram took too long to process the photos. Try again in a minute.")


def post_instagram(acc, images, caption, photo_tags=None, **_):
    _need(acc, "instagram_account_id", "facebook_page_id", "facebook_page_token")
    g, ig, token = _graph(acc), acc["instagram_account_id"], acc["facebook_page_token"]
    photo_tags = photo_tags or []

    def tags_for(n):
        return [{"username": t["username"], "x": t["x"], "y": t["y"]} for t in photo_tags if t.get("photo") == n]

    def create(params):
        params["access_token"] = token
        return _check(requests.post(f"{g}/{ig}/media", data=params, timeout=TIMEOUT), "Instagram").json()["id"]

    if len(images) == 1:
        params = {"image_url": _public_url_via_facebook(acc, images[0]), "caption": caption}
        if tags_for(1):
            params["user_tags"] = json.dumps(tags_for(1))
        container = create(params)
    else:
        children = []
        for n, path in enumerate(images[:10], start=1):
            params = {"image_url": _public_url_via_facebook(acc, path), "is_carousel_item": "true"}
            if tags_for(n):
                params["user_tags"] = json.dumps(tags_for(n))
            children.append(create(params))
        for c in children:
            _ig_wait(acc, c, token)
        container = create({"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})
    _ig_wait(acc, container, token)
    r = _check(requests.post(f"{g}/{ig}/media_publish", data={
        "creation_id": container, "access_token": token}, timeout=TIMEOUT), "Instagram")
    media_id = r.json()["id"]
    link = requests.get(f"{g}/{media_id}", params={"fields": "permalink", "access_token": token},
                        timeout=TIMEOUT).json().get("permalink", "")
    return {"id": media_id, "url": link}


# ---------------------------------------------------------------- X

X_SCOPES = "tweet.read tweet.write users.read media offline.access"
X_AUTHORIZE = "https://x.com/i/oauth2/authorize"
X_TOKEN = "https://api.x.com/2/oauth2/token"


class _Bearer(requests.auth.AuthBase):
    def __init__(self, token):
        self.token = token

    def __call__(self, r):
        r.headers["Authorization"] = f"Bearer {self.token}"
        return r


def x_authorize_url(acc, redirect_uri, state, code_verifier):
    """The X page where the person logs in and allows the app (OAuth 2.0 with PKCE)."""
    _need(acc, "x_client_id")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).rstrip(b"=").decode()
    params = {"response_type": "code", "client_id": acc["x_client_id"], "redirect_uri": redirect_uri,
              "scope": X_SCOPES, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    return X_AUTHORIZE + "?" + urlencode(params, quote_via=quote)


def _x_token_request(acc, data):
    data = dict(data, client_id=acc["x_client_id"])
    auth = (acc["x_client_id"], acc["x_client_secret"]) if acc.get("x_client_secret") else None
    r = _check(requests.post(X_TOKEN, data=data, auth=auth, timeout=TIMEOUT), "X")
    tok = r.json()
    acc["x_oauth2_access"] = tok["access_token"]
    if tok.get("refresh_token"):
        acc["x_oauth2_refresh"] = tok["refresh_token"]   # X gives a new one each time
    acc["x_oauth2_expires"] = int(time.time()) + int(tok.get("expires_in", 7200))
    save_accounts(acc)


def x_exchange_code(acc, code, code_verifier, redirect_uri):
    _x_token_request(acc, {"grant_type": "authorization_code", "code": code,
                           "redirect_uri": redirect_uri, "code_verifier": code_verifier})


def _x_auth(acc):
    """OAuth 2.0 ("Connect X account") if connected, else the older OAuth 1.0a keys."""
    if acc.get("x_oauth2_refresh") or acc.get("x_oauth2_access"):
        if int(acc.get("x_oauth2_expires") or 0) - 120 < time.time():
            if not acc.get("x_oauth2_refresh"):
                raise PostError("The X connection has expired. Click Connect X account in Settings again.")
            _x_token_request(acc, {"grant_type": "refresh_token", "refresh_token": acc["x_oauth2_refresh"]})
        return _Bearer(acc["x_oauth2_access"])
    if all(acc.get(k) for k in ("x_api_key", "x_api_secret", "x_access_token", "x_access_secret")):
        return OAuth1(acc["x_api_key"], acc["x_api_secret"], acc["x_access_token"], acc["x_access_secret"])
    raise PostError("X isn't connected yet. In Settings, enter the Client ID and Secret and click Connect X account.")


def post_x(acc, images, caption, **_):
    auth = _x_auth(acc)
    media_ids = []
    for path in images[:4]:
        with open(path, "rb") as f:
            r = requests.post("https://api.x.com/2/media/upload", auth=auth,
                              data={"media_category": "tweet_image"},
                              files={"media": (Path(path).name, f, "image/jpeg")}, timeout=TIMEOUT)
        media_ids.append(_check(r, "X").json()["data"]["id"])
    body = {"text": caption}
    if media_ids:
        body["media"] = {"media_ids": media_ids}
    r = _check(requests.post("https://api.x.com/2/tweets", auth=auth, json=body, timeout=TIMEOUT), "X")
    tweet_id = r.json()["data"]["id"]
    return {"id": tweet_id, "url": f"https://x.com/i/web/status/{tweet_id}"}


# ---------------------------------------------------------------- LinkedIn

def _li_headers(acc, json_body=True):
    h = {"Authorization": f"Bearer {acc['linkedin_access_token']}",
         "LinkedIn-Version": str(acc.get("linkedin_version") or DEFAULTS["linkedin_version"]),
         "X-Restli-Protocol-Version": "2.0.0"}
    if json_body:
        h["Content-Type"] = "application/json"
    return h


_LI_RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")


def linkedin_text(caption):
    """LinkedIn's post text treats characters like ( ) # @ * _ as special, and
    unescaped ones can cut the post short. Escape them, and keep #hashtags
    clickable using LinkedIn's hashtag format."""
    out, pos = [], 0
    for m in re.finditer(r"#(\w+)", caption):
        out.append(_LI_RESERVED.sub(r"\\\1", caption[pos:m.start()]))
        out.append("{hashtag|\\#|" + m.group(1) + "}")
        pos = m.end()
    out.append(_LI_RESERVED.sub(r"\\\1", caption[pos:]))
    return "".join(out)


def post_linkedin(acc, images, caption, **_):
    _need(acc, "linkedin_organization_id", "linkedin_access_token")
    owner = f"urn:li:organization:{acc['linkedin_organization_id']}"
    urns = []
    for path in images[:20]:
        r = _check(requests.post("https://api.linkedin.com/rest/images?action=initializeUpload",
                                 headers=_li_headers(acc),
                                 json={"initializeUploadRequest": {"owner": owner}}, timeout=TIMEOUT), "LinkedIn")
        value = r.json()["value"]
        with open(path, "rb") as f:
            _check(requests.put(value["uploadUrl"], data=f.read(), timeout=TIMEOUT,
                                headers={"Authorization": f"Bearer {acc['linkedin_access_token']}"}), "LinkedIn")
        urns.append(value["image"])

    body = {
        "author": owner,
        "commentary": linkedin_text(caption),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if len(urns) == 1:
        body["content"] = {"media": {"id": urns[0]}}
    elif urns:
        body["content"] = {"multiImage": {"images": [{"id": u} for u in urns]}}
    r = _check(requests.post("https://api.linkedin.com/rest/posts", headers=_li_headers(acc),
                             json=body, timeout=TIMEOUT), "LinkedIn")
    post_urn = r.headers.get("x-restli-id", "")
    return {"id": post_urn, "url": f"https://www.linkedin.com/feed/update/{post_urn}/" if post_urn else ""}


# ---------------------------------------------------------------- checks

def test_connection(platform, acc):
    """A harmless read-only call, to check the keys work. Returns a short description."""
    if platform == "facebook":
        _need(acc, "facebook_page_id", "facebook_page_token")
        r = _check(requests.get(f"{_graph(acc)}/{acc['facebook_page_id']}", params={
            "fields": "name", "access_token": acc["facebook_page_token"]}, timeout=TIMEOUT), "Facebook")
        return f"Connected to Page: {r.json().get('name')}"
    if platform == "instagram":
        _need(acc, "instagram_account_id", "facebook_page_token")
        r = _check(requests.get(f"{_graph(acc)}/{acc['instagram_account_id']}", params={
            "fields": "username", "access_token": acc["facebook_page_token"]}, timeout=TIMEOUT), "Instagram")
        return f"Connected to Instagram: @{r.json().get('username')}"
    if platform == "x":
        r = _check(requests.get("https://api.x.com/2/users/me", auth=_x_auth(acc), timeout=TIMEOUT), "X")
        return f"Connected to X: @{r.json()['data']['username']}"
    if platform == "linkedin":
        _need(acc, "linkedin_organization_id", "linkedin_access_token")
        r = requests.get(f"https://api.linkedin.com/rest/organizations/{acc['linkedin_organization_id']}",
                         headers=_li_headers(acc, json_body=False), timeout=TIMEOUT)
        if r.status_code == 403:
            return ("LinkedIn accepted the token but won't show the page details to this app. "
                    "That's normal without the r_organization_admin permission; posting can still work.")
        _check(r, "LinkedIn")
        name = r.json().get("localizedName", "your company page")
        return f"Connected to LinkedIn page: {name}"
    raise PostError("Unknown platform")


POSTERS = {"facebook": post_facebook, "instagram": post_instagram, "x": post_x, "linkedin": post_linkedin}


def publish(platform, images, caption, photo_tags=None):
    acc = load_accounts()
    return POSTERS[platform](acc, [str(i) for i in images], caption, photo_tags=photo_tags)
