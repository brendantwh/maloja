import json
import re
import time
from urllib.parse import parse_qsl

import jsonschema
import pytest

from maloja.database import sqldb


BASE = "/apis/mlj_2"
FULL = {"Authorization": "Bearer fullkey"}
SCROBBLE = {"Authorization": "Bearer testkey"}


def strict(schema, spec, partial=False):
	"""A response schema with its references filled in, that also fails on fields it doesn't name"""
	if isinstance(schema, list):
		return [strict(s, spec, partial) for s in schema]
	if not isinstance(schema, dict):
		return schema
	if "$ref" in schema:
		return strict(spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]], spec, partial)
	result = {k: strict(v, spec, partial=(k == "allOf")) for k, v in schema.items()}
	if not partial and ("properties" in schema or "allOf" in schema):
		result["unevaluatedProperties"] = False
	return result


def check_against_spec(method, path, status, body):
	from maloja.apis.native_v2._core import _spec as spec
	for template, operations in spec["paths"].items():
		if method.lower() in operations and re.fullmatch(re.sub(r"\{\w+\}", r"\\d+", template), path):
			response = operations[method.lower()]["responses"][str(status)]
			if "$ref" in response:
				response = spec["components"]["responses"][response["$ref"].rsplit("/", 1)[-1]]
			if "content" in response:
				jsonschema.validate(body, strict(response["content"]["application/json"]["schema"], spec), cls=jsonschema.Draft202012Validator)


@pytest.fixture
def v2(api, monkeypatch):
	from maloja import images
	from maloja.apis import apikeystore
	# looking for images goes to the network
	monkeypatch.setattr(images, "queue_resolve", lambda **ids: image_lookups.append(ids))
	apikeystore.keys["fullclient"] = "fullkey"
	apikeystore.scopes["fullclient"] = "full"

	image_lookups = []

	def call(method, path, query=None, json_body=None, headers=None):
		status, response_headers, body = api(method, BASE + path, query=query, json=json_body, headers=headers)
		body = json.loads(body) if body else None
		check_against_spec(method, path, status, body)
		return status, response_headers, body

	call.image_lookups = image_lookups
	return call


# 2024-06-01 12:00 UTC, and one scrobble a year earlier
T = 1717243200
LAST_YEAR = T - 366 * 86400

CHAMBRE = {"artists": ["Ines Morel"], "title": "Chambre Claire", "album": {"albumtitle": "Chambre Claire", "artists": ["Ines Morel"]}}
MINUIT_INES = {"artists": ["Ines Morel"], "title": "Minuit"}
MINUIT_OTHER = {"artists": ["Other Artist"], "title": "Minuit"}
UNDERTOW = {"artists": ["Marrow", "Tide"], "title": "Undertow", "album": {"albumtitle": "Salt Year", "artists": ["Marrow", "Tide"]}}


@pytest.fixture
def lib(v2):
	scrobbles = [
		(LAST_YEAR, CHAMBRE), (T, CHAMBRE), (T + 60, CHAMBRE),
		(T + 120, MINUIT_INES), (T + 180, MINUIT_INES),
		(T + 240, MINUIT_OTHER),
		(T + 300, UNDERTOW),
	]
	for time, track in scrobbles:
		sqldb.add_scrobble({"time": time, "track": track, "origin": "client:test", "rawscrobble": None})
	return v2


def admin_cookie():
	from maloja.pkg_global.conf import auth
	auth.change_pw("v2-test")
	return {"Cookie": f"{auth.cookie_token_name}={auth.login('admin', 'v2-test')}"}


### the frame: envelope, errors, cors, auth

def test_responses_are_enveloped_and_open_to_other_sites(v2):
	status, headers, body = v2("GET", "/info")
	assert status == 200
	assert body["data"]["api_version"] == 2
	assert headers["Access-Control-Allow-Origin"] == "*"


def test_a_preflight_is_answered(v2):
	status, headers, _ = v2("OPTIONS", "/info")
	assert status == 204
	assert "Authorization" in headers["Access-Control-Allow-Headers"]
	assert "DELETE" in headers["Access-Control-Allow-Methods"]


@pytest.mark.parametrize("method, path, status, type", [
	("GET", "/nothing/here", 404, "not_found"),
	("POST", "/info", 405, "method_not_allowed"),
])
def test_unknown_routes_answer_in_the_envelope(v2, method, path, status, type):
	got, _, body = v2(method, path)
	assert got == status
	assert body["error"]["type"] == type


