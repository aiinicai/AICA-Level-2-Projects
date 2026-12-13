"""Regenerate the fictional case inputs and original app mark."""
from pathlib import Path

from PIL import Image, ImageDraw

from business_twin.data import SAMPLES, sample, validate

root = Path(__file__).resolve().parent
data = root / "sample_data"
data.mkdir(exist_ok=True)
for industry in SAMPLES:
    history = validate(sample(industry), "Linked monthly ledger", 1)
    history.to_csv(data / (industry.lower().replace(" ", "_") + ".csv"), index=False)

assets = root / "assets"
assets.mkdir(exist_ok=True)
logo = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(logo)
draw.rounded_rectangle((7, 7, 249, 249), radius=54, fill="#112640")
for x, height in [(54, 48), (104, 76), (154, 105)]:
    draw.rounded_rectangle((x, 200-height, x+27, 200), radius=8, fill="#39CAB6")
points = [(52, 128), (102, 93), (147, 104), (202, 57)]
draw.line(points, fill="#FFFFFF", width=10, joint="curve")
for x, y in points:
    draw.ellipse((x-8, y-8, x+8, y+8), fill="white")
logo.save(assets / "logo.png")
