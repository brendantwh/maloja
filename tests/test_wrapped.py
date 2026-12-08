import json
from datetime import date, datetime

import pytest

from maloja import database, malojatime


@pytest.fixture
def no_overrides(monkeypatch):
	monkeypatch.setattr(malojatime, "wrapped_overrides", {})


@pytest.mark.parametrize("today,year", [
	(date(2026, 11, 15), 2025), # last day of the 2026 period, still running
	(date(2026, 11, 16), 2026), # the day after it ends
	(date(2027, 3, 1), 2026),
])
def test_wrapped_switches_the_day_after_the_period_ends(no_overrides, today, year):
	assert malojatime.wrapped_year(today) == year


@pytest.mark.parametrize("start,end,expected", [
	("02-01", "12-31", (date(2026, 2, 1), date(2026, 12, 31))),
	# broken settings fall back to the default instead of breaking every page
	("13-01", "11-15", (date(2026, 1, 1), date(2026, 11, 15))),
	("02-29", "11-15", (date(2026, 1, 1), date(2026, 11, 15))),
	("12-01", "02-01", (date(2026, 1, 1), date(2026, 11, 15))),
])
def test_default_period_comes_from_settings(no_overrides, settings, start, end, expected):
	settings(wrapped_start=start, wrapped_end=end)
	assert malojatime.wrapped_dates(2026) == expected


def test_single_year_period_is_stored_and_used(db, no_overrides):
	db.wrapped.set_range(2025, "2025-01-01", "2025-10-31")
	malojatime.wrapped_overrides = {}
	db.wrapped.load_ranges()

	assert malojatime.wrapped_range(2025).timestamps() == malojatime.get_range_object(since="2025/01/01", to="2025/10/31").timestamps()
	assert malojatime.wrapped_year(date(2025, 11, 1)) == 2025 # the shorter period is over already
	assert malojatime.wrapped_dates(2026) == (date(2026, 1, 1), date(2026, 11, 15))

	db.wrapped.delete_range(2025)
	assert malojatime.wrapped_dates(2025) == (date(2025, 1, 1), date(2025, 11, 15))
	assert db.wrapped.list_ranges() == {}


@pytest.mark.parametrize("first,last", [
	("2026-11-15", "2026-01-01"), # end before start
	("2025-12-01", "2026-11-15"), # not in that year
	("15/11/2026", "2026-11-15"), # not a date
])
def test_invalid_single_year_period_is_refused(db, no_overrides, first, last):
	with pytest.raises(db.wrapped.WrappedError):
		db.wrapped.set_range(2026, first, last)
	assert db.wrapped.list_ranges() == {}


def ts(*parts):
	return int(datetime(*parts, tzinfo=malojatime.TIMEZONE).timestamp())


def scrobble(time, artist, title, duration=None):
	# the way real scrobbles come in, which also clears the cached stats
	database.incoming_scrobble({"track_artists": [artist], "track_title": title, "scrobble_time": time, "scrobble_duration": duration}, fix=False)


@pytest.fixture
def year_of_scrobbles(db, no_overrides):
	scrobble(ts(2025, 3, 1, 12), "Old Artist", "Hit")
	scrobble(ts(2025, 3, 2, 12), "Old Artist", "Hit")
	scrobble(ts(2025, 3, 3, 12), "Old Artist", "Hit")
	scrobble(ts(2026, 2, 2, 10), "Old Artist", "Hit", 200)
	scrobble(ts(2026, 2, 2, 11), "Old Artist", "Hit", 200)
	scrobble(ts(2026, 5, 1, 21), "New Artist", "Fresh", 200)
	scrobble(ts(2026, 5, 2, 21), "New Artist", "Fresh", 200)
	scrobble(ts(2026, 5, 3, 21), "New Artist", "Fresh", 200)
	scrobble(ts(2026, 12, 1, 12), "Late Artist", "After The Period")
	return db