@pytest.mark.parametrize("headers, query, status, expected", [
	(None, None, 401, "auth_required"),
	({"Authorization": "Bearer wrong"}, None, 401, "invalid_key"),
	(SCROBBLE, None, 200, {"client": "testclient", "scope": "scrobble", "admin": False}),
	({"Authorization": "Token testkey"}, None, 200, {"client": "testclient", "scope": "scrobble", "admin": False}),
	(None, {"key": "fullkey"}, 200, {"client": "fullclient", "scope": "full", "admin": False}),
], ids=["none", "wrong", "bearer", "token", "query"])
def test_auth_check_tells_who_a_key_is(v2, headers, query, status, expected):
	got, _, body = v2("GET", "/auth/check", query=query, headers=headers)
	assert got == status, body
	assert (body["data"] if status == 200 else body["error"]["type"]) == expected


def test_the_admin_session_has_full_access(v2):
	status, _, body = v2("GET", "/auth/check", headers=admin_cookie())
	assert status == 200, body
	assert body["data"] == {"client": None, "scope": "full", "admin": True}


def test_the_spec_lists_exactly_the_routes(v2):
	from maloja.apis.native_v2 import ROUTES
	status, _, spec = v2("GET", "/openapi.json")
	assert status == 200
	documented = {(method.upper(), path) for path, ops in spec["paths"].items() for method in ops if method != "parameters"}
	assert documented == set(ROUTES)


def test_every_route_rejects_a_parameter_it_doesnt_take(v2):
	from maloja.apis.native_v2 import ROUTES
	for method, path in ROUTES:
		status, _, body = v2(method, re.sub(r"\{\w+\}", "1", path), query={"perpage": 1}, headers=FULL)
		assert (status, body["error"]["details"]["parameter"]) == (400, "perpage"), (method, path, body)


def test_every_body_rejects_a_field_it_doesnt_take(v2):
	_, _, spec = v2("GET", "/openapi.json")
	bodies = [(method.upper(), path) for path, ops in spec["paths"].items() for method, op in ops.items() if method != "parameters" and "requestBody" in op]
	for method, path in bodies:
		status, _, body = v2(method, re.sub(r"\{\w+\}", "1", path), json_body={"nmae": "typo"}, headers=FULL)
		assert (status, body["error"]["details"]["parameter"]) == (400, "nmae"), (method, path, body)
	assert len(bodies) > 10


### scrobbles

def test_lists_are_paginated_with_totals_and_links(lib):
	status, _, body = lib("GET", "/scrobbles", query={"per_page": 2})
	assert status == 200, body
	assert [s["time"] for s in body["data"]] == [T + 300, T + 240]
	p = body["pagination"]
	assert (p["page"], p["per_page"], p["total"], p["total_pages"], p["prev"]) == (1, 2, 7, 4, None)
	assert p["next"] == BASE + f"/scrobbles?per_page=2&until={T + 300}&page=2"

	_, _, last = lib("GET", "/scrobbles", query={"per_page": 2, "page": 4})
	assert [s["time"] for s in last["data"]] == [LAST_YEAR]
	assert last["pagination"]["next"] is None


@pytest.mark.parametrize("query, times", [
	({}, [T + 300, T + 240, T + 180, T + 120, T + 60, T, LAST_YEAR]),
	({"in": "2024"}, [T + 300, T + 240, T + 180, T + 120, T + 60, T]),
	({"from": "2024"}, [T + 300, T + 240, T + 180, T + 120, T + 60, T]),
	({"since": T}, [T + 300, T + 240, T + 180, T + 120, T + 60, T]),
], ids=["all", "in", "from", "since"])
def test_new_scrobbles_dont_shift_the_next_pages(lib, query, times):
	_, _, body = lib("GET", "/scrobbles", query={**query, "per_page": 2})
	seen = [s["time"] for s in body["data"]]
	new = T + 1000
	while body["pagination"]["next"]:
		assert lib("POST", "/scrobbles", json_body={"artists": ["Ines Morel"], "title": "Minuit", "time": new}, headers=SCROBBLE)[0] == 201
		new += 1
		_, _, body = lib("GET", "/scrobbles", query=dict(parse_qsl(body["pagination"]["next"].partition("?")[2])))
		seen += [s["time"] for s in body["data"]]
	assert seen == times


def test_since_and_until_are_exact_to_the_second(lib):
	_, _, body = lib("GET", "/scrobbles", query={"since": T + 60, "until": T + 180, "order": "asc"})
	assert [s["time"] for s in body["data"]] == [T + 60, T + 120, T + 180]


@pytest.mark.parametrize("query, parameter", [
	({"per_page": 0}, "per_page"),
	({"per_page": 501}, "per_page"),
	({"page": "x"}, "page"),
	({"order": "sideways"}, "order"),
	({"page": 10**20}, "page"),
	({"track_id": 10**20}, "track_id"),
	({"since": T * 1000}, "since"),
	({"title": b"\xff"}, "query"),
	({"in": "bogus"}, "in"),
	({"since": T, "in": "2024"}, "in"),
	({"artist": "Ines Morel", "artist_id": 1}, "artist_id"),
])
def test_bad_parameters_are_a_400_naming_them(lib, query, parameter):
	status, _, body = lib("GET", "/scrobbles", query=query)
	assert status == 400, body
	assert body["error"]["type"] == "invalid_parameter"
	assert body["error"]["details"]["parameter"] == parameter


