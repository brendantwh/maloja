import json

from maloja.apis._apikeys import ScopedKeyStore


def store(tmp_path):
	return ScopedKeyStore(file=str(tmp_path / "apikeys.yml"), scopefile=str(tmp_path / "apikey_scopes.yml"))


def test_a_key_can_only_scrobble_until_given_full_access(tmp_path):
	keys = store(tmp_path)
	keys.add_key("phone", "secret")
	assert keys.scope("phone") == "scrobble"
	keys.set_scope("phone", "full")
	# and it stays that way after a restart
	assert store(tmp_path).scope("phone") == "full"


def test_a_key_made_again_under_a_deleted_name_can_only_scrobble(tmp_path):
	keys = store(tmp_path)
	keys.add_key("phone", "secret")
	keys.set_scope("phone", "full")
	keys.update({"phone": None})
	keys.add_key("phone", "another")
	assert store(tmp_path).scope("phone") == "scrobble"


def admin_cookie():
	from maloja.pkg_global.conf import auth
	auth.change_pw("keys-test")
	return {"Cookie": f"{auth.cookie_token_name}={auth.login('admin', 'keys-test')}"}


def test_only_the_admin_can_change_what_a_key_may_do(api):
	from maloja.apis import apikeystore
	body = {"identifier": "testclient", "scope": "full"}

	# an api key, even one with full access, doesn't let you hand out access
	status, _, _ = api("POST", "/apis/mlj_1/apikey_scope", json={**body, "key": "testkey"})
	assert status == 403
	assert apikeystore.scope("testclient") == "scrobble"

	status, _, response = api("POST", "/apis/mlj_1/apikey_scope", json=body, headers=admin_cookie())
	assert status == 200, response
	assert apikeystore.scope("testclient") == "full"

	status, _, response = api("POST", "/apis/mlj_1/apikey_scope", json={**body, "scope": "everything"}, headers=admin_cookie())
	assert status == 400
	assert json.loads(response)["error"]["value"] == {"parameter": "scope", "value": "everything"}


def test_the_keys_page_shows_what_each_key_may_do(api):
	from maloja.apis import apikeystore
	from maloja.server import webserver
	from test_server import get
	apikeystore.scopes["testclient"] = "full"
	status, _, page = get(webserver, "/admin_apikeys", cookie=admin_cookie()["Cookie"] + "; adminmode=true")
	assert status == 200, page
	assert 'aria-label="Access for testclient"' in page
	assert '<option value="full" selected>' in page


def test_a_new_secret_under_an_existing_name_can_only_scrobble(tmp_path):
	keys = store(tmp_path)
	keys.add_key("phone", "secret")
	keys.set_scope("phone", "full")
	# what the admin page's New Key does when the name is taken
	keys.update({"phone": "another"})
	assert store(tmp_path).scope("phone") == "scrobble"
