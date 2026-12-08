from datetime import date

import pytest

from maloja import malojatime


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
