# the native api, version 2, at /apis/mlj_2
# documented in API.md and openapi.json in this folder

from ._core import build_app, ROUTES

# importing the modules registers their routes
from . import server, scrobbles, library, charts, search, edits

PREFIX = "/apis/mlj_2/"


def mount(main):
	main.mount(PREFIX, build_app())
