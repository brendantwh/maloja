import json
import re

import pytest

from maloja.database import sqldb


BASE = "/apis/mlj_2"
FULL = {"Authorization": "Bearer fullkey"}
SCROBBLE = {"Authorization": "Bearer testkey"}


@pytest.fixture
def v2(api):
	from maloja.apis import apikeystore
	apikeystore.keys["fullclient"] = "fullkey"
	apikeystore.scopes["fullclient"] = "full"

	def call(method, path, query=None, json_body=None, headers=None):
		status, response_headers, body = api(method, BASE + path, query=query, json=json_body, headers=headers)
		return status, response_headers, (json.loads(body) if body else None)

	return call


def admin_cookie():
	from maloja.pkg_global.conf import auth
	auth.change_pw("v2-test")
	return {"Cookie": f"{auth.cookie_token_name}={auth.login('admin', 'v2-test')}"}


### the frame: envelope, errors, cors, auth

def test_responses_are_enveloped_and_open_to_other_sites(v2):
	status, headers, body = v2("GET", "/info")
	assert status == 200
	assert body["data"]["api_version"] == 2
	assert headers["Access-Control-Allow-Origin"] == "*"


def test_a_preflight_is_answered(v2):
	status, headers, _ = v2("OPTIONS", "/info")
	assert status == 204
	assert "Authorization" in headers["Access-Control-Allow-Headers"]
	assert "DELETE" in headers["Access-Control-Allow-Methods"]


@pytest.mark.parametrize("method, path, status, type", [
	("GET", "/nothing/here", 404, "not_found"),
	("POST", "/info", 405, "method_not_allowed"),
])
def test_unknown_routes_answer_in_the_envelope(v2, method, path, status, type):
	got, _, body = v2(method, path)
	assert got == status
	assert body["error"]["type"] == type


@pytest.mark.parametrize("headers, query, status, expected", [
	(None, None, 401, "auth_required"),
	({"Authorization": "Bearer wrong"}, None, 401, "invalid_key"),
	(SCROBBLE, None, 200, {"client": "testclient", "scope": "scrobble", "admin": False}),
	({"Authorization": "Token testkey"}, None, 200, {"client": "testclient", "scope": "scrobble", "admin": False}),
	(None, {"key": "fullkey"}, 200, {"client": "fullclient", "scope": "full", "admin": False}),
], ids=["none", "wrong", "bearer", "token", "query"])
def test_auth_check_tells_who_a_key_is(v2, headers, query, status, expected):
	got, _, body = v2("GET", "/auth/check", query=query, headers=headers)
	assert got == status, body
	assert (body["data"] if status == 200 else body["error"]["type"]) == expected


def test_the_admin_session_has_full_access(v2):
	status, _, body = v2("GET", "/auth/check", headers=admin_cookie())
	assert status == 200, body
	assert body["data"] == {"client": None, "scope": "full", "admin": True}


def test_the_spec_lists_exactly_the_routes(v2):
	from maloja.apis.native_v2 import ROUTES
	status, _, spec = v2("GET", "/openapi.json")
	assert status == 200
	documented = {(method.upper(), path) for path, ops in spec["paths"].items() for method in ops if method != "parameters"}
	assert documented == set(ROUTES)