def test_a_scrobble_carries_ids_images_and_links(lib):
	status, _, body = lib("GET", f"/scrobbles/{T + 300}")
	assert status == 200, body
	track = body["data"]["track"]
	marrow = sqldb.get_artist_id("Marrow", create_new=False)
	assert body["data"]["id"] == T + 300
	assert track["id"] == sqldb.get_track_id(UNDERTOW, create_new=False)
	assert track["artists"][0] == {"id": marrow, "name": "Marrow"}
	assert track["album"]["title"] == "Salt Year"
	assert track["image_url"].startswith("/image?")
	assert track["url"].startswith("/track?")


@pytest.mark.parametrize("path", ["/scrobbles", "/artists", "/tracks", "/albums"])
def test_listing_entities_looks_for_no_images(lib, path):
	assert lib("GET", path)[0] == 200
	assert lib.image_lookups == []


def test_an_image_known_to_be_missing_is_null(lib):
	from maloja import images
	artist = ids()["ines"]
	images.set_image_in_cache(url=None, artist_id=artist)
	try:
		_, _, body = lib("GET", f"/artists/{artist}")
		assert body["data"]["image_url"] is None
	finally:
		images.remove_image_from_cache(artist_id=artist)
	_, _, body = lib("GET", f"/artists/{artist}")
	assert body["data"]["image_url"] == f"/image?artist_id={artist}"


def test_an_unknown_scrobble_is_not_found(lib):
	status, _, body = lib("GET", "/scrobbles/12345")
	assert status == 404
	assert body["error"]["type"] == "not_found"


def test_submitting_a_scrobble(lib):
	new = {"artists": ["Ines Morel"], "title": "Minuit", "time": T + 1000, "duration": 180}
	status, _, body = lib("POST", "/scrobbles", json_body=new, headers=SCROBBLE)
	assert status == 201, body
	assert body["data"]["created"] is True
	assert body["data"]["scrobble"]["track"]["title"] == "Minuit"
	assert sqldb.get_scrobble(timestamp=T + 1000)["origin"] == "client:testclient"

	# sent again, it's already there
	status, _, body = lib("POST", "/scrobbles", json_body=new, headers=SCROBBLE)
	assert (status, body["data"]["created"]) == (200, False)

	# a different track at the same second
	status, _, body = lib("POST", "/scrobbles", json_body={**new, "title": "Chambre Claire"}, headers=SCROBBLE)
	assert status == 409, body
	assert body["error"]["details"]["existing"]["track"]["title"] == "Minuit"


@pytest.mark.parametrize("body, parameter", [
	({"artists": "Ines Morel", "title": "Minuit"}, "artists"),
	({"artists": ["Ines Morel"]}, "title"),
	({"artist": ["Ines Morel"], "title": "Minuit"}, "artist"),
	({"artists": ["Ines Morel"], "title": "Minuit", "time": "yesterday"}, "time"),
	({"artists": ["Ines Morel"], "title": "Minuit", "time": T * 1000}, "time"),
	({"artists": ["Ines Morel"], "title": "Minuit", "time": int(time.time()) + 2 * 86400}, "time"),
	({"artists": ["Ines Morel"], "title": "Minuit", "duration": 10**20}, "duration"),
	({"artists": ["Ines Morel"], "title": "cut \ud83d"}, "title"),
	({"artists": ["cut \ud83d"], "title": "Minuit"}, "artists"),
])
def test_a_malformed_scrobble_is_a_400(lib, body, parameter):
	status, _, response = lib("POST", "/scrobbles", json_body=body, headers=SCROBBLE)
	assert status == 400, response
	assert response["error"]["details"]["parameter"] == parameter


def scrobble_exists(time):
	try:
		sqldb.get_scrobble(timestamp=time)
		return True
	except IndexError:
		return False


@pytest.mark.parametrize("headers, status", [(None, 401), (SCROBBLE, 403), (FULL, 204)], ids=["no-key", "scrobble-key", "full-key"])
def test_deleting_a_scrobble_needs_full_access(lib, headers, status):
	got, _, body = lib("DELETE", f"/scrobbles/{T}", headers=headers)
	assert got == status, body
	assert scrobble_exists(T) == (status != 204)


### artists, tracks and albums

def ids():
	return {
		"ines": sqldb.get_artist_id("Ines Morel", create_new=False),
		"undertow": sqldb.get_track_id(UNDERTOW, create_new=False),
		"chambre_album": sqldb.get_album_id(CHAMBRE["album"], create_new=False),
	}


