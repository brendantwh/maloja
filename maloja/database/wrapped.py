# Wrapped: a summary of one year of listening
# the period of each year is 1 January to 15 November unless changed in the settings,
# single years can have their own period, which is stored here

from datetime import date

import sqlalchemy as sql

from .. import malojatime
from . import sqldb
from .sqldb import DB


class WrappedError(Exception):
	pass


@sqldb.connection_provider
def list_ranges(dbconn=None):
	rows = dbconn.execute(sql.select(DB['wrapped_ranges']).order_by(DB['wrapped_ranges'].c.year))
	return {row.year: (date.fromisoformat(row.first_day), date.fromisoformat(row.last_day)) for row in rows}


def load_ranges():
	malojatime.wrapped_overrides = list_ranges()

# right away, the web interface works out the current Wrapped before the database has started
load_ranges()


def _parse_day(value, name):
	if isinstance(value, date):
		return value
	try:
		return date.fromisoformat(value)
	except (TypeError, ValueError):
		raise WrappedError(f"{name} must be a date like 2026-11-15")


@sqldb.connection_provider
def set_range(year, first_day, last_day, dbconn=None):
	try:
		year = int(year)
	except (TypeError, ValueError):
		raise WrappedError("Year must be a number")
	first_day = _parse_day(first_day, "Start")
	last_day = _parse_day(last_day, "End")
	if first_day.year != year or last_day.year != year:
		raise WrappedError(f"Both days must be in {year}")
	if last_day < first_day:
		raise WrappedError("The end can't be before the start")

	values = {'first_day': first_day.isoformat(), 'last_day': last_day.isoformat()}
	op = sqldb.sqliteinsert(DB['wrapped_ranges']).values(year=year, **values)
	dbconn.execute(op.on_conflict_do_update(index_elements=['year'], set_=values))
	malojatime.wrapped_overrides = {**malojatime.wrapped_overrides, year: (first_day, last_day)}


@sqldb.connection_provider
def delete_range(year, dbconn=None):
	year = int(year)
	dbconn.execute(DB['wrapped_ranges'].delete().where(DB['wrapped_ranges'].c.year == year))
	malojatime.wrapped_overrides = {y: r for y, r in malojatime.wrapped_overrides.items() if y != year}
