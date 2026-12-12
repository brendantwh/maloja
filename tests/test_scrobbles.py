import re

import pytest

from maloja import malojatime, thirdparty
from maloja.database import sqldb
from test_server import admin_cookie, get


@pytest.fixture
def scrobbles(db, monkeypatch):
	# two plays today and one yesterday
	from maloja.server import webserver

	monkeypatch.setitem(thirdparty.services, "metadata", [])
	midnight = malojatime.today().first_stamp()
	for time, title in [(midnight + 60, "Today One"), (midnight + 120, "Today Two"), (midnight - 3600, "Yesterday")]:
		sqldb.add_scrobble({"time": time, "track": {"artists": ["Bruno Kastell"], "title": title}, "origin": "client:test", "rawscrobble": None})

	def page(path="/scrobbles", cookie=None):
		status, _, body = get(webserver, path, cookie=cookie)
		assert status == 200, body
		return body

	return page


def test_scrobbles_are_grouped_by_day(scrobbles):
	days = scrobbles().split('<section class="sday"')[1:]
	assert len(days) == 2
	assert ">Today Two<" in days[0] and ">Today One<" in days[0]
	assert ">Yesterday<" in days[1]


def test_admin_confirm_buttons_sit_four_levels_under_their_row(scrobbles):
	# edit.js finds the row of a Reparse or Delete button through exactly these four parents
	body = scrobbles(cookie=admin_cookie())
	cells = [cell.split("</td>")[0] for cell in body.split('<td class="scrobble_action_area">')[1:]]
	chain = r'<span class="scrobble_action_type">\s*<span class="confirmactions">\s*<button class="smallbutton warning" onclick="(reparse|delete)Scrobble'
	assert len(cells) == 3
	for cell in cells:
		assert set(re.findall(chain, cell)) == {"reparse", "delete"}


def test_scrobbles_page_shows_the_totals_for_each_period(scrobbles):
	body = scrobbles()
	totals = body.split('<dl class="range-totals">')[1].split("</dl>")[0]
	assert "<a href='/scrobbles?in=day'>2</a>" in totals
	assert "<a href='/scrobbles?in=alltime'>3</a>" in totals
