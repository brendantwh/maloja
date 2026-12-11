# Builds the home screen icons from the logo: opaque, on the light paper colour, with the logo inside the
# safe zone so Android's round mask keeps it whole. Prints the paper colours in hex for the manifest and theme-color.
# usage: uv run python dev/redesign/make-icons.py
import math
from pathlib import Path

from PIL import Image

STATIC = Path(__file__).resolve().parents[2] / "maloja" / "web" / "static"
LOGO = STATIC / "png" / "favicon.png"
# (file, size): iOS uses the 180px apple-touch-icon, the manifest lists 192 and 512
ICONS = [("touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)]
LOGO_SHARE = 0.62  # the logo's width as a share of the icon, inside the 80% maskable safe zone


def oklch_to_hex(l, c, h):
	a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
	l_, m_, s_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3, (l - 0.1055613458 * a - 0.0638541728 * b) ** 3, (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
	rgb = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_, -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_, -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
	srgb = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in rgb]
	return "#" + "".join(f"{round(min(max(v, 0), 1) * 255):02x}" for v in srgb)


# the paper tokens from tokens.css, light and dark
PAPER_LIGHT = oklch_to_hex(0.972, 0.006, 250)
PAPER_DARK = oklch_to_hex(0.155, 0.012, 262)

logo = Image.open(LOGO).convert("RGBA")
logo = logo.crop(logo.getchannel("A").getbbox())
for name, size in ICONS:
	icon = Image.new("RGBA", (size, size), PAPER_LIGHT)
	width = round(size * LOGO_SHARE)
	scaled = logo.resize((width, round(logo.height * width / logo.width)), Image.LANCZOS)
	icon.alpha_composite(scaled, ((size - scaled.width) // 2, (size - scaled.height) // 2))
	icon.convert("RGB").save(STATIC / "png" / name, optimize=True)
	print(f"wrote png/{name} ({size}x{size})")
print(f"paper light {PAPER_LIGHT}, paper dark {PAPER_DARK}")
