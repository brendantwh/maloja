import os
import math
import traceback

from bottle import request, response, static_file, FormsDict, HTTPResponse

from inspect import signature

from doreah.logging import log

# nimrodel API
from nimrodel import EAPI as API
from nimrodel import Multi


from .. import database
from ..database import duplicates, reparse
from ..pkg_global.conf import malojaconfig, data_dir, auth



from ..__pkginfo__ import VERSION
from ..malojauri import uri_to_internal, compose_querystring, internal_to_uri, create_uri, InvalidParameter, int_param, MAX_AMOUNT
from .. import images
from ._apikeys import apikeystore, api_key_correct, reads_allowed, SCOPES












api = API(delay=True)
api.__apipath__ = "mlj_1"


class ReadsNeedKey(Exception): pass




errors = {
	database.exceptions.MissingScrobbleParameters: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'missing_scrobble_data',
			'value':e.params,
			'desc':"The scrobble is missing needed parameters."
		}
	}),
	database.exceptions.MissingEntityParameter: lambda e: (400,{
		"status":"error",
		"error":{
			'type':'missing_entity_parameter',
			'value':None,
			'desc':"This API call is not valid without an entity (track or artist)."
		}
	}),
	database.exceptions.EntityExists: lambda e: (409,{
		"status":"failure",
		"error":{
			'type':'entity_exists',
			'value':e.entitydict,
			'desc':"This entity already exists in the database. Consider merging instead."
		}
	}),
	database.exceptions.DoubleScrobble: lambda e: (200,{
		"status": "success",
		"desc": "This track was recently scrobbled. The submitted scrobble was not added.",
		"track": {},
		"warnings": [{
			'type': 'double_scrobble',
			'value': e.scrobble,
			'desc': 'This track was already scrobbled within the double scrobble window. The submitted scrobble was not added.'
		}]
	}),
	database.exceptions.DatabaseNotBuilt: lambda e: (503,{
		"status":"error",
		"error":{
			'type':'server_not_ready',
			'value':'db_upgrade',
			'desc':"The database is being upgraded. Please try again later."
		}
	}),
	database.exceptions.EntityDoesNotExist: lambda e: (404,{
		"status":"error",
		"error":{
			'type':'entity_does_not_exist',
			'value':e.entitydict,
			'desc':"This entity does not exist in the database."
		}
	}),
	InvalidParameter: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'invalid_parameter',
			'value':{'parameter':e.name,'value':e.value},
			'desc':str(e)
		}
	}),
	database.exceptions.AmbiguousEntity: lambda e: (409,{
		"status":"error",
		"error":{
			'type':'ambiguous_entity',
			'value':e.candidates,
			'desc':"More than one entity has this title. Add its artists to choose one."
		}
	}),
	database.exceptions.DuplicateTimestamp: lambda e: (409,{
		"status":"error",
		"error":{
			'type':'duplicate_timestamp',
			'value':e.rejected_scrobble,
			'desc':"A scrobble is already registered with this timestamp."
		}
	}),
	database.exceptions.DuplicateScrobble: lambda e: (200,{
		"status": "success",
		"desc": "The scrobble is present in the database.",
		"track": {},
		"warnings": [{
			'type': 'scrobble_exists',
			'value': None,
			'desc': 'This scrobble exists in the database (same timestamp and track). The submitted scrobble was not added.'
		}]
	}),
	database.rules.RuleError: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'invalid_rule',
			'value':None,
			'desc':str(e)
		}
	}),
	database.wrapped.WrappedError: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'invalid_request',
			'value':None,
			'desc':str(e)
		}
	}),
	duplicates.DuplicateError: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'invalid_request',
			'value':None,
			'desc':str(e)
		}
	}),
	reparse.JobRunning: lambda e: (409,{
		"status":"failure",
		"error":{
			'type':'job_running',
			'value':None,
			'desc':str(e)
		}
	}),
	reparse.PreviewOutdated: lambda e: (409,{
		"status":"failure",
		"error":{
			'type':'preview_outdated',
			'value':None,
			'desc':str(e)
		}
	}),
	images.MalformedB64: lambda e: (400,{
		"status":"failure",
		"error":{
			'type':'malformed_b64',
			'value':None,
			'desc':"The provided base 64 string is not valid."
		}
	}),
	ReadsNeedKey: lambda e: (401,{
		"status":"failure",
		"error":{
			'type':'authentication_required',
			'value':None,
			'desc':"This server only answers requests with an API key."
		}
	}),
	# for http errors, use their status code
	Exception: lambda e: (getattr(e,'status_code',500),{
		"status":"failure",
		"error":{
			'type':'unknown_error',
			# the full error can contain internals like sql, that only goes into the log
			'value':type(e).__name__,
			'desc':"The server has encountered an exception."
		}
	})
}


