# the frame of the v2 api: routes, the response envelope, errors, auth and cors
#
# the routes of a mounted bottle app are copied into the main server, and the sub app's hooks
# don't run there, so everything a response needs happens in the route decorator

import inspect
import json
import os
import re
import traceback
from urllib.parse import urlencode

from bottle import Bottle, HTTPError, request, response

from doreah.logging import log

from ... import database, images
from ...malojauri import InvalidParameter
from ...pkg_global.conf import auth as admin_auth
from .._apikeys import apikeystore, client_from_request, key_from_request, reads_allowed
from . import _params as params


# every route as the spec writes it, e.g. ("GET", "/artists/{id}")
ROUTES = []
# and as bottle gets it: (method, rule, callback)
_DEFINITIONS = []

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")

CORS_HEADERS = {
	"Access-Control-Allow-Origin": "*",
	"Access-Control-Allow-Headers": "Authorization, Content-Type",
	"Access-Control-Allow-Methods": ", ".join(METHODS + ("OPTIONS",)),
	"Access-Control-Max-Age": "86400",
}

# path parameters that are numbers; bottle only matches the route if they are
INT_PARAMS = ("id", "artist_id", "year")

SPEC = os.path.join(os.path.dirname(__file__), "openapi.json")
with open(SPEC) as f:
	_spec = json.load(f)

# an api key can come in the query of any request
KEY_PARAMS = ("key", "apikey")


class ApiError(Exception):
	def __init__(self, status, type, message, details=None, headers=None):
		super().__init__(message)
		self.status, self.type, self.message, self.details, self.headers = status, type, message, details, headers or {}


