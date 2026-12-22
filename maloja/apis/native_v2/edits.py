# changes to the library, for keys with full access: renames, merges, artists and albums of tracks, images

import base64
import binascii
import io
import re

from PIL import Image

from ... import database, images
from ...database import sqldb
from ...malojauri import InvalidParameter
from . import _params as params
from . import _serialize as ser
from ._core import route


def name_in(data, field):
	value = data.get(field)
	if not isinstance(value, str) or not value.strip():
		raise InvalidParameter(field, value)
	return value.strip()


def ids_in(data, field, target, lookup):
	value = data.get(field)
	if not isinstance(value, list) or not value or not all(isinstance(i, int) and not isinstance(i, bool) for i in value):
		raise InvalidParameter(field, value)
	if target in value:
		raise InvalidParameter(field, f"{value} (can't merge {target} into itself)")
	for id in value:
		lookup(id)
	return value


### renames

@route("PATCH", "/artists/{id}", scope="full")
def rename_artist(id):
	params.artist_name(id)
	name = name_in(params.body(), "name")
	database.edit_artist(id, name)
	return ser.artist(params.artist_name(id), id)


@route("PATCH", "/tracks/{id}", scope="full")
def rename_track(id):
	params.track_by_id(id)
	database.edit_track(id, {"title": name_in(params.body(), "title")})
	return ser.track(params.track_by_id(id), id)


@route("PATCH", "/albums/{id}", scope="full")
def rename_album(id):
	params.album_by_id(id)
	database.edit_album(id, {"albumtitle": name_in(params.body(), "title")})
	return ser.album(params.album_by_id(id), id)


### merges: the sources go into the one in the path

@route("POST", "/artists/{id}/merge", scope="full")
def merge_artists(id):
	params.artist_name(id)
	database.merge_artists(id, ids_in(params.body(), "source_ids", id, params.artist_name))
	return ser.artist(params.artist_name(id), id)


@route("POST", "/tracks/{id}/merge", scope="full")
def merge_tracks(id):
	params.track_by_id(id)
	database.merge_tracks(id, ids_in(params.body(), "source_ids", id, params.track_by_id))
	return ser.track(params.track_by_id(id), id)


@route("POST", "/albums/{id}/merge", scope="full")
def merge_albums(id):
	params.album_by_id(id)
	database.merge_albums(id, ids_in(params.body(), "source_ids", id, params.album_by_id))
	return ser.album(params.album_by_id(id), id)


### who a track or album is by, and a track's album

def changed_artists(artists, name, remove):
	return [a for a in artists if a != name] if remove else artists + [name]


# a change of artists can make a track or album the same as another one, which it's then merged into,
# so the answer is whichever is left, found by its new artists
def unchanged(artists, name, remove):
	"""Adding an artist who's there already, or removing one who isn't, changes nothing"""
	return (name in artists) != remove


def track_artist(id, artist_id, remove):
	track = params.track_by_id(id)
	name = params.artist_name(artist_id)
	if unchanged(track["artists"], name, remove):
		return ser.track(track, id)
	if remove and track["artists"] == [name]:
		raise InvalidParameter("artist_id", f"{artist_id} (a track needs at least one artist)")
	database.associate_tracks_to_artist(artist_id, [id], remove=remove)
	left = sqldb.get_track_id({"artists": changed_artists(track["artists"], name, remove), "title": track["title"]}, create_new=False) or id
	return ser.track(params.track_by_id(left), left)


@route("POST", "/tracks/{id}/artists/{artist_id}", scope="full")
def add_track_artist(id, artist_id):
	return track_artist(id, artist_id, remove=False)


@route("DELETE", "/tracks/{id}/artists/{artist_id}", scope="full")
def remove_track_artist(id, artist_id):
	return track_artist(id, artist_id, remove=True)


def album_artist(id, artist_id, remove):
	album = params.album_by_id(id)
	name = params.artist_name(artist_id)
	# an album can lose its last artist: no artists means various artists
	if unchanged(album["artists"] or [], name, remove):
		return ser.album(album, id)
	database.associate_albums_to_artist(artist_id, [id], remove=remove)
	left = sqldb.get_album_id({"artists": changed_artists(album["artists"] or [], name, remove), "albumtitle": album["albumtitle"]}, create_new=False) or id
	return ser.album(params.album_by_id(left), left)


@route("POST", "/albums/{id}/artists/{artist_id}", scope="full")
def add_album_artist(id, artist_id):
	return album_artist(id, artist_id, remove=False)


@route("DELETE", "/albums/{id}/artists/{artist_id}", scope="full")
def remove_album_artist(id, artist_id):
	return album_artist(id, artist_id, remove=True)


@route("PUT", "/tracks/{id}/album", scope="full")
def set_track_album(id):
	params.track_by_id(id)
	data = params.body()
	if "album_id" not in data:
		raise InvalidParameter("album_id", None)
	album_id = data["album_id"]
	if album_id is not None:
		if not isinstance(album_id, int) or isinstance(album_id, bool):
			raise InvalidParameter("album_id", album_id)
		params.album_by_id(album_id)
	# no album takes the track off its album
	database.associate_tracks_to_album(album_id, [id])
	return ser.track(params.track_by_id(id), id)


### images

# the image types the server shows (server.py), and what Pillow calls them
IMAGE_TYPES = {"jpeg": "JPEG", "jpg": "JPEG", "png": "PNG", "gif": "GIF"}


def image_in(data):
	"""A data URL of a real jpeg, png or gif image"""
	value = data.get("b64")
	match = re.fullmatch(r"data:image/(\w+);base64,(.+)", value) if isinstance(value, str) else None
	try:
		if not match or match[1].lower() not in IMAGE_TYPES: raise ValueError
		with Image.open(io.BytesIO(base64.b64decode(match[2], validate=True))) as image:
			if image.format != IMAGE_TYPES[match[1].lower()]: raise ValueError
			image.verify()
	except (ValueError, binascii.Error, OSError, SyntaxError):
		shown = (value[:40] + "…") if isinstance(value, str) else repr(value)
		raise InvalidParameter("b64", shown + " (a jpeg, png or gif data URL)")
	return f"data:image/{match[1].lower()};base64,{match[2]}"


@route("PUT", "/artists/{id}/image", scope="full")
def set_artist_image(id):
	name = params.artist_name(id)
	return {"image_url": images.set_image(image_in(params.body()), artist=name)}


@route("PUT", "/tracks/{id}/image", scope="full")
def set_track_image(id):
	track = params.track_by_id(id)
	return {"image_url": images.set_image(image_in(params.body()), artists=track["artists"], title=track["title"])}


@route("PUT", "/albums/{id}/image", scope="full")
def set_album_image(id):
	album = params.album_by_id(id)
	return {"image_url": images.set_image(image_in(params.body()), artists=album["artists"] or [], albumtitle=album["albumtitle"])}
