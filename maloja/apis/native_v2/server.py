import json
import os
from datetime import datetime

from bottle import response

from ... import database, malojatime
from ...__pkginfo__ import VERSION
from ...pkg_global.conf import malojaconfig
from ._core import route


SPEC = os.path.join(os.path.dirname(__file__), "openapi.json")


def timezone():
	tz = malojatime.TIMEZONE
	offset = datetime.now(tz).utcoffset()
	minutes = int(offset.total_seconds() // 60)
	name = getattr(tz, "key", None) or ("UTC" + (f"{'+' if minutes >= 0 else '-'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}" if minutes else ""))
	return {"name": name, "utc_offset_minutes": minutes}


@route("GET", "/info")
def info():
	return {
		"name": malojaconfig["NAME"],
		"version": VERSION,
		"api_version": 2,
		# day, week, month and year ranges are counted in this time zone
		"timezone": timezone(),
		# 0 is Sunday, 6 is Saturday
		"week_start": malojaconfig["WEEK_OFFSET"],
		"reads_require_key": bool(malojaconfig["API_READS_REQUIRE_KEY"]),
		"database": {"ready": database.dbstatus["healthy"], "complete": database.dbstatus["complete"]},
	}


@route("GET", "/auth/check", scope="scrobble", needs_db=False)
def auth_check(auth):
	return {"client": auth["client"], "scope": auth["scope"], "admin": auth["admin"]}


@route("GET", "/openapi.json", envelope=False)
def openapi():
	with open(SPEC) as f:
		return json.load(f)