# decorator to catch exceptions and return proper json responses
def catch_exceptions(func):
	def protector(*args,**kwargs):
		try:
			return func(*args,**kwargs)
		except Exception as e:
			log(f"Error in API function {func.__name__}: {traceback.format_exc()}")
			for etype in errors:
				if isinstance(e,etype):
					errorhandling = errors[etype](e)
					response.status = errorhandling[0]
					return errorhandling[1]

	protector.__doc__ = func.__doc__
	protector.__annotations__ = func.__annotations__
	protector.__name__ = f"EXCPR_{func.__name__}"
	return protector


# decorator for endpoints that read listening data: with api_reads_require_key on,
# they need an api key (Authorization header or key in the query) or the admin's login
def reads_need_key(func):
	def wrapper(*args,**kwargs):
		if not reads_allowed(request):
			raise ReadsNeedKey()
		kwargs.pop("key",None)
		kwargs.pop("apikey",None)
		return func(*args,**kwargs)

	wrapper.__doc__ = func.__doc__
	wrapper.__annotations__ = func.__annotations__
	wrapper.__name__ = f"RDKEY_{func.__name__}"
	return wrapper


# decorator to expand the docstring with common arguments for the API explorer. DOESNT WRAP
def add_common_args_to_docstring(filterkeys=False,limitkeys=False,delimitkeys=False,amountkeys=False):
	def decorator(func):
		timeformats = "Possible formats include '2022', '2022/08', '2022/08/01', '2022/W42', 'today', 'thismonth', 'monday', 'august'"

		if filterkeys:
			func.__doc__ += f"""
				:param string title: Track title
				:param string albumtitle: Album title
				:param string artist: Artist. With title or albumtitle, the track's or album's artists, in any order. Can be specified multiple times.
				:param bool associated: Whether to include associated artists.
				"""
		if limitkeys:
			func.__doc__ += f"""
				:param string from: Start of the desired time range. Can also be called since or start. {timeformats}
				:param string until: End of the desired range. Can also be called to or end. {timeformats}
				:param string in: Desired range. Can also be called within or during. {timeformats}
			"""
		if delimitkeys:
			func.__doc__ += """
				:param string step: Step, e.g. month or week.
				:param int stepn: Number of base type units per step
				:param int trail: How many preceding steps should be factored in.
				:param bool cumulative: Instead of a fixed trail length, use all history up to this point.
			"""
		if amountkeys:
			func.__doc__ += """
				:param int page: Page to show
				:param int perpage: Entries per page.
				:param int max: Legacy. Show first page with this many entries.
			"""
		return func
	return decorator


# decorator to take the URI keys and convert them into internal keys
# filters: the entities the endpoint filters by, other filter keys are dropped
# check: whether named artists must exist (reads; writes like addpicture may name new ones)
def convert_kwargs(func=None,*,filters=("artist","track","album"),check=True):

	if func is None:
		return lambda func: convert_kwargs(func,filters=filters,check=check)

	#params = tuple(p for p in signature(func).parameters)

	def wrapper(*args,artist:Multi[str]=[],albumartist:Multi[str]=[],trackartist:Multi[str]=[],**kwargs):

		kwargs = FormsDict(kwargs)
		for a in artist:
			kwargs.append("artist",a)
		for a in albumartist:
			kwargs.append("albumartist",a)
		for a in trackartist:
			kwargs.append("trackartist",a)

		k_filter, k_limit, k_delimit, k_amount, k_special = uri_to_internal(kwargs,api=True)
		k_filter = {k:v for k,v in k_filter.items() if k in filters or (k == "associated" and "artist" in filters)}
		if k_filter and not database.dbstatus['healthy']:
			raise database.exceptions.DatabaseNotBuilt()
		# check the artists first: looking up an unknown one further down would create it
		if check:
			if "artist" in k_filter and database.sqldb.get_artist_id(k_filter["artist"],create_new=False) is None:
				raise database.exceptions.ArtistDoesNotExist(k_filter["artist"])
			for kind,notfound in (("track",database.exceptions.TrackDoesNotExist),("album",database.exceptions.AlbumDoesNotExist)):
				if kind in k_filter and any(database.sqldb.get_artist_id(a,create_new=False) is None for a in k_filter[kind]["artists"]):
					raise notfound(k_filter[kind])
		# a track or album can be named by its title alone
		if "track" in k_filter: k_filter["track"] = database.resolve_track(k_filter["track"])
		if "album" in k_filter: k_filter["album"] = database.resolve_album(k_filter["album"])

		try:
			return func(*args,k_filter=k_filter, k_limit=k_limit, k_delimit=k_delimit, k_amount=k_amount)
		except TypeError:
			return func(*args,k_filter=k_filter, k_limit=k_limit, k_delimit=k_delimit, k_amount=k_amount,k_special=k_special)
		# TODO: ....really?

	wrapper.__doc__ = func.__doc__
	wrapper.__name__ = f"CVKWA_{func.__name__}"
	return wrapper