@pytest.mark.parametrize("path, query", [
	("/tracks/lookup", [("title", "Undertow"), ("artist", "Tide"), ("artist", "Marrow")]),
	("/tracks/lookup", [("title", "Undertow")]),
], ids=["artists-in-any-order", "title-alone"])
def test_a_track_lookup_by_name_is_the_same_as_by_id(lib, path, query):
	status, _, by_name = lib("GET", path, query=query)
	assert status == 200, by_name
	_, _, by_id = lib("GET", f"/tracks/{ids()['undertow']}")
	assert by_name == by_id
	assert by_id["data"]["stats"]["scrobbles"] == 1


def test_an_ambiguous_title_lists_the_candidates(lib):
	status, _, body = lib("GET", "/tracks/lookup", query={"title": "Minuit"})
	assert status == 409, body
	candidates = body["error"]["details"]["candidates"]
	assert sorted(c["artists"][0]["name"] for c in candidates) == ["Ines Morel", "Other Artist"]
	assert all(c["id"] for c in candidates)


@pytest.mark.parametrize("path", ["/artists/99999", "/tracks/99999", "/albums/99999", "/artists/lookup?artist=Nobody"])
def test_an_unknown_entity_is_not_found(lib, path):
	path, _, query = path.partition("?")
	status, _, body = lib("GET", path, query=dict([query.split("=")]) if query else None)
	assert status == 404, body
	assert "Nobody" not in sqldb.get_artists()


@pytest.mark.parametrize("path", ["/artists/{id}", "/tracks/{id}", "/albums/{id}", "/scrobbles/{id}"])
def test_an_id_too_big_for_the_database_is_not_found(lib, path):
	status, _, body = lib("GET", path.format(id=10**20))
	assert (status, body["error"]["type"]) == (404, "not_found"), body


def test_names_filter_lists_like_ids(lib):
	_, _, by_name = lib("GET", "/scrobbles", query=[("title", "Minuit"), ("artist", "Other Artist")])
	assert [s["time"] for s in by_name["data"]] == [T + 240]


def test_an_artist_page_has_its_standing_and_albums(lib):
	status, _, body = lib("GET", f"/artists/{ids()['ines']}")
	assert status == 200, body
	assert body["data"]["name"] == "Ines Morel"
	assert body["data"]["stats"]["scrobbles"] == 5
	assert body["data"]["stats"]["rank"] == 1

	_, _, albums = lib("GET", f"/artists/{ids()['ines']}/albums")
	assert [a["title"] for a in albums["data"]["own"]] == ["Chambre Claire"]


def test_tracks_count_in_the_time_range(lib):
	_, _, body = lib("GET", "/tracks", query={"artist": "Ines Morel", "in": "2023"})
	assert {t["title"]: t["scrobbles"] for t in body["data"]} == {"Chambre Claire": 1, "Minuit": 0}


def test_an_album_lists_its_tracks_as_a_chart(lib):
	_, _, body = lib("GET", f"/albums/{ids()['chambre_album']}/tracks")
	assert [(e["rank"], e["track"]["title"], e["scrobbles"]) for e in body["data"]] == [(1, "Chambre Claire", 3)]


### charts and stats

def test_charts_rank_entities_with_their_ids(lib):
	status, _, body = lib("GET", "/charts/tracks", query={"in": "2024"})
	assert status == 200, body
	rows = {(e["track"]["title"], e["track"]["artists"][0]["name"]): (e["rank"], e["scrobbles"]) for e in body["data"]}
	# two tracks tie at No. 1
	assert rows == {("Chambre Claire", "Ines Morel"): (1, 2), ("Minuit", "Ines Morel"): (1, 2), ("Minuit", "Other Artist"): (3, 1), ("Undertow", "Marrow"): (3, 1)}
	chambre = next(e for e in body["data"] if e["track"]["title"] == "Chambre Claire")
	assert chambre["track"]["id"] == sqldb.get_track_id(CHAMBRE, create_new=False)


def test_charts_of_an_artist_by_name(lib):
	_, _, body = lib("GET", "/charts/tracks", query={"artist": "Ines Morel"})
	assert [e["track"]["title"] for e in body["data"]] == ["Chambre Claire", "Minuit"]


def test_pulse_counts_each_step(lib):
	status, _, body = lib("GET", "/pulse", query={"from": "2023", "to": "2024", "step": "year", "artist": "Ines Morel"})
	assert status == 200, body
	assert [(r["range"]["label"], r["scrobbles"]) for r in body["data"]] == [("2023", 1), ("2024", 4)]


def test_top_lists_every_no_1(lib):
	_, _, body = lib("GET", "/top/artists", query={"in": "2024", "step": "year"})
	assert [[e["artist"]["name"] for e in r["top"]] for r in body["data"]] == [["Ines Morel"]]


def test_performance_needs_an_entity(lib):
	status, _, body = lib("GET", "/performance")
	assert status == 400, body


