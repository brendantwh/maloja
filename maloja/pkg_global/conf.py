import os

import doreah.auth
import doreah.logging
from doreah.configuration import Configuration
from doreah.configuration import types as tp


from ..__pkginfo__ import VERSION


# this mode specifies whether we run some auxiliary task instead of the main server
AUX_MODE = True


# if DATA_DIRECTORY is specified, this is the directory to use for EVERYTHING, no matter what
# but with asynnetrical structure, cache and logs in subfolders
# otherwise, each directory is treated seperately
# in that case, individual settings for each are respected
# DIRECRORY_CONFIG, DIRECRORY_STATE, DIRECTORY_LOGS and DIRECTORY_CACHE
# config can only be determined by environment variable, the others can be loaded
# from the config files

# we don't specify 'default' values in the normal sense of the config object
# the default is none, meaning the app should figure it out (depending on environment)
# the actual 'default' values of our folders are simply in code since they are dependent on environment (container?)
# and we need to actually distinguish them from the user having specified something

# USEFUL FUNCS
pthj = os.path.join

def is_dir_usable(pth):
	try:
		os.makedirs(pth,exist_ok=True)
		return os.access(pth,os.W_OK)
	except Exception:
		return False

def get_env_vars(key,pathsuffix=[]):
	return [pthj(pth,*pathsuffix) for pth in os.environ.get(key,'').split(':') if pth != '']



directory_info = {
	"config":{
		"sentinel":".maloja_config_sentinel",
		"possible_folders_container":[
			"/config/config"
		],
		"possible_folders":[
			"/etc/maloja",
			os.path.expanduser("~/.local/share/maloja")
		],
		"setting":"directory_config"
	},
	"cache":{
		"sentinel":".maloja_cache_sentinel",
		"possible_folders_container":[
			"/config/cache"
		],
		"possible_folders":[
			"/var/cache/maloja",
			os.path.expanduser("~/.local/share/maloja/cache"),
			"/tmp/maloja"
		],
		"setting":"directory_cache"
	},
	"state":{
		"sentinel":".maloja_state_sentinel",
		"possible_folders_container":[
			"/config/state"
		],
		"possible_folders":[
			"/var/lib/maloja",
			os.path.expanduser("~/.local/share/maloja")
		],
		"setting":"directory_state"
	},
	"logs":{
		"sentinel":".maloja_logs_sentinel",
		"possible_folders_container":[
			"/config/logs"
		],
		"possible_folders":[
			"/var/log/maloja",
			os.path.expanduser("~/.local/share/maloja/logs")
		],
		"setting":"directory_logs"
	}
}

# function that
#   checks if one has been in use before and writes it to dict/config
#   if not, determines which to use and writes it to dict/config
# returns determined folder
def find_good_folder(datatype):
	info = directory_info[datatype]

	possible_folders = info['possible_folders']
	if os.environ.get("MALOJA_CONTAINER"):
		possible_folders = info['possible_folders_container'] + possible_folders

	# check each possible folder if its used
	for p in possible_folders:
		if os.path.exists(pthj(p,info['sentinel'])):
			if is_dir_usable(p):
				#print(p,"was apparently used as maloja's folder for",datatype,"- fixing in settings")
				return p
			else:
				raise PermissionError(f"Can no longer use previously used {datatype} folder {p}")

	#print("Could not find previous",datatype,"folder")
	# check which one we can use
	for p in possible_folders:
		if is_dir_usable(p):
			#print(p,"has been selected as maloja's folder for",datatype)
			return p
	#print("No folder can be used for",datatype)
	#print("This should not happen!")
	raise PermissionError(f"No folder could be found for {datatype}")





### STEP 1 - find out where the settings file is

maloja_dir_config = os.environ.get("MALOJA_DATA_DIRECTORY") or os.environ.get("MALOJA_DIRECTORY_CONFIG")

if maloja_dir_config is None:
	# if nothing is set, we set our own
	maloja_dir_config = find_good_folder('config')
else:
	pass
	# if there is an environment variable, this is 100% explicitly defined by the user, so we respect it
	# the user might run more than one instances on the same machine, so we don't do any heuristics here
	# if you define this, we believe it!

os.makedirs(maloja_dir_config,exist_ok=True)
settingsfile = pthj(maloja_dir_config,"settings.ini")


### STEP 2 - create settings object


