# Seeds a throwaway Maloja data directory with fictional scrobbles and generated cover art
# for UI work. Run with MALOJA_DATA_DIRECTORY pointing at an EMPTY directory:
#   MALOJA_DATA_DIRECTORY=<dir> MALOJA_SKIP_SETUP=yes uv run python <this file>

import datetime
import math
import os
import random
import re

from PIL import Image, ImageDraw, ImageFilter

random.seed(7)

DATA = os.environ["MALOJA_DATA_DIRECTORY"]

# fictional catalogue; deliberately includes long names, non-latin scripts, features and a compilation
# (artist, [(album, year, [tracks])])
CATALOGUE = [
	("Marrow & Tide", [("Salt Year", 2018, ["Undertow", "Harbour Lights", "Glass Float", "Pilot Whale", "Low Water", "Saltmarsh"]),
	                   ("A Map of Every Coast I Never Walked", 2022, ["Longshore Drift", "Breakwater", "The Lantern Room", "Spring Tide", "Fog Signal", "Foreshore", "Littoral"])]),
	("Hana Seo", [("Paper Moon Club", 2020, ["Neon Orchard", "Small Hours", "Cassette Heart", "Run Lights", "Lemon Soda"]),
	              ("Second Skin", 2024, ["Mirrorball", "Hush", "Velvet Weather", "Overpass", "Afterimage", "Daylight Savings"])]),
	("윤슬", [("물결 위의 빛", 2021, ["새벽", "파도", "등대", "여름밤", "바람의 노래"])]),
	("Lumen Drift", [("Satellite Bloom", 2019, ["Perigee", "Orbital", "Arc Lamp", "Night Bus", "Sodium"]),
	                 ("Quiet Machines", 2023, ["Idle Loop", "Cold Start", "Servo", "Long Exposure", "Afterglow"])]),
	("The Okafor Sisters", [("Kitchen Radio", 2017, ["Sunday Rice", "Market Day", "Grandmother's Hands", "Rainy Season", "Highlife"])]),
	("夜明けのサイン", [("東京ブルー", 2022, ["青い時間", "夜行列車", "白い息", "星を数えて"])]),
	("Petra Vel", [("Copper", 2021, ["Copper", "Wire", "Static Bloom", "Ferrous", "Live Current", "Anode"])]),
	("Ghost Orchard", [("Ghost Orchard", 2016, ["Pale Fruit", "Root Cellar", "Bonfire", "Windfall"]),
	                   ("Winter Pruning", 2020, ["Frostbite", "Grafting", "Bare Branches", "Dormant"])]),
	("Diego Alvarado Quintet", [("Live at the Blue Door", 2015, ["Blue Door Blues", "Sonora", "Night Ferry", "Mesquite", "Encore (Solitude)"])]),
	("KILN", [("Fired", 2024, ["Fired", "Glaze", "Bisque", "Cone Ten", "Crackle"])]),
	("Ines Morel", [("Chambre Claire", 2019, ["Chambre Claire", "Le Quai", "Minuit Moins Dix", "Fenêtres", "Lettres"])]),
	("Saffron Arcade", [("High Score", 2023, ["Continue?", "Player Two", "Pixel Rain", "Boss Fight", "Credits"])]),
	("Tamsin Hollow", [("The Long Field", 2018, ["The Long Field", "Hedgerow", "Barley", "Old Road", "Swallows"])]),
	("Northbound Static", [("Interstate", 2021, ["Mile Marker", "Rest Stop", "Truck Stop Coffee", "Exit 9", "Headlights"])]),
	("Aiyana Redcloud", [("River Speaks", 2022, ["River Speaks", "Cedar Smoke", "Prairie Wind", "Ceremony"])]),
	("Mono Lake", [("Tufa", 2020, ["Tufa", "Alkali", "Brine Shrimp", "Shoreline"])]),
	("Bruno Kastell", [("Kastell", 2017, ["Elektro", "Nachtzug", "Beton", "Funkturm"])]),
	("Velvet Ultrasound", [("Pulse Width", 2024, ["Pulse Width", "Square Wave", "Sidechain", "Low Pass"])]),
	("Odile & the Night Shift", [("Graveyard Shift", 2019, ["Clock In", "Fluorescent", "Vending Machine", "Clock Out"])]),
	("Ravi Anand", [("Monsoon Tapes", 2021, ["Monsoon", "Chai at Six", "Rooftop", "Ceiling Fan"])]),
]

