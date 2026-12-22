import json
import re
import time

import pytest

from maloja.database import sqldb
from test_server import get

PASSWORD = "pages-test"
LOGIN_FORM = 'id="password"'

PAGES = [
	"/",
	"/artist?artist=%EC%9C%A4%EC%8A%AC",
	"/artist?artist=Bruno+Kastell",
	# a title next to the artist must not turn the artist page into a track lookup
	"/artist?artist=Bruno+Kastell&title=Elektro",
	"/track?trackartist=Bruno+Kastell&title=Elektro",
	"/album?albumartist=Bruno+Kastell&albumtitle=Second+Skin",
	"/charts_artists?in=year",
	"/charts_tracks?in=month",
	"/charts_albums?in=alltime",
	"/top_artists",
	"/top_tracks",
	"/top_albums",
	"/pulse",
	"/performance?artist=Bruno+Kastell",
	"/scrobbles?in=week",
	"/about",
	"/wrapped",
	"/wait",
]

ADMIN_PAGES = [
	f"/admin_{name}" for name in
	("overview", "setup", "settings", "apikeys", "manual", "albumless", "rules", "rulesets", "aliases", "duplicates", "reparse", "wrapped", "import")
]


@pytest.fixture(scope="module")
def site(module_db):
	from maloja import thirdparty
	from maloja.pkg_global.conf import auth
	from maloja.server import webserver

	_, monkeypatch = module_db
	# rendering pages looks up missing images; keep the tests off the network
	monkeypatch.setitem(thirdparty.services, "metadata", [])

	now = int(time.time())
	album = {"albumtitle": "Second Skin", "artists": ["Bruno Kastell"]}
	for hours_ago, artists, title in [(1, ["Bruno Kastell"], "Elektro"), (2, ["Bruno Kastell"], "Elektro"), (3, ["윤슬"], "물결"), (30, ["Bruno Kastell"], "Night Bus")]:
		track = {"artists": artists, "title": title}
		if artists == ["Bruno Kastell"]:
			track["album"] = album
		sqldb.add_scrobble({"time": now - hours_ago * 3600, "track": track, "origin": "client:test", "rawscrobble": None})

	auth.change_pw(PASSWORD)
	token = auth.login("admin", PASSWORD)
	return webserver, f"{auth.cookie_token_name}={token}; adminmode=true"


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("admin", [False, True], ids=["public", "admin"])
def test_page_renders(site, path, admin):
	webserver, admin_cookie = site
	status, _, body = get(webserver, path, cookie=admin_cookie if admin else None)
	assert status == 200, body
	assert LOGIN_FORM not in body
	# the shell holds the one main landmark; a page body must not open a second
	assert body.count("<main") == 1


def test_home_screen_app_files_are_served(site):
	# iOS and Android read these to add Maloja to the home screen as an app of its own
	webserver, _ = site
	_, _, page = get(webserver, "/")
	manifest_path = re.search(r'<link rel="manifest" href="([^"]+)"', page).group(1)
	touch_icon_path = re.search(r'<link rel="apple-touch-icon" href="([^"]+)"', page).group(1)
	status, headers, manifest = get(webserver, manifest_path)
	assert status == 200
	assert headers["Content-Type"].startswith("application/manifest+json")
	manifest = json.loads(manifest)
	assert manifest["display"] == "standalone"
	for path in [touch_icon_path] + [icon["src"] for icon in manifest["icons"]]:
		status, headers, _ = get(webserver, path)
		assert (status, headers["Content-Type"]) == (200, "image/png"), path


@pytest.mark.parametrize("path", ADMIN_PAGES)
def test_admin_page_renders_for_admin(site, path):
	webserver, admin_cookie = site
	status, _, body = get(webserver, path, cookie=admin_cookie)
	assert status == 200, body
	assert LOGIN_FORM not in body


@pytest.mark.parametrize("path", ["/login", "/admin_overview"])
def test_login_page_is_malojas_own(site, path):
	# doreah's own login page has no viewport or language and its own colours; maloja serves its shell instead
	webserver, _ = site
	status, _, body = get(webserver, path)
	assert status == 200
	assert '<html lang="en">' in body
	assert "fetch('/auth/authenticate'" in body


@pytest.mark.parametrize("path", ADMIN_PAGES)
def test_admin_page_asks_visitors_to_log_in(site, path):
	webserver, _ = site
	status, _, body = get(webserver, path)
	assert status == 200
	assert LOGIN_FORM in body


@pytest.mark.parametrize("path", ["/scrobbles?in=bogus", "/pulse?step=bad"])
def test_page_with_invalid_input_is_a_bad_request(site, path):
	webserver, _ = site
	status, _, _ = get(webserver, path)
	assert status == 400