# decorator to add pagination info to endpoints (like links to other pages)
# this expects already converted uri args!!!
def add_pagination(endpoint,filterkeys=False,limitkeys=False,delimitkeys=False):

	def decorator(func):
		def wrapper(*args,k_filter, k_limit, k_delimit, k_amount):

			keydicts = []
			if filterkeys: keydicts.append(k_filter)
			if limitkeys: keydicts.append(k_limit)
			if delimitkeys: keydicts.append(k_delimit)
			keydicts.append(k_amount)


			result = func(*args,k_filter=k_filter, k_limit=k_limit, k_delimit=k_delimit, k_amount=k_amount)

			result['pagination'] = {
				'page': k_amount['page'],
				'perpage': k_amount['perpage'] if (k_amount['perpage'] is not math.inf) else None,
				'next_page': create_uri(api.pathprefix + '/' + endpoint,*keydicts,{'page':k_amount['page']+1}) if len(result.get('list',[]))==k_amount['perpage'] else None,
				'prev_page': create_uri(api.pathprefix + '/' + endpoint,*keydicts,{'page':k_amount['page']-1}) if k_amount['page'] > 0 else None
			}

			return result

		wrapper.__doc__ = func.__doc__
		wrapper.__annotations__ = func.__annotations__
		wrapper.__name__ = f"PGNAT_{func.__name__}"
		return wrapper

	return decorator


@api.get("test")
@catch_exceptions
def test_server(key=None):
	"""Pings the server. If an API key is supplied, the server will respond with 200
	if the key is correct and 403 if it isn't. If no key is supplied, the server will
	always respond with 200.

	:param string key: An API key to be tested. Optional.
	:return: status (String), error (String)
	:rtype: Dictionary
	"""
	response.set_header("Access-Control-Allow-Origin","*")
	if key is not None and not apikeystore.check_key(key):
		response.status = 403
		return {
			"status":"error",
			"error":"Wrong API key"
		}

	else:
		response.status = 200
		return {
			"status":"ok"
		}


@api.get("serverinfo")
@catch_exceptions
def server_info():
	"""Returns basic information about the server.

	:return: name (String), version (Tuple), versionstring (String), db_status (Mapping). Additional keys can be added at any point, but will not be removed within API version.
	:rtype: Dictionary
	"""


	response.set_header("Access-Control-Allow-Origin","*")

	return {
		"name":malojaconfig["NAME"],
		"version":VERSION.split("."),
		"versionstring":VERSION,
		"db_status":database.dbstatus
	}


@api.get("summary")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,amountkeys=True)
@convert_kwargs
def get_summary(k_filter, k_limit, k_delimit, k_amount, k_special=None):
	"""Returns a summary of recent scrobble data, includes number of scrobbles, top track, top artist, top album, and latest scrobble in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys_num_scrobbles = {**k_filter, **k_limit, **k_amount}
	num_scrobbles = database.get_scrobbles_num(**ckeys_num_scrobbles)

	ckeys_top = {**k_limit}
	# the track and album charts can be narrowed to an artist (and the track chart to an album)
	ckeys_top_filtered = {**k_filter, **k_limit}
	top_track = "-"
	db_top_track = database.get_charts_tracks(**ckeys_top_filtered)
	if db_top_track and db_top_track[0]["track"]:
		top_track_artists = ", ".join(db_top_track[0]["track"]["artists"])
		top_track_title = db_top_track[0]["track"]["title"]
		top_track = top_track_artists + " - " + top_track_title

	top_artist = "-"
	db_top_artist = database.get_charts_artists(**ckeys_top)
	if db_top_artist and db_top_artist[0]["artist"]:
		top_artist = db_top_artist[0]["artist"]

	top_album = "-"
	db_top_album = database.get_charts_albums(**ckeys_top_filtered)
	if db_top_album and db_top_album[0]["album"]:
		top_album_artists = ", ".join(db_top_album[0]["album"]["artists"] or [])
		top_album_title = db_top_album[0]["album"]["albumtitle"]
		top_album = (top_album_artists + " - " + top_album_title) if top_album_artists else top_album_title

	# only the newest scrobble is needed
	ckeys_latest_scrobble = {**k_filter, **k_limit, "page": 0, "perpage": 1}
	db_latest_scrobble = database.get_scrobbles(**ckeys_latest_scrobble)
	latest_scrobble = "-"
	if db_latest_scrobble:
		latest_artists = ", ".join(db_latest_scrobble[0]["track"]["artists"])
		latest_title = db_latest_scrobble[0]["track"]["title"]
		latest_scrobble = latest_artists + " - " + latest_title

	return {
		"status":"ok",
		"scrobbles":num_scrobbles,
		"top_track":top_track,
		"top_artist":top_artist,
		"top_album":top_album,
		"latest":latest_scrobble
	}


## API ENDPOINTS THAT CLOSELY MATCH ONE DATABASE FUNCTION


@api.get("scrobbles")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,amountkeys=True)
@convert_kwargs
@add_pagination("scrobbles",filterkeys=True,limitkeys=True)
def get_scrobbles_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns a list of scrobbles.

	:return: list (List)
	:rtype: Dictionary
	"""

	ckeys = {**k_filter, **k_limit, **k_amount}
	result = database.get_scrobbles(**ckeys)

	# this should now all be served by the inner function
	#offset = (k_amount.get('page') * k_amount.get('perpage')) if k_amount.get('perpage') is not math.inf else 0
	#result = result[offset:]
	#if k_amount.get('perpage') is not math.inf: result = result[:k_amount.get('perpage')]

	return {
		"status":"ok",
		"list":result
	}