def test_steps_need_a_period_not_exact_times(lib):
	status, _, body = lib("GET", "/pulse", query={"since": T})
	assert status == 400
	assert body["error"]["details"]["parameter"] == "since"


@pytest.mark.parametrize("path", ["/pulse", "/performance", "/top/artists"])
@pytest.mark.parametrize("query, parameter", [
	({"from": "1000", "to": "2024", "step": "day"}, "step"),
	({"in": "2024", "step": "year", "step_size": 3, "trail": 1000}, "trail"),
], ids=["too-many", "before-year-1"])
def test_steps_have_a_limit(lib, path, query, parameter):
	entity = {"artist": "Ines Morel"} if path == "/performance" else {}
	status, _, body = lib("GET", path, query={**query, **entity})
	assert (status, body["error"]["details"]["parameter"]) == (400, parameter), body


def test_summary_names_the_no_1s_and_the_latest(lib):
	_, _, body = lib("GET", "/summary", query={"in": "2024"})
	data = body["data"]
	assert data["scrobbles"] == 6
	assert data["top_artist"]["artist"]["name"] == "Ines Morel"
	assert data["latest"]["time"] == T + 300


@pytest.mark.parametrize("query, expected", [
	({"artist": "Ines Morel"}, (5, None, "Chambre Claire", "Chambre Claire", T + 180)),
	({"album": "Salt Year"}, (1, None, "Undertow", None, T + 300)),
	({"title": "Minuit", "artist": "Other Artist"}, (1, None, None, None, T + 240)),
], ids=["artist", "album", "track"])
def test_a_summary_of_an_entity_counts_only_its_scrobbles(lib, query, expected):
	status, _, body = lib("GET", "/summary", query=query)
	assert status == 200, body
	d = body["data"]
	title = lambda entry, kind: entry and entry[kind]["title"]
	assert (d["scrobbles"], d["top_artist"], title(d["top_track"], "track"), title(d["top_album"], "album"), d["latest"]["time"]) == expected


def test_search_finds_entities(lib):
	status, _, body = lib("GET", "/search", query={"q": "minu", "type": "tracks"})
	assert status == 200, body
	assert list(body["data"]) == ["tracks"]
	assert sorted(t["artists"][0]["name"] for t in body["data"]["tracks"]) == ["Ines Morel", "Other Artist"]


def test_wrapped_comes_with_entity_objects(lib):
	status, _, body = lib("GET", "/wrapped/2024")
	assert status == 200, body
	data = body["data"]
	assert data["year"] == 2024
	assert data["top_artists"][0]["artist"] == {**data["top_artists"][0]["artist"], "name": "Ines Morel", "id": sqldb.get_artist_id("Ines Morel", create_new=False)}
	assert data["range"]["query"]
	assert lib("GET", "/wrapped/1999")[0] == 404


### changing the library

def entity_ids():
	return {
		"ines": sqldb.get_artist_id("Ines Morel", create_new=False),
		"other": sqldb.get_artist_id("Other Artist", create_new=False),
		"minuit_ines": sqldb.get_track_id(MINUIT_INES, create_new=False),
		"minuit_other": sqldb.get_track_id(MINUIT_OTHER, create_new=False),
		"undertow": sqldb.get_track_id(UNDERTOW, create_new=False),
		"chambre_album": sqldb.get_album_id(CHAMBRE["album"], create_new=False),
	}


@pytest.mark.parametrize("headers, status", [(None, 401), (SCROBBLE, 403), (FULL, 200)], ids=["no-key", "scrobble-key", "full-key"])
def test_merging_needs_full_access(lib, headers, status):
	i = entity_ids()
	got, _, body = lib("POST", f"/tracks/{i['minuit_ines']}/merge", json_body={"source_ids": [i["minuit_other"]]}, headers=headers)
	assert got == status, body
	# Other Artist's scrobble of Minuit moves to Ines Morel's
	merged = sqldb.get_scrobble(timestamp=T + 240)["track"]["artists"] == ["Ines Morel"]
	assert merged == (status == 200)


@pytest.mark.parametrize("path, field", [("/artists/{ines}", "name"), ("/tracks/{undertow}", "title"), ("/albums/{chambre_album}", "title")])
def test_a_rename_with_broken_unicode_is_a_400_and_scrobbling_goes_on(lib, path, field):
	status, _, body = lib("PATCH", path.format(**entity_ids()), json_body={field: "cut \ud83d"}, headers=FULL)
	assert (status, body["error"]["details"]["parameter"]) == (400, field), body
	status, _, body = lib("POST", "/scrobbles", json_body={"artists": ["Ines Morel"], "title": "Minuit", "time": T + 1000}, headers=SCROBBLE)
	assert status == 201, body


def test_merging_into_itself_is_a_400(lib):
	i = entity_ids()
	status, _, body = lib("POST", f"/tracks/{i['undertow']}/merge", json_body={"source_ids": [i["undertow"]]}, headers=FULL)
	assert status == 400, body