def test_wrapped_stats(year_of_scrobbles):
	w = year_of_scrobbles.wrapped.get_wrapped(2026, today=date(2026, 12, 8))

	assert w["totals"] == {"scrobbles": 5, "artists": 2, "tracks": 2, "albums": 0}
	assert w["minutes"] == 17
	assert [(e["artist"], e["scrobbles"]) for e in w["top_artists"]] == [("New Artist", 3), ("Old Artist", 2)]
	assert w["top_artist_share"] == 60
	assert w["top_artist_track"]["track"]["title"] == "Fresh"
	assert [m["month"] for m in w["months"]] == list(range(1, 12))
	assert {m["month"]: m["scrobbles"] for m in w["months"] if m["scrobbles"]} == {2: 2, 5: 3}
	assert w["busiest_day"] == {"date": "2026-02-02", "scrobbles": 2}
	assert w["streak"] == {"days": 3, "first": "2026-05-01", "last": "2026-05-03"}
	assert w["top_hour"] == 21
	assert w["discoveries"]["artists"] == 1 and w["discoveries"]["tracks"] == 1
	assert w["discoveries"]["top_artists"][0]["artist"] == "New Artist"
	assert w["previous"]["year"] == 2025 and w["previous"]["change"] == 67
	assert [(e["artist"], e["previous_rank"]) for e in w["previous"]["artists"]] == [("New Artist", None), ("Old Artist", 1)]
	assert w["years"] == [2026, 2025]
	assert w["in_progress"] is False


def test_wrapped_stats_follow_earlier_scrobbles(year_of_scrobbles):
	# the stats are cached, but an earlier first play of the new artist still changes the discoveries
	assert year_of_scrobbles.wrapped.get_wrapped(2026)["discoveries"]["artists"] == 1
	scrobble(ts(2024, 6, 1, 12), "New Artist", "Fresh")
	assert year_of_scrobbles.wrapped.get_wrapped(2026)["discoveries"]["artists"] == 0


def test_comparison_follows_a_change_to_last_years_period(year_of_scrobbles):
	# the stats are cached, but last year's period isn't part of this year's
	assert year_of_scrobbles.wrapped.get_wrapped(2026)["previous"]["scrobbles"] == 3
	year_of_scrobbles.wrapped.set_range(2025, "2025-03-02", "2025-11-15")
	assert year_of_scrobbles.wrapped.get_wrapped(2026)["previous"]["scrobbles"] == 2


@pytest.mark.parametrize("year", [2024, 2027, 4000])
def test_no_wrapped_for_years_without_scrobbles(year_of_scrobbles, year):
	# the page and api are public, so a year without scrobbles mustn't cost a run over the database
	with pytest.raises(year_of_scrobbles.wrapped.WrappedError):
		year_of_scrobbles.wrapped.get_wrapped(year, today=date(2026, 12, 8))


def test_year_in_progress_is_compared_with_the_same_days_last_year(year_of_scrobbles):
	# on 2 March, 2025 counts up to 2 March too: the plays on 1 and 2 March, not the one on 3 March
	w = year_of_scrobbles.wrapped.get_wrapped(2026, today=date(2026, 3, 2))
	assert w["in_progress"] is True
	assert w["previous"]["scrobbles"] == 2


def test_changing_a_period_updates_the_pages_right_away(api, monkeypatch, no_overrides):
	from maloja.pkg_global.conf import auth
	monkeypatch.setattr(auth, "check_request", lambda request: {"user": "admin"})
	year = datetime.now(tz=malojatime.TIMEZONE).year

	# running until the end of the year, so this year's Wrapped isn't out yet
	status, _, body = api("POST", "/apis/mlj_1/wrapped_range", json={"year": year, "first_day": f"{year}-01-01", "last_day": f"{year}-12-31"})
	assert status == 200
	assert next(row for row in json.loads(body)["years"] if row["year"] == year)["custom"]
	assert malojatime.wrapped_year() == year - 1

	status, _, body = api("POST", "/apis/mlj_1/wrapped_range", json={"year": year, "first_day": f"{year}-12-01", "last_day": f"{year}-01-01"})
	assert status == 400 and json.loads(body)["error"]["desc"] == "The end can't be before the start"


@pytest.mark.parametrize("known,minutes", [(9, 20), (8, None)])
def test_minutes_only_with_enough_known_lengths(db, no_overrides, known, minutes):
	for i in range(10):
		scrobble(ts(2026, 3, 1, i), "Artist", "Track", 120 if i < known else None)
	assert db.wrapped.get_wrapped(2026)["minutes"] == minutes