@api.get("numscrobbles")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,amountkeys=True)
@convert_kwargs
def get_scrobbles_num_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns amount of scrobbles.

	:return: amount (Integer)
	:rtype: Dictionary
	"""

	ckeys = {**k_filter, **k_limit, **k_amount}
	result = database.get_scrobbles_num(**ckeys)

	return {
		"status":"ok",
		"amount":result
	}


@api.get("tracks")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True)
@convert_kwargs(filters=("artist",))
def get_tracks_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns all tracks (optionally of an artist), with their scrobbles in the time range.

	:return: list (List)
	:rtype: Dictionary
	"""

	ckeys = {**k_filter, **k_limit}
	result = database.get_tracks(**ckeys)

	return {
		"status":"ok",
		"list":result
	}


@api.get("artists")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring()
@convert_kwargs(filters=())
def get_artists_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns all artists.

	:return: list (List)
	:rtype: Dictionary"""

	result = database.get_artists()

	return {
		"status":"ok",
		"list":result
	}


@api.get("albums")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True)
@convert_kwargs(filters=("artist",))
def get_albums_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns all albums (optionally of an artist).

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_filter}
	result = database.get_albums(**ckeys)

	return {
		"status":"ok",
		"list":result
	}


@api.get("charts/artists")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(limitkeys=True,amountkeys=True)
@convert_kwargs(filters=())
@add_pagination("charts/artists",limitkeys=True)
def get_charts_artists_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns artist charts

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_limit, **k_amount}
	result = database.get_charts_artists(**ckeys)

	return {
		"status":"ok",
		"list":result
	}


@api.get("charts/tracks")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,amountkeys=True)
@convert_kwargs(filters=("artist","album"))
@add_pagination("charts/tracks",filterkeys=True,limitkeys=True)
def get_charts_tracks_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns track charts

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_filter, **k_limit, **k_amount}
	result = database.get_charts_tracks(**ckeys)

	return {
		"status":"ok",
		"list":result
	}


@api.get("charts/albums")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,amountkeys=True)
@convert_kwargs(filters=("artist",))
@add_pagination("charts/albums",filterkeys=True,limitkeys=True)
def get_charts_albums_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns album charts

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_filter, **k_limit, **k_amount}
	result = database.get_charts_albums(**ckeys)

	return {
		"status":"ok",
		"list":result
	}


@api.get("pulse")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,delimitkeys=True,amountkeys=True)
@convert_kwargs
def get_pulse_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns amounts of scrobbles in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_filter, **k_limit, **k_delimit, **k_amount}
	results = database.get_pulse(**ckeys)

	return {
		"status":"ok",
		"list":results
	}


@api.get("performance")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True,limitkeys=True,delimitkeys=True,amountkeys=True)
@convert_kwargs
def get_performance_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns artist's or track's rank in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_filter, **k_limit, **k_delimit, **k_amount}
	results = database.get_performance(**ckeys)

	return {
		"status":"ok",
		"list":results
	}




@api.get("top/artists")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(limitkeys=True,delimitkeys=True)
@convert_kwargs(filters=())
def get_top_artists_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns respective number 1 artists in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_limit, **k_delimit}
	results = database.get_top_artists(**ckeys,compatibility=True)

	return {
		"status":"ok",
		"list":results
	}


@api.get("top/tracks")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(limitkeys=True,delimitkeys=True)
@convert_kwargs(filters=())
def get_top_tracks_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns respective number 1 tracks in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_limit, **k_delimit}
	results = database.get_top_tracks(**ckeys,compatibility=True)
	# IMPLEMENT THIS FOR TOP TRACKS OF ARTIST/ALBUM AS WELL?

	return {
		"status":"ok",
		"list":results
	}


@api.get("top/albums")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(limitkeys=True,delimitkeys=True)
@convert_kwargs(filters=())
def get_top_albums_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns respective number 1 albums in specified time frames

	:return: list (List)
	:rtype: Dictionary"""

	ckeys = {**k_limit, **k_delimit}
	results = database.get_top_albums(**ckeys,compatibility=True)
	# IMPLEMENT THIS FOR TOP ALBUMS OF ARTIST AS WELL?

	return {
		"status":"ok",
		"list":results
	}


