# Wrapped: a summary of one year of listening
# the period of each year is 1 January to 15 November unless changed in the settings,
# single years can have their own period, which is stored here

from datetime import date, datetime, time, timedelta

import sqlalchemy as sql

from .. import malojatime
from ..pkg_global.conf import malojaconfig
from . import sqldb
from .sqldb import DB
from .dbcache import cached_wrapper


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


def _parse_year(value):
	try:
		year = int(value)
	except (TypeError, ValueError):
		raise WrappedError("Year must be a number")
	if not 1970 <= year <= 9998:
		raise WrappedError("There is no Wrapped for that year")
	return year


def _parse_day(value, name):
	if isinstance(value, date):
		return value
	try:
		return date.fromisoformat(value)
	except (TypeError, ValueError):
		raise WrappedError(f"{name} must be a date like 2026-11-15")


@sqldb.connection_provider
def set_range(year, first_day, last_day, dbconn=None):
	year = _parse_year(year)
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
	year = _parse_year(year)
	dbconn.execute(DB['wrapped_ranges'].delete().where(DB['wrapped_ranges'].c.year == year))
	malojatime.wrapped_overrides = {y: r for y, r in malojatime.wrapped_overrides.items() if y != year}


def describe_ranges(today=None):
	"""The period of every year that has scrobbles or its own period, for the admin area"""
	if today is None: today = datetime.now(tz=malojatime.TIMEZONE).date()
	years = sorted(set(available_years(today)) | set(malojatime.wrapped_overrides) | {today.year}, reverse=True)
	rows = []
	for year in years:
		first_day, last_day = malojatime.wrapped_dates(year)
		rows.append({
			"year": year,
			"first_day": first_day.isoformat(),
			"last_day": last_day.isoformat(),
			"custom": year in malojatime.wrapped_overrides,
		})
	default_first, default_last = malojatime.wrapped_default_dates(today.year)
	return {
		"default": {"first_day": default_first.strftime("%m-%d"), "last_day": default_last.strftime("%m-%d")},
		"current": malojatime.wrapped_year(today),
		"years": rows,
	}


# the stats

TOP = 5
COMPARE = 10
# minutes listened are only shown when this share of scrobbles has a known length
MINUTES_COVERAGE = 0.9
WEEKDAYS = ["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"]


@sqldb.connection_provider
def first_year(dbconn=None):
	first = dbconn.execute(sql.select(sql.func.min(DB['scrobbles'].c.timestamp))).scalar()
	return None if first is None else datetime.fromtimestamp(first, malojatime.TIMEZONE).year


def available_years(today=None):
	"""Every year from the first scrobble to now, newest first"""
	if today is None: today = datetime.now(tz=malojatime.TIMEZONE).date()
	first = first_year()
	if first is None: return []
	return list(range(today.year, first - 1, -1))


@sqldb.connection_provider
def _scrobble_lengths(since, to, dbconn=None):
	S, T = DB['scrobbles'].c, DB['tracks'].c
	# what the scrobbler said was played, otherwise the length of the track
	length = sql.func.coalesce(sql.case((S.duration > 0, S.duration)), sql.case((T.length > 0, T.length)))
	op = sql.select(S.timestamp, length.label('length')).select_from(
		sql.join(DB['scrobbles'], DB['tracks'], S.track_id == T.id)
	).where(S.timestamp.between(since, to)).order_by(S.timestamp)
	return dbconn.execute(op).all()


@sqldb.connection_provider
def _first_scrobbles(to, dbconn=None):
	"""Time of the first scrobble of each artist (associated artists counted as their target) and track"""
	S, TA, AA = DB['scrobbles'].c, DB['trackartists'].c, DB['associated_artists'].c
	artist = sql.func.coalesce(AA.target_artist, TA.artist_id)
	artists = sql.select(artist.label('id'), sql.func.min(S.timestamp).label('first')).select_from(
		sql.join(DB['scrobbles'], DB['trackartists'], S.track_id == TA.track_id).join(
			DB['associated_artists'], TA.artist_id == AA.source_artist, isouter=True)
	).where(S.timestamp <= to).group_by(artist)
	tracks = sql.select(S.track_id.label('id'), sql.func.min(S.timestamp).label('first')).where(
		S.timestamp <= to).group_by(S.track_id)
	return (
		{row.id: row.first for row in dbconn.execute(artists)},
		{row.id: row.first for row in dbconn.execute(tracks)}
	)


def _minutes(lengths):
	known = [length for _, length in lengths if length is not None]
	if not lengths or len(known) < MINUTES_COVERAGE * len(lengths):
		return None
	# the few unknown ones are counted as average ones
	return round(sum(known) / len(known) * len(lengths) / 60)


