import json

import pytest

from maloja.database import sqldb


# 2024-06-01 12:00 UTC, and one scrobble a year earlier
T = 1717243200
LAST_YEAR = T - 366 * 86400

CHAMBRE = {"artists": ["Ines Morel"], "title": "Chambre Claire", "album": {"albumtitle": "Chambre Claire", "artists": ["Ines Morel"]}}
MINUIT_INES = {"artists": ["Ines Morel"], "title": "Minuit"}
MINUIT_OTHER = {"artists": ["Other Artist"], "title": "Minuit"}
UNDERTOW = {"artists": ["Marrow", "Tide"], "title": "Undertow"}


@pytest.fixture
def lib(api):
	scrobbles = [
		(T, CHAMBRE), (T + 60, CHAMBRE), (LAST_YEAR, CHAMBRE),
		(T + 120, MINUIT_INES), (T + 180, MINUIT_INES),
		(T + 240, MINUIT_OTHER),
		(T + 300, UNDERTOW),
	]
	for time, track in scrobbles:
		sqldb.add_scrobble({"time": time, "track": track, "origin": "client:test", "rawscrobble": None})

	def get(path, *query):
		status, _, body = api("GET", "/apis/mlj_1/" + path, query=list(query))
		return status, json.loads(body)

	return get


@pytest.mark.parametrize("endpoint, query, check", [
	("trackinfo", [("artist", "Ines Morel"), ("title", "Chambre Claire")], lambda b: b["track"]["title"] == "Chambre Claire" and b["scrobbles"] == 3),
	("numscrobbles", [("artist", "Ines Morel"), ("title", "Chambre Claire")], lambda b: b["amount"] == 3),
	("scrobbles", [("artist", "Ines Morel"), ("title", "Chambre Claire")], lambda b: [s["track"]["title"] for s in b["list"]] == ["Chambre Claire"] * 3),
	# every artist value counts, in any order
	("trackinfo", [("artist", "Tide"), ("artist", "Marrow"), ("title", "Undertow")], lambda b: b["track"]["title"] == "Undertow"),
	("albuminfo", [("artist", "Ines Morel"), ("albumtitle", "Chambre Claire")], lambda b: b["album"]["albumtitle"] == "Chambre Claire" and b["scrobbles"] == 3),
], ids=["trackinfo", "numscrobbles", "scrobbles", "artist-order", "albuminfo"])
def test_artist_with_a_title_means_the_track_or_album_artist(lib, endpoint, query, check):
	status, body = lib(endpoint, *query)
	assert status == 200, body
	assert check(body), body


@pytest.mark.parametrize("endpoint, query, check", [
	("trackinfo", ("title", "Chambre Claire"), lambda b: b["track"]["artists"] == ["Ines Morel"] and b["scrobbles"] == 3),
	("scrobbles", ("title", "Chambre Claire"), lambda b: len(b["list"]) == 3),
	("albuminfo", ("albumtitle", "Chambre Claire"), lambda b: b["album"]["artists"] == ["Ines Morel"]),
], ids=["trackinfo", "scrobbles", "albuminfo"])
def test_a_unique_title_is_enough(lib, endpoint, query, check):
	status, body = lib(endpoint, query)
	assert status == 200, body
	assert check(body), body


def test_an_ambiguous_title_lists_the_candidates(lib):
	status, body = lib("trackinfo", ("title", "Minuit"))
	assert status == 409, body
	assert body["error"]["type"] == "ambiguous_entity"
	assert sorted(t["artists"] for t in body["error"]["value"]) == [["Ines Morel"], ["Other Artist"]]


def test_albums_of_an_artist_are_a_list(lib):
	status, body = lib("albums", ("artist", "Ines Morel"))
	assert status == 200, body
	assert [a["albumtitle"] for a in body["list"]] == ["Chambre Claire"]


def test_albums_of_an_unknown_artist_are_not_found(lib):
	status, body = lib("albums", ("artist", "Nobody"))
	assert status == 404, body


def test_track_counts_follow_the_time_range(lib):
	status, body = lib("tracks", ("artist", "Ines Morel"), ("in", "2023"))
	assert status == 200, body
	assert {t["title"]: t["scrobbles"] for t in body["list"]} == {"Chambre Claire": 1, "Minuit": 0}


def test_summary_top_track_and_album_follow_the_artist_filter(lib):
	status, body = lib("summary", ("artist", "Marrow"))
	assert status == 200, body
	assert (body["top_track"], body["top_album"]) == ("Marrow, Tide - Undertow", "-")


@pytest.mark.parametrize("endpoint, query", [
	("charts/albums", [("artist", "Nobody")]),
	("charts/tracks", [("artist", "Nobody")]),
	("summary", [("artist", "Nobody")]),
	("albuminfo", [("artist", "Nobody"), ("albumtitle", "Chambre Claire")]),
])
def test_an_unknown_artist_is_not_found_and_not_created(lib, endpoint, query):
	status, body = lib(endpoint, *query)
	assert status == 404, body
	assert "Nobody" not in sqldb.get_artists()


