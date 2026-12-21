from .malojatime import get_range_object, InvalidTime
from bottle import FormsDict
import urllib
import math


class InvalidParameter(ValueError):
	def __init__(self,name,value):
		super().__init__(f"Invalid value for {name}: {value!r}")
		self.name = name
		self.value = value


def int_param(name,value,min=None,max=None):
	try:
		number = int(value)
	except (TypeError,ValueError):
		raise InvalidParameter(name,value)
	if (min is not None and number < min) or (max is not None and number > max):
		raise InvalidParameter(name,value)
	return number


# pages and amounts stay well inside what the database's integers hold
MAX_AMOUNT = 10**9
STEPS = ("day","week","month","year")


FLAG_VALUES = {"yes":True,"true":True,"1":True,"no":False,"false":False,"0":False}

def flag_param(keys,name):
	"""True or False for a yes/no key, None if it isn't given"""
	if name not in keys: return None
	value = keys.get(name)
	try:
		return FLAG_VALUES[value.lower()]
	except (KeyError,AttributeError):
		raise InvalidParameter(name,value)


# this also sets defaults!
def uri_to_internal(keys,accepted_entities=('artist','track','album'),forceTrack=False,forceArtist=False,forceAlbum=False,api=False):

	# output:
	# 1	keys that define the filtered object like artist or track
	# 2	keys that define time limits of the whole thing
	# 3	keys that define interal time ranges
	# 4	keys that define amount limits

	# if we force a type, that only means that the other types are not allowed
	# it could still have no type at all (any call that isn't filtering by entity)

	if forceTrack: accepted_entities = ('track',)
	if forceArtist: accepted_entities = ('artist',)
	if forceAlbum: accepted_entities = ('album',)

	# API backwards compatibility
	if "artist" in keys and "artist" not in accepted_entities:
		if "track" in accepted_entities:
			keys['trackartist'] = keys['artist']
		elif "album" in accepted_entities:
			keys['albumartist'] = keys['artist']

	# 'artist' together with a title also names that track's or album's artists
	# (trackartist and albumartist are the explicit keys and win when given)
	# the artist filter stays, for the endpoints and pages that are about the artist
	trackartists = keys.getall("trackartist")
	albumartists = keys.getall("albumartist")
	if "artist" in keys:
		if "track" in accepted_entities and "title" in keys and not trackartists:
			trackartists = keys.getall("artist")
		elif "album" in accepted_entities and "albumtitle" in keys and not albumartists:
			albumartists = keys.getall("artist")


	# 1
	filterkeys = {}
	# this only takes care of the logic - what kind of entity we're dealing with
	# it does not check with the database if it exists or what the canonical name is!!!
	if "track" in accepted_entities and "title" in keys:
		filterkeys.update({"track":{"artists":trackartists,"title":keys.get("title")}})
	if "artist" in accepted_entities and "artist" in keys:
		filterkeys.update({"artist": keys.get("artist"), "associated": bool(flag_param(keys,"associated"))})
		# associated is only used for filtering by artist, to indicate that we include associated artists
		# for actual artist charts, to show that we want to count them, use 'unified'
	if "album" in accepted_entities and "albumtitle" in keys:
		filterkeys.update({"album":{"artists":albumartists,"albumtitle":keys.get("albumtitle")}})



	# 2
	limitkeys = {}
	# each has a few names, the first one given counts
	used = [next((name for name in names if name in keys),None) for names in (("since","from","start"),("to","until","end"),("in","within","during"))]
	since,to,within = (keys.get(name) if name else None for name in used)
	try:
		limitkeys["timerange"] = get_range_object(since=since,to=to,within=within)
	except InvalidTime as e:
		name = next(name for name in used if name and keys.get(name) == e.value)
		raise InvalidParameter(name,e.value)

	#3
	delimitkeys = {"step":"year","stepn":1,"trail":1}
	if "step" in keys: [delimitkeys["step"],delimitkeys["stepn"]] = (keys["step"].split("-") + [1])[:2]
	if "stepn" in keys: delimitkeys["stepn"] = keys["stepn"] #overwrite if explicitly given
	if delimitkeys["step"] not in STEPS: raise InvalidParameter("step",keys["step"])
	if "stepn" in delimitkeys: delimitkeys["stepn"] = int_param("stepn" if "stepn" in keys else "step",delimitkeys["stepn"],max=1000) #in both cases, convert it here
	if "trail" in keys: delimitkeys["trail"] = int_param("trail",keys["trail"],max=1000)
	# a step size or trail below 1 never advances and makes range generation loop forever
	delimitkeys["stepn"] = max(1, delimitkeys["stepn"])
	delimitkeys["trail"] = max(1, delimitkeys["trail"])
	if "cumulative" in keys: delimitkeys["trail"] = math.inf



	#4
	amountkeys = {"page":0,"perpage":math.inf if api else 100} # api doesnt paginate per default
	if "max" in keys: amountkeys["page"],amountkeys["perpage"] = 0, int_param("max",keys["max"],min=0,max=MAX_AMOUNT)
	#different max than the internal one! the user doesn't get to disable pagination
	if "page" in keys: amountkeys["page"] = int_param("page",keys["page"],min=0,max=MAX_AMOUNT)
	if "perpage" in keys: amountkeys["perpage"] = int_param("perpage",keys["perpage"],min=0,max=MAX_AMOUNT)
	#amountkeys["reverse"] = (keys.get("reverse","no").lower() == "yes")
	# we have different defaults for different things, so here we need to actually pass true false or nothing dependent
	# on whether its specified
	reverse = flag_param(keys,"reverse")
	if reverse is not None: amountkeys['reverse'] = reverse

	#5
	specialkeys = {}
	#if "remote" in keys: specialkeys["remote"] = keys["remote"]
	specialkeys["separate"] = bool(flag_param(keys,"separate"))
	for k in keys:
		if k in ['remote','b64']:
			# TODO: better solution!
			specialkeys[k] = keys[k]


	return filterkeys, limitkeys, delimitkeys, amountkeys, specialkeys