malojaconfig = Configuration(
	settings={
		"Setup":{
			"data_directory":(tp.String(),										"Data Directory",				None,					"Folder for all user data. Overwrites all choices for specific directories."),
			"directory_config":(tp.String(),									"Config Directory",				None,					"Folder for config data. Only applied when global data directory is not set."),
			"directory_state":(tp.String(),										"State Directory",				None,					"Folder for state data. Only applied when global data directory is not set."),
			"directory_logs":(tp.String(),										"Log Directory",				None,					"Folder for log data. Only applied when global data directory is not set."),
			"directory_cache":(tp.String(),										"Cache Directory",				None,					"Folder for cache data. Only applied when global data directory is not set."),
			"skip_setup":(tp.Boolean(),											"Skip Setup",					False,					"Make server setup process non-interactive. Vital for Docker."),
			"force_password":(tp.String(),										"Force Password",				None,					"On startup, overwrite admin password with this one. This should usually only be done via environment variable in Docker."),
			"clean_output":(tp.Boolean(),										"Avoid Mutable Console Output",	False,					"Use if console output will be redirected e.g. to a web interface.")
		},
		"Debug":{
			"logging":(tp.Boolean(),											"Enable Logging",				True),
			"dev_mode":(tp.Boolean(),											"Enable developer mode",		False),
		},
		"Network":{
			"host":(tp.String(),												"Host",							"*",					"Host for your server, e.g. '*' for dual stack, '::' for IPv6 or '0.0.0.0' for IPv4"),
			"port":(tp.Integer(),												"Port",							42010),
			"api_reads_require_key":(tp.Boolean(),								"API Reads Need a Key",			False,					"Only answer API requests for your listening data (scrobbles, charts, stats) when they carry one of your API keys. The website stays public either way."),
		},
		"Technical":{
			"cache_expire_positive":(tp.Integer(),								"Image Cache Expiration", 				60,		"Days until images are refetched"),
			"cache_expire_negative":(tp.Integer(),								"Image Cache Negative Expiration",		5,		"Days until failed image fetches are reattempted"),
			"db_max_memory":(tp.Integer(min=0,max=100),							"RAM Percentage soft limit",			70,		"RAM Usage in percent at which Maloja should no longer increase its database cache."),
			"use_request_cache":(tp.Boolean(),									"Use request-local DB Cache",			False),
			"use_global_cache":(tp.Boolean(),									"Use global DB Cache",					True,	"This is vital for Maloja's performance. Do not disable this unless you have a strong reason to."),
			"db_wal_mode":(tp.Boolean(),										"Use SQLite WAL mode",					True,	"Lets pages load while scrobbles are being written. Disable this if your data directory is on a network share (NFS/SMB), where WAL mode is not safe.")
		},
		"Fluff":{
			"scrobbles_gold":(tp.Integer(),										"Scrobbles for Gold (Track)",	250,				"How many scrobbles a track needs to be considered 'Gold' status"),
			"scrobbles_platinum":(tp.Integer(),									"Scrobbles for Platinum (Track)",500,				"How many scrobbles a track needs to be considered 'Platinum' status"),
			"scrobbles_diamond":(tp.Integer(),									"Scrobbles for Diamond (Track)",1000,				"How many scrobbles a track needs to be considered 'Diamond' status"),
			"scrobbles_gold_album":(tp.Integer(),								"Scrobbles for Gold (Album)",	500,				"How many scrobbles an album needs to be considered 'Gold' status"),
			"scrobbles_platinum_album":(tp.Integer(),							"Scrobbles for Platinum (Album)",750,				"How many scrobbles an album needs to be considered 'Platinum' status"),
			"scrobbles_diamond_album":(tp.Integer(),							"Scrobbles for Diamond (Album)",1500,				"How many scrobbles an album needs to be considered 'Diamond' status"),
			"name":(tp.String(),												"Name",							"Generic Maloja User"),
			"album_trim":(tp.Boolean(),											"Trim album title",				False,				"Removes EP and Single from album titles (affects mainly Apple Music scrobbles)"),
			"delete_double_scrobble":(tp.Integer(),								"Delete double scrobbles",		0,					"Ignore a scrobble if the same track was already scrobbled within this many seconds of it. 0 = disabled")
		},
		"Third Party Services":{
			"metadata_providers":(tp.List(tp.String()),							"Metadata Providers",			['deezer','audiodb','musicbrainz','lastfm','spotify'],	"List of which metadata providers should be used in what order. Musicbrainz is rate-limited and should not be used first. Last.fm now needs a Pro account and Spotify a Premium one for this, so they come last."),
			"scrobble_lastfm":(tp.Boolean(),									"Proxy-Scrobble to Last.fm",	False),
			"lastfm_api_key":(tp.String(),										"Last.fm API Key",				None),
			"lastfm_api_secret":(tp.String(),									"Last.fm API Secret",			None),
			"lastfm_api_sk":(tp.String(),										"Last.fm API Session Key",		None),
			"lastfm_username":(tp.String(),										"Last.fm Username",				None),
			"lastfm_password":(tp.String(),										"Last.fm Password",				None),
			"spotify_api_id":(tp.String(),										"Spotify API ID",				None),
			"spotify_api_secret":(tp.String(),									"Spotify API Secret",			None),
			"audiodb_api_key":(tp.String(),										"TheAudioDB API Key",			"123",	"TheAudioDB's free public key is 123; a premium key raises its limits"),
			"other_maloja_url":(tp.String(),									"Other Maloja Instance URL",	None),
			"other_maloja_api_key":(tp.String(),								"Other Maloja Instance API Key",None),
			"track_search_provider":(tp.String(),								"Track Search Provider",		None),
			"send_stats":(tp.Boolean(),											"Send Statistics",				None),
			"proxy_images":(tp.Boolean(),										"Image Proxy",					True,	"Whether third party images should be downloaded and served directly by Maloja (instead of just linking their URL)")

		},
		"Database":{
			"album_information_trust":(tp.Choice({'first':"First",'last':"Last",'majority':"Majority"}),	"Album Information Authority","first",															"Whether to trust the first album information that is sent with a track or update every time a different album is sent"),
			"invalid_artists":(tp.Set(tp.String()),								"Invalid Artists",				["[Unknown Artist]","Unknown Artist","Spotify"],											"Artists that should be discarded immediately"),
			"remove_from_title":(tp.Set(tp.String()),							"Remove from Title",			["(Original Mix)","(Radio Edit)","(Album Version)","(Explicit Version)","(Bonus Track)"],	"Phrases that should be removed from song titles"),
			"title_strip_feat":(tp.Boolean(),									"Remove Featured Artists from Title",False,																					"Remove '(feat. X)' from song titles once the featured artists are detected, so 'Song (feat. X)' and 'Song' count as one track"),
			"title_merge_remasters":(tp.Boolean(),								"Merge Remasters",				True,																						"Remove remaster tags like '(2011 Remaster)' or ' - Remastered 2009' so remasters count as the original track"),
			"title_merge_edits":(tp.Boolean(),									"Merge Radio and Single Edits",	True,																						"Remove tags like ' - Radio Edit' or '(Single Version)' so edits count as the original track"),
			"title_merge_mono_stereo":(tp.Boolean(),							"Merge Mono and Stereo Versions",True,																						"Remove tags like ' - Mono' or '(2009 Stereo Mix)' so mono and stereo versions count as the original track"),
			"learn_aliases":(tp.Boolean(),										"Learn Aliases from Edits",		True,																						"When you rename or merge an artist, track or album, remember the old name so future scrobbles with it go to the right place"),
			"artist_credit_order":(tp.Boolean(),								"Keep Credited Artist Order",	True,																						"Keep artists in the order they were credited, main artist first. When off, artists are sorted alphabetically"),
			"artist_keep_known":(tp.Boolean(),									"Don't Split Known Artists",	True,																						"Keep an artist name like 'Simon & Garfunkel' whole when it is already a known artist (or the old name of one), instead of splitting it at '&' or '/'"),
			"artist_split_known_lists":(tp.Boolean(),							"Split Comma and x Between Known Artists",True,																			"Split 'A, B' and 'A x B' into separate artists, but only when every part is already a known artist (so 'Tyler, The Creator' stays whole)"),
			"delimiters_feat":(tp.Set(tp.String()),								"Featuring Delimiters",			["ft.","ft","feat.","feat","featuring"],													"Delimiters used for extra artists, even when in the title field"),
			"delimiters_feat_title":(tp.Set(tp.String()),						"Title-only Featuring Delimiters",["with"],																					"Delimiters for extra artists that only count in brackets in the title, like (with X). Case-sensitive, so (With Me) stays part of the title"),
			"delimiters_informal":(tp.Set(tp.String()),							"Informal Delimiters",			["vs.","vs","&"],																			"Delimiters in informal artist strings with spaces expected around them"),
			"delimiters_formal":(tp.Set(tp.String()),							"Formal Delimiters",			[";","/","|","␝","␞","␟"],																	"Delimiters used to tag multiple artists when only one tag field is available"),
			"filters_remix":(tp.Set(tp.String()),								"Remix Filters",				["Remix", "Remix Edit", "Short Mix", "Extended Mix", "Soundtrack Version"],					"Filters used to recognize the remix artists in the title"),
			"parse_remix_artists":(tp.Boolean(),								"Parse Remix Artists",			False),
			"week_offset":(tp.Integer(),										"Week Begin Offset",			0,																							"Start of the week for the purpose of weekly statistics. 0 = Sunday, 6 = Saturday"),
			"timezone":(tp.Integer(),											"UTC Offset",					0),
			"location_timezone":(tp.String(),									"Location Timezone",			None)
		},
		"Web Interface":{
			"default_range_startpage":(tp.Choice({'alltime':'All Time','year':'Year','month':"Month",'week':'Week'}),	"Default Range for Startpage Stats",	"year"),
			"default_step_pulse":(tp.Choice({'year':'Year','month':"Month",'week':'Week','day':'Day'}),						"Default Pulse Step",			"month"),
			"startpage_days":(tp.Integer(),										"Days on the Startpage",		7,						"How many days the start page shows"),
			"wrapped_start":(tp.String(),										"Wrapped Start",				"01-01",				"First day (MM-DD) of each year's Wrapped. Single years can be changed in the admin area under Wrapped"),
			"wrapped_end":(tp.String(),											"Wrapped End",					"11-15",				"Last day (MM-DD) of each year's Wrapped. The new Wrapped shows up the day after"),
			"album_showcase":(tp.Boolean(),										"Display Album Showcase",		True,		"Display a graphical album showcase for artist overview pages instead of a chart list"),
			"display_art_icons":(tp.Boolean(),									"Display Album/Artist Icons",	True),
			"default_album_artist":(tp.String(),								"Default Albumartist",			"Various Artists"),
			"use_album_artwork_for_tracks":(tp.Boolean(),						"Use Album Artwork for tracks",	True),
			"fancy_placeholder_art":(tp.Boolean(),								"Use fancy placeholder artwork",False),
			"discourage_cpu_heavy_stats":(tp.Boolean(),							"Discourage CPU-heavy stats",	False,					"Prevent visitors from mindlessly clicking on CPU-heavy options. Does not actually disable them for malicious actors!"),
			"use_local_images":(tp.Boolean(),									"Use Local Images",				True),
			#"local_image_rotate":(tp.Integer(),									"Local Image Rotate",			3600),
			"time_format":(tp.String(),											"Time Format",					"%d. %b %Y %I:%M %p")
		}
	},
	configfile=settingsfile,
	save_endpoint="/apis/mlj_1/settings",
	env_prefix="MALOJA_",
	extra_files=["/run/secrets/maloja.yml","/run/secrets/maloja.ini"]

)

