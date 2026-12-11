import pytest

from maloja import images, malojatime, thirdparty
from maloja.database import sqldb
from test_server import get


@pytest.fixture
def home(db, monkeypatch):
	from maloja.server import webserver

	# rendering pages looks up missing images; keep the tests off the network
	monkeypatch.setitem(thirdparty.services, "metadata", [])
	midnight = malojatime.today().first_stamp()

	def scrobble(minute, title, artist="Bruno Kastell"):
		sqldb.add_scrobble({"time": midnight + minute * 60, "track": {"artists": [artist], "title": title}, "origin": "client:test", "rawscrobble": None})

	def page():
		status, _, body = get(webserver, "/")
		assert status == 200, body
		return body

	return scrobble, page


@pytest.mark.parametrize("setting, shown", [(3, 3), (99, 31)])
def test_home_shows_the_set_number_of_days(home, settings, setting, shown):
	_, page = home
	settings(STARTPAGE_DAYS=setting)
	assert page().count('<article class="day') == shown


def test_plays_in_a_row_share_one_frame(home):
	scrobble, page = home
	for minute in (1, 2, 3):
		scrobble(minute, "Elektro")
	body = page()
	assert body.count('<a class="frame') == 1
	assert "&times;3" in body


def test_long_day_stops_after_24_frames(home):
	scrobble, page = home
	for minute in range(26):
		scrobble(minute, f"Track {minute}")
	body = page()
	assert body.count('<a class="frame') == 25  # 24 covers and the link to the rest
	assert "and 2 more" in body


@pytest.mark.parametrize("fancy", [False, True], ids=["title", "fancy-placeholder"])
def test_track_without_art_shows_its_title(home, settings, fancy):
	# with fancy placeholder art on, /image serves a generated picture, so the page asks for it instead
	scrobble, page = home
	settings(FANCY_PLACEHOLDER_ART=fancy)
	scrobble(1, "Nachtzug")
	track_id = sqldb.get_track_id({"artists": ["Bruno Kastell"], "title": "Nachtzug"})
	images.set_image_in_cache(url=None, track_id=track_id)
	try:
		body = page()
	finally:
		images.remove_image_from_cache(track_id=track_id)
	assert ('<span class="print type" aria-hidden="true"><span>Nachtzug</span></span>' in body) != fancy