@pytest.mark.parametrize("endpoint, name, value", [
	("numscrobbles", "from", "bogus"),
	("numscrobbles", "in", "lastmonth"),
	# a month that doesn't exist used to mean no limit at all
	("numscrobbles", "to", "2024/13"),
	# a year whose end is out of the calendar's range
	("numscrobbles", "in", "9999"),
	# a fourth part used to be dropped without a word
	("numscrobbles", "in", "2024/06/01/99"),
	("numscrobbles", "perpage", "abc"),
	# too big for the database
	("scrobbles", "perpage", "9223372036854775808"),
	("numscrobbles", "trail", "x"),
	("pulse", "step", "bad"),
])
def test_invalid_input_is_a_400_naming_the_parameter(lib, endpoint, name, value):
	status, body = lib(endpoint, (name, value))
	assert status == 400, body
	assert body["error"]["type"] == "invalid_parameter"
	assert body["error"]["value"] == {"parameter": name, "value": value}


@pytest.mark.parametrize("query, name", [
	([("query", "Min"), ("max", "bad")], "max"),
	([], "query"),
])
def test_invalid_search_input_is_a_400(lib, query, name):
	status, body = lib("search", *query)
	assert status == 400, body
	assert body["error"]["value"]["parameter"] == name


def test_a_time_can_be_a_json_number(api, lib):
	status, _, body = api("GET", "/apis/mlj_1/numscrobbles", json={"in": 2024})
	assert (status, json.loads(body)["amount"]) == (200, 6), body


@pytest.mark.parametrize("query, amount", [
	(("in", "2023-06"), 1),
	(("from", "2024-06-01"), 6),
])
def test_iso_dates_are_understood(lib, query, amount):
	status, body = lib("numscrobbles", query)
	assert status == 200, body
	assert body["amount"] == amount


# scrobbles come newest first unless reverse is off
@pytest.mark.parametrize("value", ["false", "0", "no"])
def test_reverse_accepts_false_values(lib, value):
	status, body = lib("scrobbles", ("reverse", value))
	assert status == 200, body
	assert body["list"][0]["time"] == LAST_YEAR


@pytest.mark.parametrize("name", ["reverse", "associated", "separate"])
def test_a_flag_with_another_value_is_a_400(lib, name):
	status, body = lib("scrobbles", ("artist", "Ines Morel"), (name, "maybe"))
	assert status == 400, body
	assert body["error"]["value"] == {"parameter": name, "value": "maybe"}


# endpoints about an artist keep the artist filter when a title comes along
@pytest.mark.parametrize("endpoint, query, check", [
	("artistinfo", [("artist", "Other Artist"), ("title", "Minuit")], lambda b: b["artist"] == "Other Artist"),
	("charts/tracks", [("artist", "Other Artist"), ("title", "Minuit")], lambda b: [(e["track"]["artists"], e["track"]["title"]) for e in b["list"]] == [(["Other Artist"], "Minuit")]),
	("tracks", [("artist", "Ines Morel"), ("albumtitle", "Chambre Claire"), ("in", "2023")], lambda b: {t["title"]: t["scrobbles"] for t in b["list"]} == {"Chambre Claire": 1, "Minuit": 0}),
], ids=["artistinfo", "charts-tracks", "tracks"])
def test_an_artist_filter_survives_a_title(lib, endpoint, query, check):
	status, body = lib(endpoint, *query)
	assert status == 200, body
	assert check(body), body


def test_an_explicit_track_artist_wins_over_the_artist(lib):
	status, body = lib("numscrobbles", ("artist", "Ines Morel"), ("trackartist", "Other Artist"), ("title", "Minuit"))
	assert (status, body["amount"]) == (200, 1), body


# Minuit and Undertow have no album; an album that doesn't exist must not mean them
@pytest.mark.parametrize("query", [
	[("artist", "Other Artist"), ("albumtitle", "Chambre Claire")],
	[("albumtitle", "No Such Album")],
], ids=["wrong-artist", "unknown-title"])
def test_an_unknown_album_has_no_scrobbles(lib, query):
	status, body = lib("scrobbles", *query)
	assert (status, body["list"]) == (200, []), body


def test_a_track_without_artists_does_not_break_a_title_lookup(lib):
	# an image upload that names only a title can leave a track with no artists
	sqldb.get_track_id({"artists": [], "title": "Future"})
	sqldb.add_scrobble({"time": T + 900, "track": {"artists": ["Delta"], "title": "Future"}, "origin": "client:test", "rawscrobble": None})
	status, body = lib("scrobbles", ("title", "Future"))
	assert status == 200, body
	assert [s["track"]["artists"] for s in body["list"]] == [["Delta"]]


# filters an endpoint doesn't use are left alone, as before
@pytest.mark.parametrize("endpoint, query", [
	("charts/artists", ("artist", "Nobody")),
	("artists", ("title", "Minuit")),
])
def test_filters_an_endpoint_does_not_use_are_ignored(lib, endpoint, query):
	status, body = lib(endpoint, query)
	assert status == 200, body


PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def test_a_picture_can_still_go_to_a_new_artist(api):
	status, _, body = api("POST", "/apis/mlj_1/addpicture", json={"key": "testkey", "artist": "Brand New", "b64": PNG})
	assert status == 200, body
	assert "Brand New" in sqldb.get_artists()


def test_reads_wait_for_the_database(lib, monkeypatch):
	from maloja import database
	monkeypatch.setitem(database.dbstatus, "healthy", False)
	status, body = lib("scrobbles", ("artist", "Somebody"))
	assert status == 503, body


def test_an_invalid_time_names_the_key_that_was_used(lib):
	# since wins over from, so the bad value that counts is until's
	status, body = lib("numscrobbles", ("since", "2023"), ("from", "oops"), ("until", "oops"))
	assert status == 400, body
	assert body["error"]["value"]["parameter"] == "until"