@api.get("artistinfo")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True)
@convert_kwargs(filters=("artist",))
def artist_info_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns information about an artist

	:return: artist (String), scrobbles (Integer), position (Integer), associated (List), medals (Mapping), topweeks (Integer)
	:rtype: Dictionary"""

	ckeys = {**k_filter}

	return database.artist_info(**ckeys)



@api.get("trackinfo")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True)
@convert_kwargs(filters=("track",))
def track_info_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns information about a track

	:return: track (Mapping), scrobbles (Integer), position (Integer), medals (Mapping), certification (String), topweeks (Integer)
	:rtype: Dictionary"""

	ckeys = {**k_filter}
	return database.track_info(**ckeys)


@api.get("albuminfo")
@catch_exceptions
@reads_need_key
@add_common_args_to_docstring(filterkeys=True)
@convert_kwargs(filters=("album",))
def album_info_external(k_filter, k_limit, k_delimit, k_amount):
	"""Returns information about an album

	:return: album (Mapping), scrobbles (Integer), position (Integer), medals (Mapping), certification (String), topweeks (Integer)
	:rtype: Dictionary"""

	ckeys = {**k_filter}
	return database.album_info(**ckeys)


@api.get("wrapped")
@catch_exceptions
@reads_need_key
def get_wrapped_external(year=None):
	"""Returns a summary of one year of listening

	:param int year: Year, by default the latest one whose Wrapped period is over
	:return: year (Integer), totals (Mapping), top_artists (List), top_tracks (List), top_albums (List), months (List), clock (List), discoveries (Mapping), previous (Mapping), years (List)
	:rtype: Dictionary"""

	return {"status":"ok", **database.wrapped.get_wrapped(year)}


def string_list(value):
	# json bodies send a real list, form-encoded requests a single string.
	# nimrodel calls the annotation as a converter, and list("Daft Punk") would split it into letters
	return value if isinstance(value,list) else [value]


@api.post("newscrobble")
@auth.authenticated_function(alternate=api_key_correct,api=True,pass_auth_result_as='auth_result')
@catch_exceptions
def post_scrobble(
		artist:Multi=None,
		artists:string_list=[],
		title:str="",
		album:str=None,
		albumartists:string_list=None,
		duration:int=None,
		length:int=None,
		time:int=None,
		nofix=None,
		auth_result=None,
		**extra_kwargs):
	"""Submit a new scrobble.

	:param string artist: Artist. Can be submitted multiple times as query argument for multiple artists.
	:param list artists: List of artists.
	:param string title: Title of the track.
	:param string album: Name of the album. Optional.
	:param list albumartists: Album artists. Optional.
	:param int duration: Actual listened duration of the scrobble in seconds. Optional.
	:param int length: Total length of the track in seconds. Optional.
	:param int time: UNIX timestamp of the scrobble. Optional, not needed if scrobble is at time of request.
	:param flag nofix: Skip server-side metadata parsing. Optional.

	:return: status (String), track (Mapping)
	:rtype: Dictionary
	"""

	rawscrobble = {
		'track_artists':(artist or []) + artists,
		'track_title':title,
		'album_title':album,
		'album_artists':albumartists,
		'scrobble_duration':duration,
		'track_length':length,
		'scrobble_time':time
	}

	# for logging purposes, don't pass values that we didn't actually supply
	rawscrobble = {k:rawscrobble[k] for k in rawscrobble if rawscrobble[k] is not None} # [] should be passed


	result = database.incoming_scrobble(
		rawscrobble,
		client='browser' if auth_result.get('doreah_native_auth_check') else auth_result.get('client'),
		api='native/v1',
		fix=(nofix is None)
	)

	responsedict = {
		'status': 'success',
		'track': {
			'artists':result['track']['artists'],
			'title':result['track']['title']
		},
		'desc':f"Scrobbled {result['track']['title']} by {', '.join(result['track']['artists'])}",
		'warnings':[]
	}
	if extra_kwargs:
		responsedict['warnings'] += [
			{'type':'invalid_keyword_ignored','value':k,
			'desc':"This key was not recognized by the server and has been discarded."}
			for k in extra_kwargs
		]
	if artist and artists:
		responsedict['warnings'] += [
			{'type':'mixed_schema','value':['artist','artists'],
			'desc':"These two fields are meant as alternative methods to submit information. Use of both is discouraged, but works at the moment."}
		]

	if len(responsedict['warnings']) == 0: del responsedict['warnings']

	return responsedict




@api.post("addpicture")
@auth.authenticated_function(alternate=api_key_correct,api=True)
@catch_exceptions
@convert_kwargs(check=False)
def add_picture(k_filter, k_limit, k_delimit, k_amount, k_special):
	"""Uploads a new image for an artist, album or track.

	param string b64: Base 64 representation of the image

	"""

	if "associated" in k_filter: del k_filter["associated"]
	if "track" in k_filter: k_filter = k_filter["track"]
	elif "album" in k_filter: k_filter = k_filter["album"]
	url = images.set_image(k_special['b64'],**k_filter)

	return {
		'status': 'success',
		'url': url
	}