FEATURES = [  # (artist, title, featured) as scrobblers send them
	("Hana Seo feat. Lumen Drift", "Signal Fire", None),
	("Marrow & Tide feat. Ines Morel", "Two Coasts", None),
	("Petra Vel, KILN", "Hot Metal", None),
]
COMPILATION = ("Night Drive Vol. 3", [
	("Northbound Static", "Exit 9"), ("Lumen Drift", "Night Bus"), ("Velvet Ultrasound", "Low Pass"),
	("Saffron Arcade", "Pixel Rain"), ("Bruno Kastell", "Nachtzug"),
])


def safe(s):
	return re.sub("[^a-zA-Z0-9]", "", s)


# ------------------------------------------------------------- covers

def palette(seed):
	r = random.Random(seed)
	h = r.random()
	kind = r.choice(["vivid", "pastel", "dark", "mono", "duo", "light"])
	import colorsys
	def c(hh, s, v):
		rr, gg, bb = colorsys.hsv_to_rgb(hh % 1, s, v)
		return (int(rr * 255), int(gg * 255), int(bb * 255))
	if kind == "vivid": return [c(h, .85, .95), c(h + .5, .8, .7), c(h + .1, .6, .3)]
	if kind == "pastel": return [c(h, .25, .97), c(h + .15, .35, .9), c(h + .6, .3, .8)]
	if kind == "dark": return [c(h, .6, .18), c(h + .05, .7, .35), c(h + .5, .5, .8)]
	if kind == "mono": return [c(0, 0, .9), c(0, 0, .15), c(0, 0, .5)]
	if kind == "light": return [c(h, .05, .97), c(h, .1, .85), c(h + .5, .7, .6)]
	return [c(h, .9, .9), c(h + .33, .9, .25), c(h, .2, .95)]


def cover(seed, size=600):
	r = random.Random(seed)
	p = palette(seed)
	img = Image.new("RGB", (size, size), p[0])
	d = ImageDraw.Draw(img)
	style = r.choice(["bands", "circles", "grid", "blur", "diag", "sun"])
	if style == "bands":
		for i in range(r.randint(3, 9)):
			y = r.randint(0, size); h = r.randint(10, 160)
			d.rectangle([0, y, size, y + h], fill=r.choice(p))
	elif style == "circles":
		for i in range(r.randint(1, 5)):
			rad = r.randint(60, 260); x, y = r.randint(0, size), r.randint(0, size)
			d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=r.choice(p[1:]))
	elif style == "grid":
		n = r.choice([3, 4, 6])
		for i in range(n):
			for j in range(n):
				if r.random() < .5:
					d.rectangle([i * size // n, j * size // n, (i + 1) * size // n, (j + 1) * size // n], fill=r.choice(p))
	elif style == "blur":
		for i in range(12):
			rad = r.randint(80, 300); x, y = r.randint(0, size), r.randint(0, size)
			d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=r.choice(p))
		img = img.filter(ImageFilter.GaussianBlur(60))
	elif style == "diag":
		for i in range(-size, size * 2, r.randint(40, 120)):
			d.polygon([(i, 0), (i + 40, 0), (i + 40 - size, size), (i - size, size)], fill=r.choice(p[1:]))
	else:
		d.rectangle([0, size * .6, size, size], fill=p[1])
		rad = r.randint(90, 180)
		d.ellipse([size / 2 - rad, size * .6 - rad, size / 2 + rad, size * .6 + rad], fill=p[2])
	return img


def portrait(seed, size=600):
	# an abstract, blurred "photo": soft figure-ish blob on a ground, no drawn faces
	r = random.Random(seed * 31)
	p = palette(seed * 31)
	img = Image.new("RGB", (size, size), p[0])
	d = ImageDraw.Draw(img)
	for i in range(8):
		rad = r.randint(120, 360); x, y = r.randint(0, size), r.randint(0, size)
		d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=r.choice(p))
	d.ellipse([size * .32, size * .18, size * .68, size * .54], fill=p[1])
	d.rounded_rectangle([size * .2, size * .5, size * .8, size * 1.2], radius=140, fill=p[1])
	return img.filter(ImageFilter.GaussianBlur(22))


def save(img, rel):
	path = os.path.join(DATA, "images", rel)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	img.save(path, quality=88)


