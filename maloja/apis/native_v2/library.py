# artists, tracks and albums: lists, details by id or by name, and what belongs to them

from ... import database
from ...database import sqldb
from . import _params as params
from . import _serialize as ser
from ._core import route, paginate


def by_name(name):
	return name.lower()


### details

def artist_detail(name, id):
	info = database.artist_info(artist=name)
	credited = info.get("replace")
	return {
		**ser.artist(name, id),
		"stats": ser.stats(info),
		# the artists credited as this one ('count as' rules)
		"associated": [ser.artist_ref(a) for a in info.get("associated", [])],
		# who this artist's scrobbles count for, if anyone
		"credited_as": ser.artist_ref(credited) if credited else None,
		"is_album_artist": info["isalbumartist"],
	}


def track_detail(trackdict, id):
	info = database.track_info(track=trackdict)
	return {**ser.track(info["track"], id), "stats": ser.stats(info)}


def album_detail(albumdict, id):
	info = database.album_info(album=albumdict)
	return {**ser.album(info["album"], id), "stats": ser.stats(info)}


@route("GET", "/artists/{id}", scope="read")
def get_artist(id):
	return artist_detail(params.artist_name(id), id)


@route("GET", "/tracks/{id}", scope="read")
def get_track(id):
	return track_detail(params.track_by_id(id), id)


@route("GET", "/albums/{id}", scope="read")
def get_album(id):
	return album_detail(params.album_by_id(id), id)


@route("GET", "/artists/lookup", scope="read")
def lookup_artist():
	name = params.text("artist")
	if name is None:
		raise params.InvalidParameter("artist", None)
	name = params.known_artist(name)
	return artist_detail(name, sqldb.get_artist_id(name, create_new=False))


@route("GET", "/tracks/lookup", scope="read")
def lookup_track():
	title = params.text("title")
	if title is None:
		raise params.InvalidParameter("title", None)
	id, track = params.known_track(params.texts("artist"), title)
	return track_detail(track, id)


@route("GET", "/albums/lookup", scope="read")
def lookup_album():
	title = params.text("album")
	if title is None:
		raise params.InvalidParameter("album", None)
	id, album = params.known_album(params.texts("artist"), title)
	return album_detail(album, id)


### lists

@route("GET", "/artists", scope="read")
def list_artists():
	page, per_page = params.pagination()
	names = sorted(database.get_artists(), key=by_name)
	result = paginate(names, page, per_page)
	result.items = [ser.artist(n) for n in result.items]
	return result


@route("GET", "/tracks", scope="read")
def list_tracks():
	"""All tracks, or an artist's, with their scrobbles in the time range"""
	filters = params.entity_filter(allowed=("artist",))
	rng = params.timerange()
	page, per_page = params.pagination()
	tracks = sorted(database.get_tracks(artist=filters.get("artist"), timerange=rng), key=lambda t: by_name(t["title"]))
	result = paginate(tracks, page, per_page)
	result.items = [{**ser.track(t), "scrobbles": t["scrobbles"]} for t in result.items]
	return result


@route("GET", "/albums", scope="read")
def list_albums():
	"""All albums, or the albums of an artist"""
	filters = params.entity_filter(allowed=("artist",))
	page, per_page = params.pagination()
	albums = sorted(database.get_albums(artist=filters.get("artist")), key=lambda a: by_name(a["albumtitle"]))
	result = paginate(albums, page, per_page)
	result.items = [ser.album(a) for a in result.items]
	return result


### what belongs to an entity

@route("GET", "/artists/{id}/tracks", scope="read")
def artist_tracks(id):
	"""The artist's tracks as a chart for the time range"""
	name = params.artist_name(id)
	rng = params.timerange()
	page, per_page = params.pagination()
	chart = database.get_charts_tracks(artist=name, associated=params.flag("associated"), timerange=rng)
	result = paginate(chart, page, per_page)
	result.items = [ser.chart_entry("track", e) for e in result.items]
	return result


@route("GET", "/artists/{id}/albums", scope="read")
def artist_albums(id):
	"""The artist's own albums, and the albums they appear on"""
	albums = database.get_albums_artist_appears_on(artist=params.artist_name(id))
	return {
		"own": [ser.album(a) for a in albums["own_albums"]],
		"appears_on": [ser.album(a) for a in albums["appears_on"]],
	}


@route("GET", "/albums/{id}/tracks", scope="read")
def album_tracks(id):
	"""The album's tracks as a chart for the time range"""
	album = params.album_by_id(id)
	rng = params.timerange()
	page, per_page = params.pagination()
	chart = database.get_charts_tracks(album=album, timerange=rng)
	result = paginate(chart, page, per_page)
	result.items = [ser.chart_entry("track", e) for e in result.items]
	return result