def _habits(lengths, first_day, last_day, week_offset):
	times = [datetime.fromtimestamp(timestamp, malojatime.TIMEZONE) for timestamp, _ in lengths]

	months = {month: 0 for month in range(first_day.month, last_day.month + 1)}
	days = {}
	clock = [[0] * 24 for _ in range(7)] # sunday first
	for t in times:
		months[t.month] = months.get(t.month, 0) + 1
		days[t.date()] = days.get(t.date(), 0) + 1
		clock[(t.weekday() + 1) % 7][t.hour] += 1

	streak = {"days": 0, "first": None, "last": None}
	run_start, previous = None, None
	for day in sorted(days):
		if previous is None or day - previous != timedelta(days=1):
			run_start = day
		length = (day - run_start).days + 1
		if length > streak["days"]:
			streak = {"days": length, "first": run_start.isoformat(), "last": day.isoformat()}
		previous = day

	# the earliest one if there's a tie
	busiest = max(sorted(days.items()), key=lambda item: item[1], default=None)
	weekday_totals = [sum(row) for row in clock]
	hour_totals = [sum(row[hour] for row in clock) for hour in range(24)]

	# rows in the order of the configured start of the week
	offset = week_offset % 7
	order = [(offset + i) % 7 for i in range(7)]

	return {
		"months": [{"month": month, "name": date(2001, month, 1).strftime("%B"), "scrobbles": count} for month, count in sorted(months.items())],
		"clock": [{"weekday": WEEKDAYS[d], "hours": clock[d]} for d in order],
		"top_weekday": WEEKDAYS[weekday_totals.index(max(weekday_totals))] if times else None,
		"top_hour": hour_totals.index(max(hour_totals)) if times else None,
		"busiest_day": {"date": busiest[0].isoformat(), "scrobbles": busiest[1]} if busiest else None,
		"listening_days": len(days),
		"streak": streak,
	}


@cached_wrapper
@sqldb.connection_provider
def _stats(year, since, prev_since, prev_to, week_offset, to=None, dbconn=None):
	# since isn't passed as a keyword, so the cache is cleared by every new scrobble up to the end
	# of the period, also earlier ones, which change discoveries and the comparison to last year
	# last year's period and the week offset are arguments only so a change to them is a new cache entry
	rng = malojatime.wrapped_range(year)
	first_day, last_day = malojatime.wrapped_dates(year)

	lengths = _scrobble_lengths(since, to, dbconn=dbconn)
	artists = sqldb.count_scrobbles_by_artist(since=since, to=to, associated=True, dbconn=dbconn)
	tracks = sqldb.count_scrobbles_by_track(since=since, to=to, dbconn=dbconn)
	albums = sqldb.count_scrobbles_by_album(since=since, to=to, dbconn=dbconn)

	top_artist_track = None
	if artists:
		by_top_artist = sqldb.count_scrobbles_by_track_of_artist(since=since, to=to, artist=artists[0]['artist'], associated=True, dbconn=dbconn)
		top_artist_track = dict(by_top_artist[0]) if by_top_artist else None

	first_artists, first_tracks = _first_scrobbles(to, dbconn=dbconn)
	new_artists = [entry for entry in artists if first_artists.get(entry['artist_id'], 0) >= since]
	new_tracks = [entry for entry in tracks if first_tracks.get(entry['track_id'], 0) >= since]

	previous = None
	prev_scrobbles = sqldb.get_scrobbles_num(since=prev_since, to=prev_to, dbconn=dbconn)
	if prev_scrobbles:
		prev_charts = sqldb.count_scrobbles_by_artist(since=prev_since, to=prev_to, associated=True, resolve_ids=False, dbconn=dbconn)
		prev_ranks = {entry['artist_id']: entry['rank'] for entry in prev_charts}
		previous = {
			"year": year - 1,
			"scrobbles": prev_scrobbles,
			"change": round((len(lengths) - prev_scrobbles) / prev_scrobbles * 100),
			"artists": [{**entry, "previous_rank": prev_ranks.get(entry['artist_id'])} for entry in artists[:COMPARE]],
		}

	return {
		"year": year,
		"range": rng.__json__(),
		"uri": rng.uri(),
		"totals": {
			"scrobbles": len(lengths),
			"artists": len(artists),
			"tracks": len(tracks),
			"albums": len(albums),
		},
		"minutes": _minutes(lengths),
		# copies, the charts are cached and shared with everything else
		"top_artists": [dict(entry) for entry in artists[:TOP]],
		"top_tracks": [dict(entry) for entry in tracks[:TOP]],
		"top_albums": [dict(entry) for entry in albums[:TOP]],
		"top_artist_share": round(artists[0]['scrobbles'] / len(lengths) * 100) if artists else None,
		"top_artist_track": top_artist_track,
		**_habits(lengths, first_day, last_day, week_offset),
		"discoveries": {
			"artists": len(new_artists),
			"tracks": len(new_tracks),
			"top_artists": [dict(entry) for entry in new_artists[:TOP]],
		},
		"previous": previous,
	}


def get_wrapped(year=None, today=None):
	"""Everything about the Wrapped of one year, by default the latest one that is over"""
	if today is None: today = datetime.now(tz=malojatime.TIMEZONE).date()
	year = malojatime.wrapped_year(today) if year is None else _parse_year(year)
	# anyone can ask for any year, so only the ones that can have scrobbles get the stats worked out
	years = available_years(today)
	if year not in years and year not in malojatime.wrapped_overrides:
		raise WrappedError("There is no Wrapped for that year")
	rng = malojatime.wrapped_range(year)
	since, to = rng.timestamps()
	first_day, last_day = malojatime.wrapped_dates(year)
	in_progress = first_day <= today <= last_day
	prev_since, prev_to = malojatime.wrapped_range(year - 1).timestamps()
	if in_progress:
		# a year that isn't over yet is compared with last year up to the same day
		try: same_day = today.replace(year=year - 1)
		except ValueError: same_day = today.replace(year=year - 1, day=28) # 29 February
		prev_to = min(prev_to, int(datetime.combine(same_day, time.max, malojatime.TIMEZONE).timestamp()))
	return {
		**_stats(year, since, prev_since, prev_to, malojaconfig["WEEK_OFFSET"], to=to),
		"in_progress": in_progress,
		"years": years,
	}