# ------------------------------------------------------------- scrobbles

from maloja import database  # noqa: E402  (needs the env var set first)
from maloja.database import sqldb, dbcache  # noqa: E402

tracks = []  # (artists list, title, album title, album artists, weightfn)
artist_names = [a for a, _ in CATALOGUE]

# each artist gets an "era": a peak year and a breadth, so the top of the charts changes year to year
eras = {}
for i, a in enumerate(artist_names):
	eras[a] = (2019 + (i * 7) % 8 + random.random(), 0.6 + random.random() * 1.6, 0.4 + random.random() * 1.6)

for ai, (artist, albums) in enumerate(CATALOGUE):
	if ai not in (11, 17):  # two artists without an image, to see the fallback
		save(portrait(ai + 1), f"artists/{safe(artist) or artist}.jpg")
	for bi, (album, year, titles) in enumerate(albums):
		if (ai, bi) != (4, 0):  # one album without art
			save(cover(ai * 10 + bi + 3), f"albums/{safe(artist) or artist}_{safe(album) or album}.jpg")
		for ti, t in enumerate(titles):
			# a couple of favourites per album, a long tail for the rest
			fav = 1.0 / (1 + ti * 0.9) ** 1.3
			tracks.append(([artist], t, album, [artist], year, artist, fav))

for fa, title, _ in FEATURES:
	tracks.append(([fa], title, None, None, 2023, fa.split(" feat. ")[0].split(", ")[0], 0.5))
save(cover(999), f"albums/VariousArtists_{safe(COMPILATION[0])}.jpg")
for a, t in COMPILATION[1]:
	tracks.append(([a], t + " (Night Drive Edit)", COMPILATION[0], [], 2022, a, 0.15))


def weight(tr, when):
	artists, title, album, albumartists, year, main, fav = tr
	peak, width, strength = eras[main]
	yf = when.year + when.timetuple().tm_yday / 365
	if yf < year:  # can't listen before release
		return 0
	era = math.exp(-((yf - peak) / width) ** 2) + 0.08
	return era * strength * fav


# the seed ends now, so the home page and the entity pages always have recent days to show
now = datetime.datetime.now(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0)
start = datetime.datetime(2018, 3, 1, tzinfo=datetime.timezone.utc)
scrobbles = []
t = start
used = set()
while t < now:
	# listening days: weekdays a bit, weekends more, some days nothing
	day_plays = 0 if random.random() < 0.12 else int(random.gauss(14 if t.weekday() < 5 else 22, 7))
	weights = [weight(tr, t) for tr in tracks]
	if day_plays > 0 and sum(weights) > 0:
		session_start = t + datetime.timedelta(hours=random.choice([7, 8, 12, 18, 19, 21, 22]), minutes=random.randint(0, 59))
		for k in range(day_plays):
			tr = random.choices(tracks, weights)[0]
			ts = int((session_start + datetime.timedelta(minutes=k * random.randint(3, 5))).timestamp())
			if ts in used or ts > now.timestamp():
				continue
			used.add(ts)
			artists, title, album, albumartists, *_ = tr
			raw = {"track_artists": artists, "track_title": title, "scrobble_time": ts}
			if album:
				raw["album_title"] = album
				raw["album_artists"] = albumartists
			scrobbles.append(raw)
	t += datetime.timedelta(days=1)

# a few plays in the last hours so "today" isn't empty
for k in range(9):
	tr = random.choices(tracks, [weight(x, now) for x in tracks])[0]
	ts = int((now - datetime.timedelta(minutes=8 + k * 4)).timestamp())
	if ts not in used:
		raw = {"track_artists": tr[0], "track_title": tr[1], "scrobble_time": ts}
		if tr[2]:
			raw["album_title"] = tr[2]; raw["album_artists"] = tr[3]
		scrobbles.append(raw)

print(f"{len(scrobbles)} scrobbles, {len(tracks)} tracks, {len(artist_names)} artists")

dicts = [database.rawscrobble_to_scrobbledict(s) for s in scrobbles]
dicts = [d for d in dicts if d]
for i in range(0, len(dicts), 2000):
	ok, ex, er = sqldb.add_scrobbles(dicts[i:i + 2000])
	print(f"batch {i // 2000}: {ok} ok, {ex} exist, {er} err")
dbcache.invalidate_entity_cache()
dbcache.invalidate_caches()
print("done")