def test_renaming(lib):
	i = entity_ids()
	status, _, body = lib("PATCH", f"/artists/{i['other']}", json_body={"name": "Someone New"}, headers=FULL)
	assert status == 200, body
	assert body["data"] == {**body["data"], "id": i["other"], "name": "Someone New"}
	assert "Someone New" in sqldb.get_artists()
	# onto a name that's taken
	status, _, body = lib("PATCH", f"/artists/{i['other']}", json_body={"name": "Ines Morel"}, headers=FULL)
	assert status == 409, body
	assert body["error"]["type"] == "exists"
	assert body["error"]["details"]["existing"]["id"] == i["ines"]


@pytest.mark.parametrize("path, taken, existing", [("/tracks/{chambre}", "Minuit", "minuit_ines"), ("/albums/{second_album}", "Chambre Claire", "chambre_album")])
def test_a_rename_onto_a_taken_title_names_what_to_merge(lib, path, taken, existing):
	second = {**CHAMBRE, "title": "Second", "album": {"albumtitle": "Second Album", "artists": ["Ines Morel"]}}
	sqldb.add_scrobble({"time": T + 900, "track": second, "origin": "client:test", "rawscrobble": None})
	i = {**entity_ids(), "chambre": sqldb.get_track_id(CHAMBRE, create_new=False), "second_album": sqldb.get_album_id(second["album"], create_new=False)}
	status, _, body = lib("PATCH", path.format(**i), json_body={"title": taken}, headers=FULL)
	assert (status, body["error"]["type"], body["error"]["details"]["existing"]["id"]) == (409, "exists", i[existing]), body


@pytest.mark.parametrize("path, query, entity", [
	("/artists/999", {}, {"type": "artist", "id": 999}),
	("/scrobbles/999", {}, {"type": "scrobble", "id": 999}),
	("/artists/lookup", {"artist": "Nobody"}, {"type": "artist", "name": "Nobody"}),
	("/tracks/lookup", {"title": "Nothing"}, {"type": "track", "title": "Nothing", "artists": []}),
	("/albums/lookup", {"album": "Nothing", "artist": "Ines Morel"}, {"type": "album", "title": "Nothing", "artists": ["Ines Morel"]}),
])
def test_not_found_says_what_was_asked_for(lib, path, query, entity):
	status, _, body = lib("GET", path, query=query)
	assert (status, body["error"]["details"]) == (404, {"entity": entity})


def test_adding_and_removing_a_track_artist(lib):
	i = entity_ids()
	_, _, body = lib("POST", f"/tracks/{i['undertow']}/artists/{i['ines']}", headers=FULL)
	assert [a["name"] for a in body["data"]["artists"]] == ["Marrow", "Tide", "Ines Morel"]
	_, _, body = lib("DELETE", f"/tracks/{i['undertow']}/artists/{i['ines']}", headers=FULL)
	assert [a["name"] for a in body["data"]["artists"]] == ["Marrow", "Tide"]


def test_moving_a_track_to_an_album_and_off_it(lib):
	i = entity_ids()
	_, _, body = lib("PUT", f"/tracks/{i['minuit_ines']}/album", json_body={"album_id": i["chambre_album"]}, headers=FULL)
	assert body["data"]["album"]["id"] == i["chambre_album"]
	_, _, body = lib("PUT", f"/tracks/{i['minuit_ines']}/album", json_body={"album_id": None}, headers=FULL)
	assert body["data"]["album"] is None


PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def data_url(kind, image_format=None, content=None):
	import base64, io
	from PIL import Image
	if content is None:
		buffer = io.BytesIO()
		Image.new("RGB", (1, 1)).save(buffer, format=image_format)
		content = buffer.getvalue()
	return f"data:image/{kind};base64," + base64.b64encode(content).decode()


@pytest.mark.parametrize("b64, status", [
	(PNG, 200),
	(data_url("jpeg", "JPEG"), 200),
	(data_url("PNG", "PNG"), 200),
	("data:image/png;base64,not*base64", 400),
	("just text", 400),
	# the server only shows jpeg, png and gif
	(data_url("webp", "WEBP"), 400),
	(data_url("png", content=b"hello, not an image"), 400),
	(data_url("jpeg", "PNG"), 400),
	(None, 400),
], ids=["png", "jpeg", "upper-case-type", "not-base64", "not-a-data-url", "webp", "text-as-png", "png-as-jpeg", "missing"])
def test_setting_an_image(lib, b64, status):
	from maloja.server import webserver
	from test_server import get
	got, _, body = lib("PUT", f"/artists/{entity_ids()['ines']}/image", json_body={"b64": b64}, headers=FULL)
	assert got == status, body
	if status == 200:
		assert get(webserver, body["data"]["image_url"])[0] == 200


