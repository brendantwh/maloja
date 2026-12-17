### API KEYS
### symmetric keys are fine since we hopefully use HTTPS

import yaml

from doreah.keystore import KeyStore
from doreah.logging import log

from ..pkg_global.conf import data_dir


# what a key may do: 'scrobble' keys submit scrobbles (and pictures, in v1),
# 'full' keys can also change the library through the v2 api
SCOPES = ('scrobble','full')
DEFAULT_SCOPE = 'scrobble'


class ScopedKeyStore(KeyStore):
	"""doreah's key store, with a scope for every key, kept in a file of its own"""

	def __init__(self,scopefile,**kwargs):
		self.scopefile = scopefile
		self.scopes = self.load_scopes()
		super().__init__(**kwargs)

	def scope(self,identifier):
		"""The scope of a key, or None if there is no such key"""
		if identifier not in self.keys:
			return None
		return self.scopes.get(identifier,DEFAULT_SCOPE)

	def set_scope(self,identifier,scope):
		if identifier not in self.keys:
			raise KeyError(identifier)
		if scope not in SCOPES:
			raise ValueError(scope)
		self.scopes[identifier] = scope
		self.write_scopes()

	def add_key(self,identifier,key):
		# a new secret under a name that's taken is a new key, so it starts out able to scrobble only
		replaced = identifier in self.keys and self.keys[identifier] != key
		super().add_key(identifier,key)
		if replaced and self.scopes.pop(identifier,None) is not None:
			self.write_scopes()

	def delete_key(self,identifier):
		super().delete_key(identifier)
		# a new key under the same name starts out able to scrobble only
		if self.scopes.pop(identifier,None) is not None:
			self.write_scopes()

	def load_scopes(self):
		try:
			with open(self.scopefile) as f:
				scopes = yaml.safe_load(f)
			return scopes if isinstance(scopes,dict) else {}
		except FileNotFoundError:
			return {}

	def write_scopes(self):
		with open(self.scopefile,"w") as f:
			yaml.dump(self.scopes,f)


apikeystore = ScopedKeyStore(
	file=data_dir['clients']("apikeys.yml"),
	scopefile=data_dir['clients']("apikey_scopes.yml"),
	save_endpoint="/apis/mlj_1/apikeys"
)


from .. import upgrade
upgrade.upgrade_apikeys()


def key_from_request(request):
	"""The api key a request carries: an Authorization header (Bearer or Token) or a key in the query"""
	scheme, _, token = (request.get_header("Authorization") or "").partition(" ")
	if scheme.lower() in ("bearer","token") and token.strip():
		return token.strip()
	return request.query.get("key") or request.query.get("apikey")


def client_from_request(request):
	"""The client whose key the request carries, or None"""
	key = key_from_request(request)
	return (apikeystore.check_and_identify_key(key) or None) if key else None


def reads_allowed(request):
	"""Whether a request may read listening data: always, unless the setting asks for a key (or the admin's login)"""
	from ..pkg_global.conf import malojaconfig, auth
	if not malojaconfig["API_READS_REQUIRE_KEY"]:
		return True
	return client_from_request(request) is not None or bool(auth.check_request(request))


# skip regular authentication if api key is present in request
# an api key now ONLY permits scrobbling tracks, no other admin tasks
def api_key_correct(request,args,kwargs):
	if "key" in kwargs:
		apikey = kwargs.pop("key")
	elif "apikey" in kwargs:
		apikey = kwargs.pop("apikey")
	else: return False

	client = apikeystore.check_and_identify_key(apikey)
	if client:
		return {'client':client}
	else:
		return False