if not malojaconfig.readonly:
	malojaconfig["DIRECTORY_CONFIG"] = maloja_dir_config
	# this really doesn't matter because when are we gonna load info about where
	# the settings file is stored from the settings file
	# but oh well

try:
	malojaconfig.render_help(pthj(maloja_dir_config,"settings.md"),
		top_text='''If you wish to adjust settings in the settings.ini file, do so while the server
	is not running in order to avoid data being overwritten.

	Technically, each setting can be set via environment variable or the settings
	file - simply add the prefix `MALOJA_` for environment variables. It is recommended
	to use the settings file where possible and not configure each aspect of your
	server via environment variables!

	You also can specify additional settings in the files`/run/secrets/maloja.yml` or
	`/run/secrets/maloja.ini`, as well as their values directly in files of the respective
	name in `/run/secrets/` (e.g. `/run/secrets/lastfm_api_key`).''')
except PermissionError as e:
	pass


### STEP 3 - now check the other directories


if not malojaconfig.readonly:
	for datatype in ("state","cache","logs"):
		# if the setting is specified in the file or via a user environment variable, we accept it (we'll check later if it's usable)
		if malojaconfig[directory_info[datatype]['setting']] or malojaconfig['DATA_DIRECTORY']:
			pass
		# otherwise, find a good one
		else:
			malojaconfig[directory_info[datatype]['setting']] = find_good_folder(datatype)







