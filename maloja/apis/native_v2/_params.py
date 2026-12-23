# query and body parameters of the v2 api, checked: a bad value is a 400 that names the parameter

import json

from bottle import request

from ... import database
from ...database import sqldb
from ...malojatime import get_range_object, InvalidTime, MTRangeExact
from ...malojauri import InvalidParameter, FLAG_VALUES, MAX_AMOUNT, int_param

exc = database.exceptions


def text(name, default=None):
	value = request.query.getunicode(name)
	return default if value is None or value == "" else value


def texts(name):
	# decoded like getunicode: getall gives the raw latin-1 reading of the utf-8 bytes
	return [v for v in request.query.decode().getall(name) if v != ""]


def integer(name, default=None, min=None, max=MAX_AMOUNT):
	value = request.query.get(name)
	if value is None or value == "":
		return default
	return int_param(name, value, min=min, max=max)


def flag(name, default=False):
	value = request.query.get(name)
	if value is None or value == "":
		return default
	try:
		return FLAG_VALUES[value.lower()]
	except KeyError:
		raise InvalidParameter(name, value)


def choice(name, options, default):
	value = text(name, default)
	if value not in options:
		raise InvalidParameter(name, value)
	return value


def pagination(default_per_page=50, max_per_page=500):
	return integer("page", 1, min=1), integer("per_page", default_per_page, min=1, max=max_per_page)


RANGE_PARAMS = ("in", "from", "to", "since", "until")
START_OF_YEAR_9999 = 253370764800


def timerange():
	"""The time range of a request: since/until in unix seconds, or in/from/to as on the website
	('2024', '2024/06', '2024-06-01', '2024/W23', 'today', 'thismonth', 'alltime' …)"""
	since, until = integer("since", min=0, max=START_OF_YEAR_9999), integer("until", min=0, max=START_OF_YEAR_9999)
	words = {name: text(name) for name in ("in", "from", "to")}
	if since is not None or until is not None:
		for name, value in words.items():
			if value is not None:
				raise InvalidParameter(name, value + " (use either since/until or in/from/to)")
		return MTRangeExact(since, until)
	try:
		return get_range_object(since=words["from"], to=words["to"], within=words["in"])
	except InvalidTime as e:
		raise InvalidParameter(next(n for n, v in words.items() if v == e.value), e.value)


def artist_name(id):
	try:
		return sqldb.get_artist(id)
	except (IndexError, OverflowError):
		raise exc.ArtistDoesNotExist({"id": id})


def track_by_id(id):
	try:
		return sqldb.get_track(id)
	except (IndexError, OverflowError):
		raise exc.TrackDoesNotExist({"id": id})


def album_by_id(id):
	try:
		return sqldb.get_album(id)
	except (IndexError, OverflowError):
		raise exc.AlbumDoesNotExist({"id": id})


def known_artist(name):
	"""The artist's name as the database has it (an alias leads to its artist)"""
	id = sqldb.get_artist_id(name, create_new=False)
	if id is None:
		raise exc.ArtistDoesNotExist(name)
	return sqldb.get_artist(id)


def known_track(artists, title):
	"""The track with this title and these artists in any order, or the only one with this title"""
	if any(sqldb.get_artist_id(a, create_new=False) is None for a in artists):
		raise exc.TrackDoesNotExist({"artists": artists, "title": title})
	track = database.resolve_track({"artists": artists, "title": title})
	id = sqldb.get_track_id(track, create_new=False)
	if id is None:
		raise exc.TrackDoesNotExist({"artists": artists, "title": title})
	return id, sqldb.get_track(id)


def known_album(artists, title):
	"""The album with this title and these artists in any order, or the only one with this title"""
	if any(sqldb.get_artist_id(a, create_new=False) is None for a in artists):
		raise exc.AlbumDoesNotExist({"artists": artists, "title": title})
	album = database.resolve_album({"artists": artists, "albumtitle": title})
	id = sqldb.get_album_id(album, create_new=False)
	if id is None:
		raise exc.AlbumDoesNotExist({"artists": artists, "title": title})
	return id, sqldb.get_album(id)


FILTER_KEYS = ("artist_id", "track_id", "album_id", "title", "album")


def entity_filter(allowed=("artist", "track", "album")):
	"""What a request narrows down to, as the database's filter keys:
	artist_id or artist=name; track_id or title= with artist= (repeatable, any order); album_id or album= with artist="""
	given = [k for k in FILTER_KEYS if text(k) is not None]
	artists = texts("artist")
	if len(given) > 1:
		raise InvalidParameter(given[1], text(given[1]) + f" (choose one of {', '.join(given)})")
	# artist names go with a title or an album, or stand alone, but not with an id
	if given and given[0].endswith("_id") and artists:
		raise InvalidParameter(given[0], text(given[0]) + " (choose the id or the names)")
	kind = given[0] if given else ("artist" if artists else None)

	if kind is None:
		return {}
	if kind in ("artist_id", "artist"):
		if "artist" not in allowed:
			raise InvalidParameter(kind, text(kind) or artists[0])
		if kind == "artist" and len(artists) > 1:
			raise InvalidParameter("artist", artists[1] + " (one artist, or add title or album)")
		name = artist_name(integer("artist_id")) if kind == "artist_id" else known_artist(artists[0])
		return {"artist": name, "associated": flag("associated")}
	if kind in ("track_id", "title"):
		if "track" not in allowed:
			raise InvalidParameter(kind, text(kind))
		track = track_by_id(integer("track_id")) if kind == "track_id" else known_track(artists, text("title"))[1]
		return {"track": track}
	if "album" not in allowed:
		raise InvalidParameter(kind, text(kind))
	album = album_by_id(integer("album_id")) if kind == "album_id" else known_album(artists, text("album"))[1]
	return {"album": album}


def body():
	"""The JSON body of a request, which must be an object"""
	try:
		data = request.json
	except Exception:
		data = None
	if data is None and request.content_length:
		raise InvalidParameter("body", "not a JSON object")
	data = data or {}
	if not isinstance(data, dict):
		raise InvalidParameter("body", "not a JSON object")
	for name, value in data.items():
		try:
			json.dumps({name: value}, ensure_ascii=False).encode("utf-8")
		except UnicodeEncodeError:
			raise InvalidParameter(name, "(not valid unicode)")
	return data
