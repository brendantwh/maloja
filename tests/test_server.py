import io
import os
from wsgiref.util import setup_testing_defaults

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


def test_missing_page_shows_error_page_in_admin_mode():
	from maloja.server import webserver

	status, _, _ = get(webserver, "/this_does_not_exist", cookie="adminmode=true")
	assert status == 404