@api.post("importrules")
@auth.authenticated_function(api=True)
@catch_exceptions
def import_rulemodule(**keys):
	"""Internal Use Only"""
	filename = keys.get("filename")
	remove = keys.get("remove") is not None
	from ..database import rules
	log(("Deactivating" if remove else "Activating") + " predefined rule set " + filename)
	rules.set_ruleset_enabled(filename, not remove)
	rules.reload_rules()



@api.get("search")
@catch_exceptions
def search(**keys):
	"""Internal Use Only"""
	query = keys.get("query")
	max_ = keys.get("max")
	if max_ is not None: max_ = int_param("max",max_,min=0,max=MAX_AMOUNT)
	if not isinstance(query,str) or not query: raise InvalidParameter("query",query)
	query = query.lower()

	artists = database.db_search(query,type="ARTIST")
	tracks = database.db_search(query,type="TRACK")
	albums = database.db_search(query,type="ALBUM")



	# if the string begins with the query it's a better match, if a word in it begins with it, still good
	# also, shorter is better (because longer titles would be easier to further specify)
	artists.sort(key=lambda x: ((0 if x.lower().startswith(query) else 1 if " " + query in x.lower() else 2),len(x)))
	tracks.sort(key=lambda x: ((0 if x["title"].lower().startswith(query) else 1 if " " + query in x["title"].lower() else 2),len(x["title"])))
	albums.sort(key=lambda x: ((0 if x["albumtitle"].lower().startswith(query) else 1 if " " + query in x["albumtitle"].lower() else 2),len(x["albumtitle"])))

	# add links
	artists_result = []
	for a in artists:
		result = {
			'artist': a,
		    'link': "/artist?" + compose_querystring(internal_to_uri({"artist": a})),
			'image': images.get_artist_image(a)
		}
		artists_result.append(result)

	tracks_result = []
	for t in tracks:
		result = {
			'track': t,
			'link': "/track?" + compose_querystring(internal_to_uri({"track":t})),
			'image': images.get_track_image(t)
		}
		tracks_result.append(result)

	albums_result = []
	for al in albums:
		result = {
			'album': al,
			'link': "/album?" + compose_querystring(internal_to_uri({"album":al})),
			'image': images.get_album_image(al)
		}
		mutable_result = result.copy()
		mutable_result['album'] = result['album'].copy()
		if not mutable_result['album']['artists']: mutable_result['album']['displayArtist'] = malojaconfig["DEFAULT_ALBUM_ARTIST"]
		# we don't wanna actually mutate the dict here because this is in the cache
		# TODO: This should be globally solved!!!!! immutable dicts with mutable overlays???
		# this is a major flaw in the architecture!
		albums_result.append(mutable_result)

	return {"artists":artists_result[:max_],"tracks":tracks_result[:max_],"albums":albums_result[:max_]}


def rules_changed(desc,**extra):
	# every change applies right away
	database.rules.reload_rules()
	return {"status":"success","desc":desc,**extra}


@api.get("rules")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_rules(**keys):
	"""Internal Use Only"""
	return {"rules":database.rules.list_rules(),"rulesets":database.rules.list_rulesets()}