def create_uri(path,*keydicts):
	return path + "?" + uriencode(*keydicts)

def uriencode(*keydicts):
	keyd = {}
	for kd in keydicts:
		keyd.update(kd)

	return compose_querystring(internal_to_uri(keyd))


def internal_to_uri(keys):
	urikeys = FormsDict()

	#filter
	if "artist" in keys:
		urikeys.append("artist",keys["artist"])
		if keys.get("associated"): urikeys.append("associated","yes")
	if "track" in keys:
		for a in keys["track"]["artists"]:
			urikeys.append("trackartist",a)
		urikeys.append("title",keys["track"]["title"])
	if "album" in keys:
		for a in keys["album"].get("artists") or []:
			urikeys.append("albumartist",a)
		urikeys.append("albumtitle",keys["album"]["albumtitle"])


	#time
	if "timerange" in keys:
		keydict = keys["timerange"].urikeys()
		for k in keydict:
			urikeys.append(k,keydict[k])
	elif "within" in keys:
		urikeys.append("in",time_str(keys["within"]))
	else:
		if "since" in keys and keys["since"] is not None:
			urikeys.append("since",time_str(keys["since"]))
		if "to" in keys and keys["to"] is not None:
			urikeys.append("to",time_str(keys["to"]))

	# delimit
	if "step" in keys:
		urikeys.append("step",keys["step"])
	if "stepn" in keys:
		urikeys.append("stepn",str(keys["stepn"]))
	if "trail" in keys:
		if keys["trail"] == math.inf:
			urikeys.append("cumulative","yes")
		else:
			urikeys.append("trail",str(keys["trail"]))

	# stuff
	#if "max_" in keys:
	#	urikeys.append("max",str(keys["max_"]))
	if "page" in keys:
		urikeys.append("page",str(keys["page"]))
	if "perpage" in keys:
		urikeys.append("perpage",str(keys["perpage"]))
	if "reverse" in keys:
		urikeys.append("reverse","yes" if keys['reverse'] else "no")

	if keys.get("separate",False):
		urikeys.append("separate","yes")


	return urikeys





# necessary because urllib.parse.urlencode doesnt handle multidicts
def compose_querystring(*dicts,exclude=[]):

	st = ""
	keys = remove_identical(*dicts)
	for k in keys:
		if k in exclude: continue
		values = keys.getall(k)
		st += "&".join(urllib.parse.urlencode({k:v},safe="/") for v in values)
		st += "&"
	return st[:-1] if st.endswith("&") else st  # remove last ampersand


# takes any number of multidicts and normal dicts and creates a formsdict with duplicate values removed
def remove_identical(*dicts):
	#combine multiple dicts
	keys = FormsDict()
	for d in dicts:
		for k in d:
			try: #multidicts
				for v in d.getall(k):
					keys.append(k,v)
			except Exception: #normaldicts
				v = d.get(k)
				keys.append(k,v)

	return keys