### STEP 4 - this is where all the guessing about previous installation ends
###          we have our definite settings and are now just generating the real
###          folder names for everything


if malojaconfig['DATA_DIRECTORY'] is None:
	dir_settings = {
		"config":malojaconfig['DIRECTORY_CONFIG'],
		"state":malojaconfig['DIRECTORY_STATE'],
		"cache":malojaconfig['DIRECTORY_CACHE'],
		"logs":malojaconfig['DIRECTORY_LOGS'],
	}
else:
	dir_settings = {
		"config":malojaconfig['DATA_DIRECTORY'],
		"state":malojaconfig['DATA_DIRECTORY'],
		"cache":pthj(malojaconfig['DATA_DIRECTORY'],"cache"),
		"logs":pthj(malojaconfig['DATA_DIRECTORY'],"logs"),
	}

data_directories = {
	"auth":pthj(dir_settings['state'],"auth"),
	"backups":pthj(dir_settings['state'],"backups"),
	"images":pthj(dir_settings['state'],"images"),
	"import":pthj(dir_settings['state'],"import"),
	"scrobbles":pthj(dir_settings['state']),
	"rules":pthj(dir_settings['config'],"rules"),
	"clients":pthj(dir_settings['config']),
	"settings":pthj(dir_settings['config']),
	"css":pthj(dir_settings['config'],"custom_css"),

	"config":dir_settings['config'],
	"state":dir_settings['state'],
	"logs":dir_settings['logs'],
	"cache":dir_settings['cache'],
}