@pytest.mark.parametrize("path", ["/wrapped/2024", "/summary?from=2024/06&to=2024/07", "/summary?in=2024"])
def test_a_range_query_can_be_sent_back(lib, path):
	path, _, query = path.partition("?")
	_, _, body = lib("GET", path, query=dict(q.split("=") for q in query.split("&")) if query else None)
	again = dict(q.split("=") for q in body["data"]["range"]["query"].split("&"))
	status, _, scrobbles = lib("GET", "/scrobbles", query=again)
	assert status == 200, (body["data"]["range"], scrobbles)


### the admin's session from other sites

# what a browser sends with a request another site's page makes, and what a script like curl sends
CROSS_SITE = [{"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "http://127.0.0.1:42111"}]
OWN_PAGE = [{"Sec-Fetch-Site": "same-origin"}, {"Origin": "http://127.0.0.1"}, {}]


@pytest.mark.parametrize("headers", CROSS_SITE + OWN_PAGE, ids=["same-site", "cross-site", "other-origin", "same-origin", "own-origin", "no-browser"])
def test_the_admin_session_only_changes_things_from_maloja_itself(lib, api, headers):
	from maloja.apis import apikeystore
	allowed = headers in OWN_PAGE
	cookie = admin_cookie()
	# another site's page can send a form or no body, but not json
	status, _, _ = api("POST", "/apis/mlj_1/apikey_scope", form={"identifier": "testclient", "scope": "full"}, headers={**cookie, **headers})
	assert (status == 200, apikeystore.scope("testclient")) == (allowed, "full" if allowed else "scrobble")
	status, _, _ = lib("POST", f"/scrobbles/{T}/reparse", headers={**cookie, **headers})
	assert status == (200 if allowed else 401)


def test_the_admin_session_works_behind_a_proxy_that_rewrites_host(api):
	from maloja.apis import apikeystore
	# over plain http there's no Sec-Fetch-Site, and the Origin is the public address the Host no longer shows
	headers = {**admin_cookie(), "Origin": "http://music.lan"}
	status, _, body = api("POST", "/apis/mlj_1/apikey_scope", json={"identifier": "testclient", "scope": "full"}, headers=headers)
	assert (status, apikeystore.scope("testclient")) == (200, "full"), body


def test_a_link_that_makes_a_duplicate_answers_with_the_one_that_is_left(lib):
	tide = sqldb.get_artist_id("Tide", create_new=False)
	sqldb.add_scrobble({"time": T + 600, "track": {"artists": ["Marrow"], "title": "Undertow", "album": {"albumtitle": "Salt Year", "artists": ["Marrow"]}}, "origin": "client:test", "rawscrobble": None})
	solo_track = sqldb.get_track_id({"artists": ["Marrow"], "title": "Undertow"}, create_new=False)
	solo_album = sqldb.get_album_id({"albumtitle": "Salt Year", "artists": ["Marrow"]}, create_new=False)

	# with Tide added, they're the same as the Marrow and Tide ones, and get merged
	for path, kind in [(f"/albums/{solo_album}/artists/{tide}", "album"), (f"/tracks/{solo_track}/artists/{tide}", "track")]:
		status, _, body = lib("POST", path, headers=FULL)
		assert status == 200, body
		assert [a["name"] for a in body["data"]["artists"]] == ["Marrow", "Tide"]
		_, _, again = lib("GET", f"/{kind}s/{body['data']['id']}")
		assert again["data"]["id"] == body["data"]["id"]


def test_a_key_is_never_repeated_back(lib, api):
	_, _, body = lib("GET", "/scrobbles", query={"key": "fullkey", "per_page": 1})
	assert "fullkey" not in body["pagination"]["next"]
	_, _, body = lib("GET", "/scrobbles", query={"apikey": "fullkey", "per_page": 1})
	assert "fullkey" not in body["pagination"]["next"]
	# an old client that sends its key in the body, the way v1 takes it
	status, _, text = api("POST", BASE + "/scrobbles", json={"key": "fullkey", "artists": ["A"], "title": "B"}, headers=SCROBBLE)
	assert status == 400
	assert "fullkey" not in text


def test_names_in_any_script_filter_and_paginate(lib):
	from urllib.parse import urlsplit, parse_qsl
	for time in (T + 700, T + 760):
		sqldb.add_scrobble({"time": time, "track": {"artists": ["윤슬"], "title": "물결"}, "origin": "client:test", "rawscrobble": None})
	status, _, body = lib("GET", "/scrobbles", query=[("artist", "윤슬")])
	assert (status, body["pagination"]["total"]) == (200, 2), body
	_, _, first = lib("GET", "/scrobbles", query=[("title", "물결"), ("artist", "윤슬"), ("per_page", 1)])
	link = urlsplit(first["pagination"]["next"])
	status, _, second = lib("GET", link.path.removeprefix(BASE), query=parse_qsl(link.query))
	assert (status, [s["time"] for s in second["data"]]) == (200, [T + 700]), second


### while the database is being upgraded

@pytest.mark.parametrize("method, path, body, headers", [
	("POST", "/scrobbles", {"artists": ["A"], "title": "B", "time": T + 5000}, SCROBBLE),
	("GET", f"/scrobbles/{T}", None, None),
	("GET", "/search?q=min", None, None),
	("GET", "/wrapped/2024", None, None),
	("PUT", "/artists/1/image", {"b64": "data:image/png;base64,AAAA"}, FULL),
], ids=["submit", "scrobble", "search", "wrapped", "image"])
def test_data_routes_wait_for_the_database(lib, monkeypatch, method, path, body, headers):
	from maloja import database
	monkeypatch.setitem(database.dbstatus, "healthy", False)
	path, _, query = path.partition("?")
	status, response_headers, response = lib(method, path, query=dict([query.split("=")]) if query else None, json_body=body, headers=headers)
	assert (status, response["error"]["type"]) == (503, "not_ready"), response
	assert response_headers["Retry-After"]
	assert not scrobble_exists(T + 5000)


@pytest.mark.parametrize("kind", ["tracks", "albums"])
def test_adding_an_artist_twice_changes_nothing(lib, kind):
	i = entity_ids()
	target = i["undertow"] if kind == "tracks" else i["chambre_album"]
	first = lib("POST", f"/{kind}/{target}/artists/{i['other']}", headers=FULL)
	second = lib("POST", f"/{kind}/{target}/artists/{i['other']}", headers=FULL)
	assert (first[0], second[0]) == (200, 200), second[2]
	assert second[2]["data"]["artists"] == first[2]["data"]["artists"]


def test_a_track_keeps_its_last_artist(lib):
	i = entity_ids()
	status, _, body = lib("DELETE", f"/tracks/{i['minuit_other']}/artists/{i['other']}", headers=FULL)
	assert status == 400, body
	assert body["error"]["details"]["parameter"] == "artist_id"
	assert sqldb.get_track(i["minuit_other"])["artists"] == ["Other Artist"]


def test_an_album_can_lose_its_last_artist(lib):
	# no artists means various artists
	i = entity_ids()
	status, _, body = lib("DELETE", f"/albums/{i['chambre_album']}/artists/{i['ines']}", headers=FULL)
	assert status == 200, body
	assert body["data"]["artists"] == []


@pytest.mark.parametrize("query, steps", [
	# the last step is cut short at the end of the range, rather than dropped
	({"in": "2024", "step": "month", "step_size": 5}, [("January to May 2024", 0), ("June to October 2024", 6), ("November to December 2024", 0)]),
	({"in": "2024-06-01", "step": "day", "step_size": 2, "artist": "Ines Morel"}, [("01 June 2024", 4)]),
], ids=["months", "days"])
def test_steps_cover_the_whole_range(lib, query, steps):
	status, _, body = lib("GET", "/pulse", query=query)
	assert status == 200, body
	assert [(r["range"]["label"], r["scrobbles"]) for r in body["data"]] == steps


### the spec matches what the routes answer

def test_every_read_answers_as_the_spec_says(lib):
	from maloja.apis.native_v2 import ROUTES
	i = {**entity_ids(), **ids()}
	paths = {"/artists/{id}": i["ines"], "/tracks/{id}": i["undertow"], "/albums/{id}": i["chambre_album"], "/scrobbles/{id}": T}
	queries = {"/performance": {"artist": "Ines Morel"}, "/search": {"q": "min"}, "/artists/lookup": {"artist": "Ines Morel"},
		"/tracks/lookup": {"title": "Undertow"}, "/albums/lookup": {"album": "Salt Year"}}
	checked = 0
	for method, path in ROUTES:
		if method != "GET" or path == "/openapi.json":
			continue
		real = path.replace("{year}", "2024")
		for prefix, id in paths.items():
			real = real.replace(prefix, prefix.replace("{id}", str(id)))
		status, _, body = lib("GET", real, query=queries.get(path), headers=FULL)
		assert status == 200, (path, body)
		checked += 1
	assert checked > 20


def test_the_spec_lists_the_errors_a_route_can_give(lib):
	_, _, spec = lib("GET", "/openapi.json")
	for path, operations in spec["paths"].items():
		if path in ("/info", "/openapi.json"):
			continue
		for method, operation in operations.items():
			if method == "parameters":
				continue
			names = {p.get("$ref", "").rsplit("/", 1)[-1] for p in operation.get("parameters", []) + operations.get("parameters", [])}
			# a parameter can be wrong, a key can be needed, the database can be upgrading, and names can match several entities
			expected = {"400", "401"} | ({"503"} if path != "/auth/check" else set()) | ({"409"} if names & {"title", "album"} else set())
			assert expected <= set(operation["responses"]), (method, path, expected - set(operation["responses"]))
