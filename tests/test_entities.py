import datetime
import re

import pytest

from maloja import malojatime, thirdparty
from maloja.database import sqldb
from test_server import admin_cookie, get


def month_start(months_ago):
	today = datetime.date.today().replace(day=1)
	year, month = divmod(today.year * 12 + today.month - 1 - months_ago, 12)
	return int(datetime.datetime(year, month + 1, 2, 12, tzinfo=malojatime.TIMEZONE).timestamp())


@pytest.fixture
def artist_page(db, monkeypatch):
	# a peak 8 months ago led by "Early Hit" and a bigger one 2 months ago led by "Late Hit"; Filler is played first in both
	from maloja.server import webserver

	monkeypatch.setitem(thirdparty.services, "metadata", [])
	plays = {8: {"Filler": 1, "Early Hit": 5}, 7: {"Filler": 1}, 5: {"Filler": 1}, 4: {"Filler": 1}, 2: {"Filler": 2, "Late Hit": 9}, 1: {"Filler": 1}}
	minute = 0
	for months_ago, tracks in plays.items():
		for title, n in tracks.items():
			for _ in range(n):
				minute += 1
				timestamp = month_start(months_ago) + minute * 60
				malojatime.register_scrobbletime(timestamp)
				sqldb.add_scrobble({"time": timestamp, "track": {"artists": ["Ines Morel"], "title": title}, "origin": "client:test", "rawscrobble": None})

	def page(cookie=None):
		status, _, body = get(webserver, "/artist?artist=Ines+Morel", cookie=cookie)
		assert status == 200, body
		return body

	return page


def test_peaks_are_named_after_the_most_played_track(artist_page):
	peaks = artist_page().split('<ul class="summits"')[1].split("</ul>")[0]
	assert ">Late Hit<" in peaks
	assert ">Early Hit<" in peaks


@pytest.mark.parametrize("admin", [False, True], ids=["public", "admin"])
def test_only_admins_can_drop_a_new_picture(artist_page, admin):
	body = artist_page(admin_cookie() if admin else None)
	assert ('class="portrait changeable-image" data-uploader="b64=>upload(' in body) == admin


def test_admin_icons_are_named_buttons(artist_page):
	# the edit, merge and associate icons were clickable divs that a keyboard couldn't reach
	body = artist_page(admin_cookie())
	# every icon that acts on a click is a button; the rule links are links with an icon inside
	acting = re.findall(r"<(\w+)(?=[^>]*clickable_icon)(?=[^>]*onclick)[^>]*>", body)
	assert acting and set(acting) == {"button"}
	assert re.search(r'<button type="button" title="Mark for merging" aria-label="Mark for merging"', body)


def test_last_scrobbles_count_the_whole_oldest_day(db, monkeypatch):
	# the newest 120 plays end partway through the fourth day back, which still has to show all 50 of its plays
	from maloja.server import webserver

	monkeypatch.setitem(thirdparty.services, "metadata", [])
	for days_ago, n in {4: 50, 3: 30, 2: 40, 1: 40}.items():
		noon = malojatime.today().next(-days_ago).first_stamp() + 12 * 3600
		for minute in range(n):
			malojatime.register_scrobbletime(noon + minute * 60)
			sqldb.add_scrobble({"time": noon + minute * 60, "track": {"artists": ["Ines Morel"], "title": f"Track {minute % 2}"}, "origin": "client:test", "rawscrobble": None})
	status, _, body = get(webserver, "/artist?artist=Ines+Morel")
	assert status == 200, body
	days = body.split('<section class="block" aria-labelledby="days-title">')[1].split("</section>")[0]
	assert re.findall(r">(\d+) plays</a>", days) == ["40", "40", "30", "50"]


def test_admin_icons_sit_in_the_entity_header(artist_page):
	head = artist_page(admin_cookie()).split('<section class="entity-head"')[1].split("</section>")[0]
	assert '<div id="icon_bar" class="icon-bar" role="group" aria-label="Admin">' in head
	assert 'id="editicon"' in head
