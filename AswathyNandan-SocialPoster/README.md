# SocialPoster

**One post, four platforms.** SocialPoster is a small desktop tool that takes one set of photos and one
caption and prepares a ready-to-publish post for **Instagram, Facebook, LinkedIn and X (Twitter)**.
It resizes and crops the photos for each platform, builds collages, adapts the caption and tags people,
then posts with one click where the platform allows it.

Capstone project for the ICAI AI course.

---

## The problem

An organisation that posts the same update on four social networks has to:
- resize and crop every photo four times, because each platform wants a different shape;
- rewrite the caption to fit each platform's length limit, for example 280 characters on X;
- look up each person's @handle on each platform to tag them;
- log in and upload four times.

For one event post this easily takes 30 to 45 minutes, and mistakes are common, such as cut-off heads,
wrong handles or captions that get truncated.

## The solution

SocialPoster does this in one screen:

1. **Add photos** in the order you want. Choose for each photo whether it is posted on its own or joined
   into a collage (Collage A, B, C...). Pick a layout for each collage, such as Auto, Grid, Side by side,
   Stacked or One big plus small ones.
2. **Write one caption** and hashtags. Mention people with `@{Name}`.
3. **Tick the people to tag** for this post, and pick which photo each person is in.
4. **Prepare.** Each platform gets its own correctly sized photos and caption.
5. **Review and adjust.** Every photo has an **Adjust** button to move or resize the crop, or to show the
   whole photo with blurred or white edges. Captions can still be edited.
6. **Post.**

## Features

| Feature | How it works |
|---|---|
| Smart cropping | Finds the busiest part of each photo (people, buildings, text) using edge detection, and leans toward the top of tall photos so heads and tower tops are kept |
| Manual crop editor | Drag and resize a crop box that keeps each platform's shape |
| Collages | Several collages per post. "Auto" tries every arrangement and picks the one that cuts the least off the photos |
| Platform limits | Instagram 10 slides, X 4, LinkedIn 20. Extra photos are combined into a final collage automatically |
| Captions | Per-platform @handles, hashtag limits (30 on Instagram), X's 280-character count (links count as 23), and safe shortening |
| Tagging | Saved people list, plus people added just for one post. Instagram photo tags placed on the right slide |
| Posting | Facebook and Instagram: one click through the official Meta Graph API. LinkedIn and X: free "assisted" posting (opens the post box with the caption ready and the photos folder). One-click posting for both is built in for when API access is available |
| Safety | Confirmation before every post, no accidental double posting, post links saved, account keys stored only on the user's computer |
| Small-photo warning | Flags photos too small to look sharp |

## Platform sizes

| Platform | Photo size | Max photos | Caption limit |
|---|---:|---:|---:|
| Instagram | 1080 × 1350 (4:5) | 10 | 2,200 (max 30 hashtags) |
| Facebook | 1200 × 1200 | 10 | 63,206 |
| LinkedIn | 1200 × 1200 | 20 | 3,000 |
| X | 1600 × 900 (16:9) | 4 | 280 |

All sizes and limits can be changed in `config.json`.

## Technology

- **Python 3.10+** with **Flask** for a local web app that opens in the browser and runs only on the user's computer
- **Pillow** for image processing: EXIF rotation, edge-detection-based cropping, collages, blurred backgrounds
- **pillow-heif** for iPhone HEIC photos
- **requests** and **requests-oauthlib** for the platform APIs
- APIs: Meta Graph API (Facebook Pages and Instagram content publishing), X API v2 (OAuth 2.0 with PKCE),
  LinkedIn Posts and Images API

## How it works (architecture)

```
Browser (localhost:5000)
   │
   ▼
app.py ── Flask routes: new post, preview and adjust, settings, publish
   │
   ├── processor.py ── photos: smart crop, collages, fit modes
   │                    captions: handles, hashtags, length limits
   │
   └── publisher.py ── Facebook / Instagram / X / LinkedIn API calls
                        keys read from accounts.json (local only, not in this repo)
```

Instagram only accepts photos from a public web address. Instead of needing a web server,
SocialPoster uploads each photo to the Facebook Page as a hidden photo and gives Instagram that address.

## Run it

1. Install Python 3.10 or newer from python.org, and tick "Add python.exe to PATH".
2. Download this repository and double-click `start.bat` on Windows.
   On Mac or Linux, run: `python -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python app.py`
3. The browser opens at http://127.0.0.1:5000.

Preparing posts works straight away with no accounts. To post, connect accounts under
**Account settings**. See [SETUP-PHASE2.md](SETUP-PHASE2.md) for step-by-step instructions.

## Testing

The tool was built and tested with **dummy accounts**: a demo Facebook Page, a demo Instagram business
account, a demo LinkedIn company page and a demo X account. Facebook and Instagram were tested with
live posts. It is designed so the organisation's official accounts can be connected later from
the Settings page, with no code changes.

## Limitations and future work

- **LinkedIn one-click posting** needs LinkedIn's Community Management API approval, which requires
  a business-domain email. Until then, LinkedIn uses assisted posting.
- **X one-click posting** is paid by X per post, about $0.015. Assisted posting is free.
- Future ideas: AI-written caption variations for each platform, scheduling posts for later, and
  automatic face detection for cropping.

## Privacy and security

- `accounts.json` (keys and tokens), `contacts.json` (people's handles), and the `output/` and `uploads/`
  folders are excluded from this repository by `.gitignore`.
- `contacts.example.json` shows the format with a demo entry.
