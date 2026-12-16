# query and body parameters of the v2 api, checked: a bad value is a 400 that names the parameter

from bottle import request

from ...malojauri import InvalidParameter, FLAG_VALUES, int_param


def text(name, default=None):
	value = request.query.getunicode(name)
	return default if value is None or value == "" else value


def texts(name):
	return [v for v in request.query.getall(name) if v != ""]


def integer(name, default=None, min=None, max=None):
	value = request.query.get(name)
	if value is None or value == "":
		return default
	number = int_param(name, value)
	if (min is not None and number < min) or (max is not None and number > max):
		raise InvalidParameter(name, value)
	return number


def flag(name, default=False):
	value = request.query.get(name)
	if value is None or value == "":
		return default
	try:
		return FLAG_VALUES[value.lower()]
	except KeyError:
		raise InvalidParameter(name, value)


def choice(name, options, default):
	value = text(name, default)
	if value not in options:
		raise InvalidParameter(name, value)
	return value


def pagination(default_per_page=50, max_per_page=500):
	return integer("page", 1, min=1), integer("per_page", default_per_page, min=1, max=max_per_page)


def body():
	"""The JSON body of a request, which must be an object"""
	try:
		data = request.json
	except Exception:
		data = None
	if data is None and request.content_length:
		raise InvalidParameter("body", "not a JSON object")
	data = data or {}
	if not isinstance(data, dict):
		raise InvalidParameter("body", "not a JSON object")
	return data
