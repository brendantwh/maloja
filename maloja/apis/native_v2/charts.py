# charts and stats over time: charts, the No. 1 of each step, pulse, performance, a summary and Wrapped

import itertools
import math

from ... import database, malojatime
from ...malojatime import MTRangeExact
from ...malojauri import InvalidParameter
from . import _params as params
from . import _serialize as ser
from ._core import route, paginate


KINDS = {"artists": "artist", "tracks": "track", "albums": "album"}
CHART_FILTERS = {"artists": (), "tracks": ("artist", "album"), "albums": ("artist",)}


MAX_STEPS = 1000


def steps():
	"""The ranges a stat is split into: a step (day, week, month, year) of step_size units,
	each counting the trail of steps up to it, or everything before it (cumulative)"""
	rng = params.timerange()
	if isinstance(rng, MTRangeExact):
		raise InvalidParameter("since", str(rng.since) + " (steps need in/from/to)")
	trail = params.integer("trail", 1, min=1, max=1000)
	keys = {
		"timerange": rng,
		"step": params.choice("step", ("day", "week", "month", "year"), "month"),
		"stepn": params.integer("step_size", 1, min=1, max=1000),
		"trail": math.inf if params.flag("cumulative") else trail,
	}
	try:
		ranges = list(itertools.islice(malojatime.ranges(**keys), MAX_STEPS + 1))
		if ranges:
			ranges[0].first_stamp()
	except (ValueError, OverflowError):
		raise InvalidParameter("trail", f"{trail} (reaches back before the year 1)")
	if len(ranges) > MAX_STEPS:
		raise InvalidParameter("step", f"{keys['step']} (more than {MAX_STEPS} steps: take longer steps or a shorter range)")
	return keys


def chart(kind):
	filters = params.entity_filter(allowed=CHART_FILTERS[kind])
	rng = params.timerange()
	page, per_page = params.pagination()
	keys = {**filters, "timerange": rng}
	if kind == "artists":
		# count each artist on their own, rather than adding the artists credited as them
		keys["separate"] = params.flag("separate")
	entries = getattr(database, f"get_charts_{kind}")(**keys)
	result = paginate(entries, page, per_page)
	result.items = [ser.chart_entry(KINDS[kind], e) for e in result.items]
	return result


@route("GET", "/charts/artists", scope="read")
def chart_artists():
	return chart("artists")


@route("GET", "/charts/tracks", scope="read")
def chart_tracks():
	return chart("tracks")


@route("GET", "/charts/albums", scope="read")
def chart_albums():
	return chart("albums")


def top(kind):
	keys = steps()
	if kind == "artists":
		keys["separate"] = params.flag("separate")
	results = getattr(database, f"get_top_{kind}")(**keys, compatibility=False)
	return [{
		"range": ser.timerange(r["range"]),
		# usually one, more when they tie
		"top": [ser.chart_entry(KINDS[kind], {**e, "rank": 1}) for e in r["top"]],
	} for r in results]


@route("GET", "/top/artists", scope="read")
def top_artists():
	return top("artists")


@route("GET", "/top/tracks", scope="read")
def top_tracks():
	return top("tracks")


@route("GET", "/top/albums", scope="read")
def top_albums():
	return top("albums")


@route("GET", "/pulse", scope="read")
def pulse():
	"""Scrobbles in each step"""
	filters = params.entity_filter()
	results = database.get_pulse(**filters, **steps())
	return [{"range": ser.timerange(r["range"]), "scrobbles": r["scrobbles"], "real_scrobbles": r["real_scrobbles"]} for r in results]


@route("GET", "/performance", scope="read")
def performance():
	"""The rank of an artist, track or album in each step"""
	filters = params.entity_filter()
	if not filters:
		raise InvalidParameter("artist_id", None)
	keys = steps()
	if "artist" in filters:
		keys["separate"] = params.flag("separate")
	results = database.get_performance(**filters, **keys)
	return [{"range": ser.timerange(r["range"]), "rank": r["rank"]} for r in results]


# the No. 1s a summary of an artist, track or album can have: an artist's top track and album, an album's top track
SUMMARY_TOPS = {None: ("artists", "tracks", "albums"), "artist": ("tracks", "albums"), "album": ("tracks",), "track": ()}


@route("GET", "/summary", scope="read")
def summary():
	"""A time range in short, of everything or of an artist, track or album: scrobbles, the No. 1s and the latest scrobble"""
	filters = params.entity_filter()
	rng = params.timerange()
	entity = next((k for k in ("artist", "track", "album") if k in filters), None)
	def first(kind):
		if kind not in SUMMARY_TOPS[entity]:
			return None
		entries = getattr(database, f"get_charts_{kind}")(**filters, timerange=rng, page=0, perpage=1)
		return ser.chart_entry(KINDS[kind], entries[0]) if entries else None
	latest = database.get_scrobbles(**filters, timerange=rng, page=0, perpage=1)
	return {
		"range": ser.timerange(rng),
		"scrobbles": database.get_scrobbles_num(**filters, timerange=rng),
		"top_artist": first("artists"),
		"top_track": first("tracks"),
		"top_album": first("albums"),
		"latest": ser.scrobble(latest[0]) if latest else None,
	}


def wrapped(year):
	w = database.wrapped.get_wrapped(year)
	entries = lambda kind, rows: [ser.chart_entry(kind, e) for e in rows]
	result = {
		**{k: v for k, v in w.items() if k not in ("uri",)},
		"range": ser.timerange(malojatime.wrapped_range(w["year"])),
		"top_artists": entries("artist", w["top_artists"]),
		"top_tracks": entries("track", w["top_tracks"]),
		"top_albums": entries("album", w["top_albums"]),
		"top_artist_track": ser.chart_entry("track", w["top_artist_track"]) if w["top_artist_track"] else None,
		"discoveries": {**w["discoveries"], "top_artists": entries("artist", w["discoveries"]["top_artists"])},
	}
	if w["previous"]:
		result["previous"] = {**w["previous"], "artists": [{**ser.chart_entry("artist", e), "previous_rank": e["previous_rank"]} for e in w["previous"]["artists"]]}
	return result


@route("GET", "/wrapped", scope="read")
def latest_wrapped():
	"""The latest year whose Wrapped period is over"""
	return wrapped(None)


@route("GET", "/wrapped/{year}", scope="read")
def wrapped_of(year):
	return wrapped(year)
