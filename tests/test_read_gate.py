import json

import pytest


READS = ["/apis/mlj_1/scrobbles", "/apis/mlj_1/charts/artists", "/apis/mlj_1/numscrobbles", "/apis/mlj_1/top/tracks"]
# the website's search box and clients checking the server use these without a key
OPEN = ["/apis/mlj_1/serverinfo", "/apis/mlj_1/search?query=a", "/apis/mlj_1/test"]


def call(api, path, headers=None):
	path, _, query = path.partition("?")
	status, _, body = api("GET", path, query=dict([query.split("=")]) if query else None, headers=headers)
	return status, json.loads(body)


@pytest.fixture
def gated(api, settings):
	settings(api_reads_require_key=True)
	return api


@pytest.mark.parametrize("path", READS)
def test_reads_are_public_by_default(api, path):
	assert call(api, path)[0] == 200


@pytest.mark.parametrize("path", READS)
def test_with_the_setting_on_reads_need_a_key(gated, path):
	status, body = call(gated, path)
	assert status == 401, body
	assert body["error"]["type"] == "authentication_required"


@pytest.mark.parametrize("auth", [
	{"query": "key=testkey"},
	{"headers": {"Authorization": "Bearer testkey"}},
	{"headers": {"Authorization": "Token testkey"}},
], ids=["query", "bearer", "token"])
def test_with_the_setting_on_a_key_opens_reads(gated, auth):
	path = "/apis/mlj_1/scrobbles" + ("?" + auth["query"] if "query" in auth else "")
	assert call(gated, path, headers=auth.get("headers"))[0] == 200


def test_with_the_setting_on_a_wrong_key_does_not(gated):
	assert call(gated, "/apis/mlj_1/scrobbles", headers={"Authorization": "Bearer wrong"})[0] == 401


@pytest.mark.parametrize("path", OPEN)
def test_with_the_setting_on_server_checks_and_search_stay_open(gated, path):
	assert call(gated, path)[0] == 200


def v2_reads():
	from maloja.apis.native_v2 import ROUTES
	# every GET route, apart from the ones about the server and the key itself
	return [path.replace("{id}", "1").replace("{year}", "2024") for method, path in ROUTES
		if method == "GET" and path not in ("/info", "/openapi.json", "/auth/check")]


def test_with_the_setting_on_every_v2_read_needs_a_key(gated):
	paths = v2_reads()
	assert len(paths) > 20
	_, _, spec = gated("GET", "/apis/mlj_2/openapi.json")
	for path, operations in json.loads(spec)["paths"].items():
		if "get" in operations and path not in ("/info", "/openapi.json", "/auth/check"):
			assert operations["get"]["security"] == [{}, {"key": []}], path
	for path in paths:
		status, _, body = gated("GET", "/apis/mlj_2" + path)
		assert (status, json.loads(body)["error"]["type"]) == (401, "auth_required"), (path, body)
		status, _, body = gated("GET", "/apis/mlj_2" + path, headers={"Authorization": "Bearer wrong"})
		assert (status, json.loads(body)["error"]["type"]) == (401, "invalid_key"), (path, body)
		status, _, body = gated("GET", "/apis/mlj_2" + path, headers={"Authorization": "Bearer testkey"})
		assert status != 401, (path, body)