for identifier,path in data_directories.items():
	if path is None:
		continue

	if malojaconfig.readonly and (path == dir_settings['config'] or path.startswith(dir_settings['config']+'/')):
		continue

	try:
		os.makedirs(path,exist_ok=True)
		if not is_dir_usable(path): raise PermissionError(f"Directory {path} is not usable!")
	except PermissionError:
		# special case: cache does not contain info that can't be refetched, so no need to require user intervention
		# just move to the next one
		if identifier in ['cache']:
			print("Cannot use",path,"for cache, finding new folder...")
			data_directories['cache'] = dir_settings['cache'] = malojaconfig['DIRECTORY_CACHE'] = find_good_folder('cache')
		else:
			print(f"Directory for {identifier} ({path}) is not writeable.")
			print("Please change permissions or settings!")
			print("Make sure Maloja has write and execute access to this directory.")
			raise

class DataDirs:
	def __init__(self, dirs):
		self.dirs = dirs

	def __getitem__(self, key):
		return lambda *x, k=key: pthj(self.dirs[k], *x)

data_dir = DataDirs(data_directories)

### DOREAH OBJECTS

auth = doreah.auth.AuthManager(singleuser=True,cookieprefix='maloja',stylesheets=("/maloja.css",),dbfile=data_dir['auth']("auth.sqlite"))

# browsers send the session cookie with requests that other sites' pages make, too.
# so a change only counts as the admin's when it comes from maloja's own pages:
# Sec-Fetch-Site says where a request comes from, Origin is the fallback for older browsers and plain http,
# and requests without either (scripts, curl) aren't made by another site's page.
# a proxy that rewrites Host makes Origin look foreign, but another site's page can't send json with
# the cookie: that needs a CORS preflight, and the api never allows credentials
_check_session = auth.check_request

def _check_session_from_own_pages(request):
	if request.method not in ("GET","HEAD","OPTIONS"):
		fetch_site = request.get_header("Sec-Fetch-Site")
		if fetch_site is not None:
			if fetch_site not in ("same-origin","none"):
				return False
		else:
			from urllib.parse import urlparse
			origin = request.get_header("Origin")
			is_json = request.content_type.split(";")[0].strip() == "application/json"
			if origin is not None and urlparse(origin).netloc != request.urlparts.netloc and not is_json:
				return False
	return _check_session(request)

auth.check_request = _check_session_from_own_pages

#logger = doreah.logging.Logger(logfolder=data_dir['logs']() if malojaconfig["LOGGING"] else None)
#log = logger.log

# this is not how its supposed to be done, but lets ease the transition
doreah.logging.defaultlogger.logfolder = data_dir['logs']() if malojaconfig["LOGGING"] else None


try:
	custom_css_files = [f for f in os.listdir(data_dir['css']()) if f.lower().endswith('.css')]
except FileNotFoundError:
	custom_css_files = []

from ..database.sqldb import set_maloja_info
set_maloja_info({'last_run_version':VERSION})

# what the fuck did i just write
# this spaghetti file is proudly sponsored by the rice crackers i'm eating at the
# moment as well as some cute chinese girl whose asmr i'm listening to in the
# background. and now to bed!
