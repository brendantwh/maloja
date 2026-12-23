import time

from bottle import response

from ... import database
from ...database import sqldb
from ...malojauri import InvalidParameter, MAX_AMOUNT
from . import _params as params
from . import _serialize as ser
from ._core import route, Page, ApiError


def stored_scrobble(id):
	try:
		return sqldb.get_scrobble(timestamp=id)
	except (IndexError, OverflowError):
		raise ApiError(404, "not_found", "This scrobble does not exist.", {"entity": {"type": "scrobble", "id": id}})


def range_up_to(newest, rng):
	"""The same range without anything newer, so scrobbles that arrive meanwhile don't shift the next pages"""
	open_start = rng.unlimited() or getattr(rng, "since", rng) is None
	return {**({} if open_start else {"since": max(0, rng.first_stamp())}), "until": newest}


@route("GET", "/scrobbles", scope="read")
def list_scrobbles():
	filters = params.entity_filter()
	rng = params.timerange()
	order = params.choice("order", ("desc", "asc"), "desc")
	page, per_page = params.pagination()
	items = database.get_scrobbles(**filters, timerange=rng, reverse=(order == "desc"), page=page - 1, perpage=per_page)
	total = database.get_scrobbles_num(**filters, timerange=rng)
	fixed_range = range_up_to(items[0]["time"], rng) if items and page == 1 and order == "desc" else None
	return Page([ser.scrobble(s) for s in items], page, per_page, total, fixed_range)


@route("GET", "/scrobbles/{id}", scope="read")
def get_scrobble(id):
	return ser.scrobble(stored_scrobble(id))


def whole_number(min, max):
	return lambda v: isinstance(v, int) and not isinstance(v, bool) and min <= v <= max


DAY = 24 * 60 * 60


def scrobble_time(v):
	return whole_number(1, int(time.time()) + DAY)(v)


SCROBBLE_FIELDS = {
	# field: (type check, key for the database, required)
	"artists": (lambda v: isinstance(v, list) and v and all(isinstance(a, str) and a.strip() for a in v), "track_artists", True),
	"title": (lambda v: isinstance(v, str) and v.strip(), "track_title", True),
	"album": (lambda v: isinstance(v, str) and v.strip(), "album_title", False),
	# [] means various artists; leave it out to take the track artists
	"album_artists": (lambda v: isinstance(v, list) and all(isinstance(a, str) and a.strip() for a in v), "album_artists", False),
	"time": (scrobble_time, "scrobble_time", False),
	"duration": (whole_number(0, MAX_AMOUNT), "scrobble_duration", False),
	"length": (whole_number(0, MAX_AMOUNT), "track_length", False),
	"fix": (lambda v: isinstance(v, bool), None, False),
}


def rawscrobble_from(data):
	raw = {}
	for name, (valid, key, required) in SCROBBLE_FIELDS.items():
		if name not in data or data[name] is None:
			if required:
				raise InvalidParameter(name, None)
			continue
		if not valid(data[name]):
			raise InvalidParameter(name, data[name])
		if key:
			raw[key] = data[name]
	return raw


@route("POST", "/scrobbles", scope="scrobble")
def submit_scrobble(auth):
	data = params.body()
	raw = rawscrobble_from(data)
	client = auth["client"] or "browser"
	exc = database.exceptions
	try:
		result = database.incoming_scrobble(raw, fix=data.get("fix", True), client=client, api="native/v2")
	except exc.DuplicateScrobble as e:
		# already there: nothing is added, and the client can stop sending it
		return {"created": False, "scrobble": ser.scrobble(stored_scrobble(e.scrobble["time"]))}
	except exc.DoubleScrobble as e:
		return {"created": False, "scrobble": ser.scrobble(e.scrobble)}
	response.status = 201
	return {"created": True, "scrobble": ser.scrobble(stored_scrobble(result["time"]))}


@route("DELETE", "/scrobbles/{id}", scope="full")
def delete_scrobble(id):
	stored_scrobble(id)
	database.remove_scrobble(id)


@route("POST", "/scrobbles/{id}/reparse", scope="full")
def reparse_scrobble(id):
	stored_scrobble(id)
	changed = database.reparse_scrobble(id)
	return {"changed": bool(changed), "scrobble": ser.scrobble(stored_scrobble(id))}
