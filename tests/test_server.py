import io
import os
from wsgiref.util import setup_testing_defaults

import pytest
from PIL import Image

from maloja.pkg_global.conf import data_dir


def get(app, path, cookie=None):
	path, _, query = path.partition("?")
	environ = {"REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": query, "wsgi.input": io.BytesIO()}
	if cookie is not None:
		environ["HTTP_COOKIE"] = cookie
	setup_testing_defaults(environ)
	result = {}

	def start_response(status, headers, exc_info=None):
		result["status"] = int(status.split()[0])
		result["headers"] = dict(headers)

	body = b"".join(app(environ, start_response))
	return result["status"], result["headers"], body.decode(errors="replace")


def test_cached_image_is_served_with_its_type():
	from maloja.server import webserver

	# cached images are stored without a file extension
	os.makedirs(data_dir['cache']('images'), exist_ok=True)
	Image.new("RGB", (4, 4)).save(data_dir['cache']('images', 'cached-image'), format="PNG")

	status, headers, _ = get(webserver, "/cacheimages/cached-image")
	assert status == 200
	assert headers["Content-Type"] == "image/png"


@pytest.mark.parametrize("path, status", [
	("/image?artist_id=987654", 307), ("/static/svg/placeholder_artist.svg", 200), ("/cacheimages/open-image", 200), ("/images/open-image.png", 200),
])
def test_other_sites_can_read_images(path, status):
	from maloja import images
	from maloja.server import webserver
	for folder in (data_dir['cache']('images'), data_dir['images']()):
		os.makedirs(folder, exist_ok=True)
	Image.new("RGB", (4, 4)).save(data_dir['cache']('images', 'open-image'), format="PNG")
	Image.new("RGB", (4, 4)).save(data_dir['images']('open-image.png'))
	images.set_image_in_cache(url=None, artist_id=987654)
	try:
		got, headers, _ = get(webserver, path)
	finally:
		images.remove_image_from_cache(artist_id=987654)
	assert (got, headers["Access-Control-Allow-Origin"]) == (status, "*")


def admin_cookie():
	from maloja.pkg_global.conf import auth

	auth.change_pw("server-test")
	token = auth.login("admin", "server-test")
	return f"{auth.cookie_token_name}={token}; adminmode=true"


@pytest.mark.parametrize("logged_in", [False, True], ids=["admin_cookie_only", "logged_in_admin"])
def test_missing_page_shows_error_page_in_admin_mode(logged_in):
	from maloja.server import webserver

	cookie = admin_cookie() if logged_in else "adminmode=true"
	status, _, body = get(webserver, "/this_does_not_exist", cookie=cookie)
	assert status == 404
	assert "Not found: &#39;this_does_not_exist&#39;" in body


def test_every_stylesheet_carries_the_version():
	# unversioned files are cached for an hour, so an upgrade could pair new styles with old cached tokens
	import re
	from maloja.server import webserver

	status, _, body = get(webserver, "/about")
	assert status == 200, body
	sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', body)
	assert any(s.startswith("/tokens.css?v=") for s in sheets)
	assert all("?v=" in s for s in sheets if s.startswith("/") and not s.startswith("/static_custom/"))