@api.post("add_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def add_rule(type,fields,scope=None,note=None):
	"""Internal Use Only"""
	rule_id = database.rules.add_rule(type,fields,scope,note=note)
	if rule_id is None:
		raise database.rules.RuleError("The same rule already exists")
	return rules_changed("Rule added!",id=rule_id)


@api.post("newrule")
@auth.authenticated_function(api=True)
@catch_exceptions
def newrule(type,fields,scope=None,note=None):
	"""Internal Use Only"""
	return add_rule(type,fields,scope,note)


@api.post("edit_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def edit_rule(id,type,fields,scope=None,note=None):
	"""Internal Use Only"""
	database.rules.edit_rule(id,type,fields,scope,note)
	return rules_changed("Rule changed!")


@api.post("delete_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def delete_rule(id):
	"""Internal Use Only"""
	database.rules.delete_rule(id)
	return rules_changed("Rule deleted!")


@api.post("toggle_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def toggle_rule(id,enabled):
	"""Internal Use Only"""
	database.rules.set_rule_enabled(id,enabled)
	return rules_changed("Rule switched " + ("on!" if enabled else "off!"))


@api.post("toggle_ruleset")
@auth.authenticated_function(api=True)
@catch_exceptions
def toggle_ruleset(name,enabled):
	"""Internal Use Only"""
	database.rules.set_ruleset_enabled(name,enabled)
	return rules_changed("Rule set switched " + ("on!" if enabled else "off!"))


@api.post("toggle_ruleset_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def toggle_ruleset_rule(name,key,enabled):
	"""Internal Use Only"""
	database.rules.set_ruleset_rule_enabled(name,key,enabled)
	return rules_changed("Rule switched " + ("on!" if enabled else "off!"))


@api.post("copy_ruleset_rule")
@auth.authenticated_function(api=True)
@catch_exceptions
def copy_ruleset_rule(name,key):
	"""Internal Use Only"""
	rule_id = database.rules.copy_ruleset_rule(name,key)
	if rule_id is None:
		raise database.rules.RuleError("You already have this rule")
	return rules_changed("Rule copied to your rules!",id=rule_id)


@api.post("test_rules")
@auth.authenticated_function(api=True)
@catch_exceptions
def test_rules(artists,title,album=None):
	"""Internal Use Only"""
	result = database.cla.explain(artists,title,album or None)
	rules = [database.rules.rule_to_dict(r) for r in result['rules']]
	# countas doesn't change the parse, it groups artists in charts
	countas = [database.rules.rule_to_dict(r) for r in database.cla.rules if r.type == "countas" and r.fields[0].lower() in {a.lower() for a in result['artists']}]
	return {"status":"success","artists":result['artists'],"title":result['title'],"album":result['album'],"rules":rules,"countas":countas}


@api.get("export_rules")
@auth.authenticated_function(api=True)
@catch_exceptions
def export_rules(**keys):
	"""Internal Use Only"""
	return HTTPResponse(database.rules.export_tsv(),headers={
		"Content-Type":"text/tab-separated-values; charset=utf-8",
		"Content-Disposition":'attachment; filename="maloja_rules.tsv"'
	})


@api.post("import_rules_tsv")
@auth.authenticated_function(api=True)
@catch_exceptions
def import_rules_tsv(text):
	"""Internal Use Only"""
	result = database.rules.import_tsv(text)
	return rules_changed(f"{result['added']} rules added, {result['existing']} already there, {len(result['errors'])} errors",**result)


@api.post("reload_rules")
@auth.authenticated_function(api=True)
@catch_exceptions
def reload_rules(**keys):
	"""Internal Use Only"""
	return rules_changed("Rules reloaded!")


@api.post("settings")
@auth.authenticated_function(api=True)
@catch_exceptions
def set_settings(**keys):
	"""Internal Use Only"""
	malojaconfig.update(keys)
	if any(k.lower() in ("wrapped_start","wrapped_end") for k in keys):
		wrapped_changed()


def wrapped_changed():
	return {"status":"success", **database.wrapped.describe_ranges()}

@api.get("wrapped_ranges")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_wrapped_ranges():
	"""Internal Use Only"""
	return {"status":"ok", **database.wrapped.describe_ranges()}

@api.post("wrapped_range")
@auth.authenticated_function(api=True)
@catch_exceptions
def set_wrapped_range(year, first_day, last_day):
	"""Internal Use Only"""
	database.wrapped.set_range(year, first_day, last_day)
	return wrapped_changed()

@api.post("delete_wrapped_range")
@auth.authenticated_function(api=True)
@catch_exceptions
def delete_wrapped_range(year):
	"""Internal Use Only"""
	database.wrapped.delete_range(year)
	return wrapped_changed()

@api.post("apikeys")
@auth.authenticated_function(api=True)
@catch_exceptions
def set_apikeys(**keys):
	"""Internal Use Only"""
	apikeystore.update(keys)

@api.post("apikey_scope")
@auth.authenticated_function(api=True)
@catch_exceptions
def set_apikey_scope(identifier,scope):
	"""Internal Use Only"""
	if identifier not in apikeystore:
		raise InvalidParameter("identifier",identifier)
	if scope not in SCOPES:
		raise InvalidParameter("scope",scope)
	apikeystore.set_scope(identifier,scope)
	return {
		"status":"success",
		"desc":f"{identifier} can now " + ("make any change through the API." if scope == 'full' else "only scrobble.")
	}

@api.post("import")
@auth.authenticated_function(api=True)
@catch_exceptions
def import_scrobbles(identifier):
	"""Internal Use Only"""
	from ..thirdparty import import_scrobbles
	import_scrobbles(identifier)

@api.get("backup")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_backup(**keys):
	"""Internal Use Only"""
	from ..proccontrol.tasks.backup import backup
	import tempfile

	tmpfolder = tempfile.gettempdir()
	archivefile = backup(tmpfolder)

	return static_file(os.path.basename(archivefile),root=tmpfolder)

@api.get("export")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_export(**keys):
	"""Internal Use Only"""
	from ..proccontrol.tasks.export import export
	import tempfile

	tmpfolder = tempfile.gettempdir()
	resultfile = export(tmpfolder)

	return static_file(os.path.basename(resultfile),root=tmpfolder)


@api.post("delete_scrobble")
@auth.authenticated_function(api=True)
@catch_exceptions
def delete_scrobble(timestamp):
	"""Internal Use Only"""
	result = database.remove_scrobble(timestamp)
	return {
		"status":"success",
		"desc":f"Scrobble was deleted!"
	}


@api.post("edit_artist")
@auth.authenticated_function(api=True)
@catch_exceptions
def edit_artist(id,name):
	"""Internal Use Only"""
	result = database.edit_artist(id,name)
	return {
		"status":"success"
	}

@api.post("edit_track")
@auth.authenticated_function(api=True)
@catch_exceptions
def edit_track(id,title):
	"""Internal Use Only"""
	result = database.edit_track(id,{'title':title})
	return {
		"status":"success"
	}

@api.post("edit_album")
@auth.authenticated_function(api=True)
@catch_exceptions
def edit_album(id,albumtitle):
	"""Internal Use Only"""
	result = database.edit_album(id,{'albumtitle':albumtitle})
	return {
		"status":"success"
	}


@api.post("reparse_preview")
@auth.authenticated_function(api=True)
@catch_exceptions
def reparse_preview(**keys):
	"""Internal Use Only"""
	reparse.start_preview()
	return {"status":"success","desc":"Working out what a reparse would change..."}


@api.get("reparse_status")
@auth.authenticated_function(api=True)
@catch_exceptions
def reparse_status(report=False,**keys):
	"""Internal Use Only"""
	return reparse.job_status(include_report=report not in (False,'','no','false'))


@api.post("reparse_apply")
@auth.authenticated_function(api=True)
@catch_exceptions
def reparse_apply(skip_track_ids=[],reorder=False):
	"""Internal Use Only"""
	reparse.start_apply(skip_track_ids,reorder)
	return {"status":"success","desc":"Reparse started, a snapshot of the database is saved first."}


@api.get("duplicates")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_duplicates(**keys):
	"""Internal Use Only"""
	return database.get_duplicates()


@api.post("dismiss_duplicate")
@auth.authenticated_function(api=True)
@catch_exceptions
def dismiss_duplicate(entity_type,ids):
	"""Internal Use Only"""
	database.dismiss_duplicate(entity_type,ids)
	return {"status":"success","desc":"Got it, this won't be suggested again."}


@api.get("aliases")
@auth.authenticated_function(api=True)
@catch_exceptions
def get_aliases(**keys):
	"""Internal Use Only"""
	return {"aliases":database.get_aliases()}


@api.post("delete_alias")
@auth.authenticated_function(api=True)
@catch_exceptions
def delete_alias(id):
	"""Internal Use Only"""
	if not database.delete_alias(id):
		raise database.exceptions.EntityDoesNotExist({'alias':id})
	return {"status":"success","desc":"Alias deleted! Future scrobbles with that name are no longer mapped."}


@api.post("merge_tracks")
@auth.authenticated_function(api=True)
@catch_exceptions
def merge_tracks(target_id,source_ids):
	"""Internal Use Only"""
	result = database.merge_tracks(target_id,source_ids)
	return {
		"status":"success",
		"desc":f"{', '.join(src['title'] for src in result['sources'])} were merged into {result['target']['title']}"
	}

@api.post("merge_artists")
@auth.authenticated_function(api=True)
@catch_exceptions
def merge_artists(target_id,source_ids):
	"""Internal Use Only"""
	result = database.merge_artists(target_id,source_ids)
	return {
		"status":"success",
		"desc":f"{', '.join(src for src in result['sources'])} were merged into {result['target']}"
	}

@api.post("merge_albums")
@auth.authenticated_function(api=True)
@catch_exceptions
def merge_albums(target_id,source_ids):
	"""Internal Use Only"""
	result = database.merge_albums(target_id,source_ids)
	return {
		"status":"success",
		"desc":f"{', '.join(src['albumtitle'] for src in result['sources'])} were merged into {result['target']['albumtitle']}"
	}

@api.post("associate_albums_to_artist")
@auth.authenticated_function(api=True)
@catch_exceptions
def associate_albums_to_artist(target_id,source_ids,remove=False):
	result = database.associate_albums_to_artist(target_id,source_ids,remove=remove)
	descword = "removed" if remove else "added"
	if result:
		return {
			"status":"success",
			"desc":f"{result['target']} was {descword} as album artist of {', '.join(src['albumtitle'] for src in result['sources'])}"
		}

@api.post("associate_tracks_to_artist")
@auth.authenticated_function(api=True)
@catch_exceptions
def associate_tracks_to_artist(target_id,source_ids,remove=False):
	result = database.associate_tracks_to_artist(target_id,source_ids,remove=remove)
	descword = "removed" if remove else "added"
	if result:
		return {
			"status":"success",
			"desc":f"{result['target']} was {descword} as artist for {', '.join(src['title'] for src in result['sources'])}"
		}

@api.post("associate_tracks_to_album")
@auth.authenticated_function(api=True)
@catch_exceptions
def associate_tracks_to_album(target_id,source_ids):
	result = database.associate_tracks_to_album(target_id,source_ids)
	if result:
		return {
			"status":"success",
			"desc":f"{', '.join(src['title'] for src in result['sources'])} were " + (f"added to {result['target']['albumtitle']}" if target_id else "removed from their album")
		}


@api.post("reparse_scrobble")
@auth.authenticated_function(api=True)
@catch_exceptions
def reparse_scrobble(timestamp):
	"""Internal Use Only"""
	result = database.reparse_scrobble(timestamp)
	if result:
		return {
			"status":"success",
			"desc":f"Scrobble was reparsed!",
			"scrobble":result
		}
	else:
		return {
			"status":"no_operation",
			"desc":"The scrobble was not changed."
		}
