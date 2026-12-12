import re

import pytest

from maloja import malojatime, thirdparty
from maloja.database import sqldb
from test_server import get


@pytest.fixture
def chart(db, monkeypatch):
	# this week: A 4, C 3, B 2, D 1 plays; last week: A 3, B 2, C 1
	from maloja.server import webserver

	monkeypatch.setitem(thirdparty.services, "metadata", [])
	this_week = malojatime.thisweek().first_stamp()
	last_week = malojatime.thisweek().next(-1).first_stamp()
	minute = 0
	for start, plays in [(last_week, {"A": 3, "B": 2, "C": 1}), (this_week, {"A": 4, "C": 3, "B": 2, "D": 1})]:
		for title, n in plays.items():
			for _ in range(n):
				minute += 1
				sqldb.add_scrobble({"time": start + minute * 60, "track": {"artists": ["Bruno Kastell"], "title": f"Track {title}"}, "origin": "client:test", "rawscrobble": None})

	status, _, body = get(webserver, "/charts_tracks?in=week")
	assert status == 200, body
	return body


def ranking(body):
	return body.split('<table class="ranking">')[1].split("</table>")[0]


def test_chart_shows_movement_since_last_week(chart):
	table = ranking(chart)
	row = lambda title: table.split(f">Track {title}<")[0].rsplit("<tr", 1)[1]
	assert "up from 3" in row("C")
	assert "down from 2" in row("B")
	assert 'class="move new"' in row("D")


def test_number_one_leads_the_page_and_not_the_ranking(chart):
	lockup = chart.split('<article class="number-one wide">')[1].split("</article>")[0]
	assert ">Track A<" in lockup
	assert '<dt>Last chart</dt><dd class="num">No. 1</dd>' in lockup  # A led last week too
	assert ">Track A<" not in ranking(chart)


def test_number_one_plays_link_to_its_scrobbles(chart):
	# the old ranking linked every play count, the No. 1's included, to those scrobbles
	lockup = chart.split('<article class="number-one wide">')[1].split("</article>")[0]
	assert re.search(r'<dt>Plays</dt><dd class="num"><a href="/scrobbles\?trackartist=Bruno\+Kastell&amp;title=Track\+A&amp;in=[^"]+">4</a>', lockup)


@pytest.mark.parametrize("period", ["week", "alltime"])
def test_certification_counts_every_play(chart, settings, period):
	# Track C has 3 plays this week and 4 in all; at 4 for Gold it is Gold on the weekly chart too
	from maloja.server import webserver

	settings(SCROBBLES_GOLD=4)
	status, _, body = get(webserver, f"/charts_tracks?in={period}")
	assert status == 200, body
	row = ranking(body).split(">Track C</a>")[1].split("</td>")[0]
	assert "cert-gold" in row
