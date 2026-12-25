# the objects of the v2 api, built from the database's dicts
# ids come from the cached lookups, never creating anything; urls are relative to the server

from urllib.parse import urlencode

from ... import images
from ...database import sqldb
from ...malojatime import MTRangeExact
from ...malojauri import create_uri


def artist_ref(name):
	return {"id": sqldb.get_artist_id(name, create_new=False), "name": name}


def artist(name, id=None):
	id = sqldb.get_artist_id(name, create_new=False) if id is None else id
	return {
		"id": id,
		"name": name,
		"image_url": images.get_artist_image(artist_id=id, lookup=False) if images.has_image(artist=name) else None,
		"url": create_uri("/artist", {"artist": name}),
	}


def album_ref(albumdict):
	if not albumdict:
		return None
	return {
		"id": albumdict.get("id") or sqldb.get_album_id(albumdict, create_new=False),
		"title": albumdict["albumtitle"],
		"artists": [artist_ref(a) for a in albumdict.get("artists") or []],
	}


def album(albumdict, id=None):
	ref = album_ref(albumdict)
	if id is not None:
		ref["id"] = id
	return {
		**ref,
		"image_url": images.get_album_image(album_id=ref["id"], lookup=False) if images.has_image(album=albumdict) else None,
		"url": create_uri("/album", {"album": albumdict}),
	}


def track(trackdict, id=None):
	id = sqldb.get_track_id(trackdict, create_new=False) if id is None else id
	return {
		"id": id,
		"title": trackdict["title"],
		"artists": [artist_ref(a) for a in trackdict["artists"]],
		"album": album_ref(trackdict.get("album")),
		"length": trackdict.get("length"),
		"image_url": images.get_track_image(track=trackdict, track_id=id, lookup=False) if images.has_image(track=trackdict) else None,
		"url": create_uri("/track", {"track": trackdict}),
	}


def scrobble(scrobbledict):
	return {
		# a scrobble's timestamp is its key
		"id": scrobbledict["time"],
		"time": scrobbledict["time"],
		"duration": scrobbledict.get("duration"),
		"origin": scrobbledict.get("origin"),
		"track": track(scrobbledict["track"]),
	}


def chart_entry(kind, entry):
	"""A row of the database's charts: its rank, scrobbles and entity"""
	if kind == "artist":
		row = {"artist": artist(entry["artist"], entry.get("artist_id")), "real_scrobbles": entry.get("real_scrobbles", entry["scrobbles"])}
		if "associated_artists" in entry:
			row["associated_artists"] = [artist_ref(a) for a in entry["associated_artists"]]
	elif kind == "track":
		row = {"track": track(entry["track"], entry.get("track_id"))}
	else:
		row = {"album": album(entry["album"], entry.get("album_id"))}
	return {"rank": entry["rank"], "scrobbles": entry["scrobbles"], **row}


def stats(info):
	"""The all-time standing from database.artist_info, track_info or album_info"""
	medals = info.get("medals") or {}
	return {
		"scrobbles": info["scrobbles"],
		"rank": info.get("position"),
		"certification": info.get("certification"),
		"medals": {kind: [int(y) if str(y).isdigit() else y for y in medals.get(kind, [])] for kind in ("gold", "silver", "bronze")},
		"top_weeks": info.get("topweeks", 0),
	}


def timerange(rng):
	if rng is None or rng.unlimited():
		return {"from": None, "to": None, "label": "All time", "query": "in=alltime"}
	return {
		"from": rng.first_stamp(),
		"to": rng.last_stamp(),
		"label": rng.desc(),
		"query": range_query(rng),
	}


def range_query(rng):
	"""The range as v2 query parameters, so a client can send it back"""
	keys = rng.urikeys()
	# the website calls the start of a period 'since', which in v2 means unix seconds
	if not isinstance(rng, MTRangeExact):
		keys = {("from" if k == "since" else k): v for k, v in keys.items()}
	return urlencode(keys, safe="/")
