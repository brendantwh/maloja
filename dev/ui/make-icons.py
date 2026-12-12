# Draws the logo, a ridge of two summits standing on the ink rule (the plays-per-month chart, and an M), and writes
# every icon from it:
#   svg/logo.svg       the browser icon: the solid ridge, following light and dark
#   ico/favicon.ico    the fallback browser icon: the solid ridge on a paper tile, 16 to 48px
#   png/touch-icon.png, icon-192.png, icon-512.png
#                      the home screen icons: opaque, on the light paper, the ridge drawn as the chart is (a line over
#                      a tint), inside the safe zone so Android's round mask keeps it whole
# Small sizes get the solid ridge because a line and its tint blur together below about 48px.
# Prints the paper colours in hex for the manifest and theme-color.
# usage: uv run python dev/ui/make-icons.py
import math
from pathlib import Path

from PIL import Image, ImageDraw

STATIC = Path(__file__).resolve().parents[2] / "maloja" / "web" / "static"
# (file, size): iOS uses the 180px apple-touch-icon, the manifest lists 192 and 512
ICONS = [("touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)]
LOGO_SHARE = 0.62  # the logo's width as a share of the icon, inside the 80% maskable safe zone

# the logo on a 64 unit grid: the ridge's top edge from foot to foot, and the rule it stands on
RIDGE = [(8, 46), (20, 24), (31, 36), (44, 13), (56, 46)]
RULE = (5, 46, 59, 50)  # x0, y0, x1, y1
LINE = 3.5  # the chart line's weight in the large icons, drawn inside the ridge's edge
BOX = (5, 13, 59, 50)  # what the logo covers, for centring


def oklch_to_rgb(l, c, h):
	a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
	l_, m_, s_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3, (l - 0.1055613458 * a - 0.0638541728 * b) ** 3, (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
	rgb = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_, -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_, -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
	srgb = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in rgb]
	return tuple(round(min(max(v, 0), 1) * 255) for v in srgb)


def hexed(rgb):
	return "#" + "".join(f"{v:02x}" for v in rgb)


def mix(a, b, share):
	return tuple(round(x * share + y * (1 - share)) for x, y in zip(a, b))


# the tokens from tokens.css, light and dark
PAPER = oklch_to_rgb(0.972, 0.006, 250), oklch_to_rgb(0.155, 0.012, 262)
INK = oklch_to_rgb(0.19, 0.02, 262), oklch_to_rgb(0.945, 0.01, 255)
ACCENT = oklch_to_rgb(0.55, 0.23, 332), oklch_to_rgb(0.68, 0.2, 332)
TINT = mix(ACCENT[0], PAPER[0], 0.28)


def inset(chain, d, base):
	# the ridge's top edge moved d inwards (down), with sharp corners, its ends cut off at the rule
	def shifted(p, q):
		(x1, y1), (x2, y2) = p, q
		length = math.hypot(x2 - x1, y2 - y1)
		nx, ny = -(y2 - y1) / length, (x2 - x1) / length  # the normal pointing into the ridge
		if ny < 0: nx, ny = -nx, -ny
		return (x1 + nx * d, y1 + ny * d), (x2 + nx * d, y2 + ny * d)

	def meet(l1, l2):
		(x1, y1), (x2, y2) = l1
		(x3, y3), (x4, y4) = l2
		den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
		t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
		return x1 + t * (x2 - x1), y1 + t * (y2 - y1)

	edges = [shifted(chain[i], chain[i + 1]) for i in range(len(chain) - 1)]
	floor = ((0, base), (1, base))
	return [meet(floor, edges[0])] + [meet(edges[i], edges[i + 1]) for i in range(len(edges) - 1)] + [meet(edges[-1], floor)]


TINTED = inset(RIDGE, LINE, RULE[1])


def points(pts):
	return " ".join(f"{x:g},{y:g}" if isinstance(x, int) else f"{x:.2f},{y:.2f}" for x, y in pts)


def draw(size, style, background=None, tile=False, share=1.0):
	# draws at 8x and scales down, for clean edges
	scale = 8
	big = size * scale
	img = Image.new("RGBA", (big, big), (0, 0, 0, 0) if background is None else background + (255,))
	d = ImageDraw.Draw(img)
	if tile:
		d.rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.18, fill=PAPER[0] + (255,))
	x0, y0, x1, y1 = BOX
	unit = big * share / (x1 - x0)
	ox, oy = (big - (x1 - x0) * unit) / 2 - x0 * unit, (big - (y1 - y0) * unit) / 2 - y0 * unit
	at = lambda pts: [(ox + x * unit, oy + y * unit) for x, y in pts]
	d.polygon(at(RIDGE), fill=ACCENT[0])
	if style == "line":
		d.polygon(at(TINTED), fill=TINT)
	d.rectangle(at([RULE[:2], RULE[2:]]), fill=INK[0])
	return img.resize((size, size), Image.LANCZOS)


svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
	<style>.a {{ fill: {hexed(ACCENT[0])}; }} .i {{ fill: {hexed(INK[0])}; }}
	@media (prefers-color-scheme: dark) {{ .a {{ fill: {hexed(ACCENT[1])}; }} .i {{ fill: {hexed(INK[1])}; }} }}</style>
	<polygon class="a" points="{points(RIDGE)}"/>
	<rect class="i" x="{RULE[0]}" y="{RULE[1]}" width="{RULE[2] - RULE[0]}" height="{RULE[3] - RULE[1]}"/>
</svg>
'''
(STATIC / "svg" / "logo.svg").write_text(svg)
print("wrote svg/logo.svg")

draw(256, "solid", tile=True, share=0.74).save(STATIC / "ico" / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
print("wrote ico/favicon.ico (16, 32, 48)")

for name, size in ICONS:
	draw(size, "line", background=PAPER[0], share=LOGO_SHARE).convert("RGB").save(STATIC / "png" / name, optimize=True)
	print(f"wrote png/{name} ({size}x{size})")
print(f"paper light {hexed(PAPER[0])}, paper dark {hexed(PAPER[1])}")
