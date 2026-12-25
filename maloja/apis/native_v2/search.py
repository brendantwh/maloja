from ... import database
from ...malojauri import InvalidParameter
from . import _params as params
from . import _serialize as ser
from ._core import route


def best_first(query, name):
	# names that start with the query first, then names with a word that does, then the rest; shorter first
	name = name.lower()
	return (0 if name.startswith(query) else 1 if " " + query in name else 2, len(name))


@route("GET", "/search", scope="read")
def search():
	query = params.text("q")
	if query is None:
		raise InvalidParameter("q", None)
	query = query.lower()
	kinds = params.texts("type") or ["artists", "tracks", "albums"]
	for kind in kinds:
		if kind not in ("artists", "tracks", "albums"):
			raise InvalidParameter("type", kind)
	limit = params.integer("limit", 10, min=1, max=50)

	result = {}
	if "artists" in kinds:
		found = sorted(database.db_search(query, type="ARTIST"), key=lambda a: best_first(query, a))
		result["artists"] = [ser.artist(a) for a in found[:limit]]
	if "tracks" in kinds:
		found = sorted(database.db_search(query, type="TRACK"), key=lambda t: best_first(query, t["title"]))
		result["tracks"] = [ser.track(t) for t in found[:limit]]
	if "albums" in kinds:
		found = sorted(database.db_search(query, type="ALBUM"), key=lambda a: best_first(query, a["albumtitle"]))
		result["albums"] = [ser.album(a) for a in found[:limit]]
	return result