class Page:
	"""A list with its pagination, for the envelope"""
	def __init__(self, items, page, per_page, total, fixed_range=None):
		"""fixed_range: a time range for the next pages, as since and until, in place of the request's own"""
		self.items, self.page, self.per_page, self.total, self.fixed_range = items, page, per_page, total, fixed_range

	def envelope(self):
		total_pages = max(1, -(-self.total // self.per_page))
		return {
			"data": self.items,
			"pagination": {
				"page": self.page,
				"per_page": self.per_page,
				"total": self.total,
				"total_pages": total_pages,
				"next": page_url(self.page + 1, self.fixed_range) if self.page < total_pages else None,
				"prev": page_url(self.page - 1) if self.page > 1 else None,
			}
		}


def page_url(page, fixed_range=None):
	# a key given in the query stays out of the links, which clients show and log
	left_out = ("page", *KEY_PARAMS) + (params.RANGE_PARAMS if fixed_range else ())
	query = [(k, v) for k, v in request.query.decode().allitems() if k not in left_out]
	query += [*(fixed_range or {}).items(), ("page", str(page))]
	return request.path + "?" + urlencode(query)


def paginate(items, page, per_page):
	"""One page of a list that is already complete"""
	start = (page - 1) * per_page
	return Page(items[start:start + per_page], page, per_page, len(items))


### auth

SCOPE_RANK = {"scrobble": 1, "full": 2}


def authorize(scope):
	"""Who is asking, if the route needs to know: None for public routes, 'read' for listening data,
	'scrobble' or 'full' for changes"""
	if scope is None:
		return None
	if scope == "read":
		if not reads_allowed(request):
			if key_from_request(request) is not None:
				raise ApiError(401, "invalid_key", "This API key is not known.")
			raise ApiError(401, "auth_required", "This server only answers requests with an API key.")
		return None

	if key_from_request(request) is None:
		# the admin's browser session may do anything
		if admin_auth.check_request(request):
			return {"client": None, "scope": "full", "admin": True}
		raise ApiError(401, "auth_required", "This needs an API key, in an Authorization: Bearer header.")
	client = client_from_request(request)
	if client is None:
		raise ApiError(401, "invalid_key", "This API key is not known.")
	client_scope = apikeystore.scope(client)
	if SCOPE_RANK[client_scope] < SCOPE_RANK[scope]:
		raise ApiError(403, "forbidden", f"This key can only {client_scope}. Give it full access on the API Keys admin page.", {"scope": client_scope, "needed": scope})
	return {"client": client, "scope": client_scope, "admin": False}


### what a route takes, as its spec says

def _resolved(obj):
	while "$ref" in obj:
		section, name = obj["$ref"].split("/")[-2:]
		obj = _spec["components"][section][name]
	return obj


def spec_inputs(method, path):
	"""The query parameters of a route, and the fields its body may have (None when any field is fine)"""
	operation = _spec["paths"][path][method.lower()]
	query = {p["name"] for p in map(_resolved, operation.get("parameters", [])) if p["in"] == "query"}
	schema = _resolved(operation["requestBody"]["content"]["application/json"]["schema"]) if "requestBody" in operation else {}
	fields = set(schema["properties"]) if schema.get("additionalProperties") is False else None
	return query, fields


def check_inputs(query, fields):
	"""Anything a route doesn't take is a 400, so a misspelled or v1 parameter doesn't go unnoticed"""
	# the value isn't repeated: it could be a key sent under another name
	for name in request.query:
		if name not in query and name not in KEY_PARAMS:
			raise InvalidParameter(name, "(not a parameter of this endpoint)")
	try:
		request.query.decode()
	except UnicodeError:
		raise InvalidParameter("query", "(not valid UTF-8)")
	if fields is not None:
		for name in params.body():
			if name not in fields:
				raise InvalidParameter(name, "(not a field of this request)")


### errors

def missing_entity(e):
	"""What a request named that doesn't exist, in v2's words"""
	named = e.entitydict if isinstance(e.entitydict, dict) else {"name": e.entitydict}
	named = {"title" if k == "albumtitle" else k: v for k, v in named.items()}
	return {"type": e.entitytype.lower(), **{k: named[k] for k in ("id", "name", "title", "artists") if k in named}}


def existing_entity(e):
	from . import _serialize as ser
	kinds = {
		database.exceptions.ArtistExists: (database.sqldb.get_artist_id, database.sqldb.get_artist, ser.artist),
		database.exceptions.TrackExists: (database.sqldb.get_track_id, database.sqldb.get_track, ser.track),
		database.exceptions.AlbumExists: (database.sqldb.get_album_id, database.sqldb.get_album, ser.album),
	}
	get_id, get_entity, serialize = kinds[type(e)]
	id = get_id(e.entitydict, create_new=False, use_aliases=False)
	return serialize(get_entity(id), id)


def to_error(e):
	"""The status and error object for anything a handler raises"""
	from . import _serialize as ser
	exc = database.exceptions
	if isinstance(e, ApiError):
		return e
	if isinstance(e, InvalidParameter):
		return ApiError(400, "invalid_parameter", str(e), {"parameter": e.name, "value": e.value})
	if isinstance(e, exc.AmbiguousEntity):
		candidates = [ser.track(c) if 'title' in c else ser.album(c) for c in e.candidates]
		return ApiError(409, "ambiguous_entity", "More than one entity has this title. Add its artists to choose one.", {"candidates": candidates})
	if isinstance(e, exc.EntityDoesNotExist):
		return ApiError(404, "not_found", f"This {e.entitytype.lower()} does not exist.", {"entity": missing_entity(e)})
	if isinstance(e, exc.MissingScrobbleParameters):
		return ApiError(400, "invalid_parameter", "The scrobble needs an artist and a title.", {"parameter": "artists", "value": None})
	if isinstance(e, exc.MissingEntityParameter):
		return ApiError(400, "invalid_parameter", "This needs an artist, a track or an album.")
	if isinstance(e, exc.DuplicateTimestamp):
		existing = e.existing_scrobble or database.sqldb.get_scrobble(timestamp=e.rejected_scrobble["time"])
		return ApiError(409, "duplicate_timestamp", "A different scrobble already has this timestamp.", {"existing": ser.scrobble(existing)})
	if isinstance(e, exc.EntityExists):
		return ApiError(409, "exists", "This already exists. Consider merging instead.", {"existing": existing_entity(e)})
	if isinstance(e, exc.DatabaseNotBuilt):
		return ApiError(503, "not_ready", "The database is being upgraded. Try again later.", headers={"Retry-After": "120"})
	if isinstance(e, images.MalformedB64):
		return ApiError(400, "invalid_parameter", "The image is not valid base 64.", {"parameter": "b64"})
	if isinstance(e, database.wrapped.WrappedError):
		return ApiError(404, "not_found", str(e))
	if isinstance(e, HTTPError):
		return ApiError(e.status_code, "error", e.body if isinstance(e.body, str) else "Error")
	printable = traceback.format_exc().encode("utf-8", "backslashreplace").decode("utf-8")
	log(f"Error in v2 API: {printable}")
	return ApiError(500, "server_error", "The server ran into a problem. The log has the details.")


def error_response(e):
	response.status = e.status
	for name, value in e.headers.items():
		response.set_header(name, value)
	error = {"type": e.type, "message": e.message}
	if e.details is not None:
		error["details"] = e.details
	return {"error": error}


### routes

def route(method, path, scope=None, envelope=True, needs_db=None):
	"""Registers a handler. It gets the path parameters, and 'auth' if it asks for it.
	It returns the data, a Page, or None for 204 No Content. Without the envelope, the data is the whole response.
	Routes with a scope use the database, so they wait while it's being upgraded, unless needs_db says otherwise."""
	needs_db = (scope is not None) if needs_db is None else needs_db
	rule = re.sub(r"\{(\w+)\}", lambda m: f"<{m[1]}:int>" if m[1] in INT_PARAMS else f"<{m[1]}>", path)

	def decorator(func):
		wants_auth = "auth" in inspect.signature(func).parameters
		inputs = spec_inputs(method, path)

		def callback(**urlargs):
			for name, value in CORS_HEADERS.items():
				response.set_header(name, value)
			try:
				who = authorize(scope)
				check_inputs(*inputs)
				if needs_db and not database.dbstatus["healthy"]:
					raise database.exceptions.DatabaseNotBuilt()
				result = func(**urlargs, **({"auth": who} if wants_auth else {}))
			except Exception as e:
				return error_response(to_error(e))
			if result is None:
				response.status = 204
				return ""
			if isinstance(result, Page):
				return result.envelope()
			return {"data": result} if envelope else result

		callback.__name__ = func.__name__
		_DEFINITIONS.append((method, rule, callback))
		ROUTES.append((method, path))
		return func

	return decorator


def build_app():
	"""A bottle app with every route. Mounting changes an app's routes, so each server gets its own."""
	app = Bottle()
	for method, rule, callback in _DEFINITIONS:
		app.route(rule, method=method, callback=callback)

	# then the routes for preflights and unknown paths
	@app.route("/<path:path>", method="OPTIONS")
	def preflight(path):
		for name, value in CORS_HEADERS.items():
			response.set_header(name, value)
		response.status = 204
		return ""

	def unknown(path=""):
		for name, value in CORS_HEADERS.items():
			response.set_header(name, value)
		allowed = [m for m in METHODS if m != request.method and _route_exists(app, m, "/" + path)]
		if allowed:
			e = ApiError(405, "method_not_allowed", f"{request.method} is not allowed here.", {"allowed": allowed}, {"Allow": ", ".join(allowed)})
		else:
			e = ApiError(404, "not_found", "There is no such endpoint. /openapi.json lists them all.")
		return error_response(e)

	for method in METHODS:
		app.route("/<path:path>", method=method, callback=unknown)
		app.route("/", method=method, callback=unknown)
	return app


def _route_exists(app, method, path):
	try:
		target, _ = app.router.match({"REQUEST_METHOD": method, "PATH_INFO": path})
	except HTTPError:
		return False
	return target.callback.__name__ != "unknown"
