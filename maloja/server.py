# technical
import os
from threading import Thread
from importlib import resources
import time
from PIL import Image, ImageOps


# server stuff
from bottle import Bottle, static_file, request, response, FormsDict, redirect, BaseRequest, abort
import waitress
from jinja2.exceptions import TemplateNotFound

# doreah toolkit
from doreah.logging import log

# rest of the project
from . import database
from .database.jinjaview import JinjaDBConnection
from .images import image_request
from .malojauri import uri_to_internal, remove_identical, InvalidParameter
from .pkg_global.conf import malojaconfig, data_dir, auth
from .pkg_global import conf
from .jinjaenv.context import jinja_environment
from .apis import init_apis, apikeystore
from .web.compression import GzipMiddleware


from .dev.profiler import profile


######
### TECHNICAL SETTINGS
#####

PORT = malojaconfig["PORT"]
HOST = malojaconfig["HOST"]
THREADS = 16
BaseRequest.MEMFILE_MAX = 15 * 1024 * 1024

#STATICFOLDER = importlib.resources.path(__name__,"web/static")

webserver = Bottle()




######
### ERRORS
#####


@webserver.error(400)
@webserver.error(403)
@webserver.error(404)
@webserver.error(405)
@webserver.error(408)
@webserver.error(500)
@webserver.error(503)
@webserver.error(505)
def customerror(error):
	error_code = error.status_code
	error_desc = error.status
	traceback = error.traceback
	body = error.body or ""
	traceback = traceback.strip() if traceback is not None else "No Traceback"
	adminmode = request.cookies.get("adminmode") == "true" and auth.check_request(request)

	template = jinja_environment.get_template('error.jinja')
	return template.render(
		error_code=error_code,
		error_desc=error_desc,
		traceback=traceback,
		error_full_desc=body,
		adminmode=adminmode,
		request=request,
	)










######
### REGISTERING ENDPOINTS
#####

aliases = {
	"admin": "admin_overview",
	"manual": "admin_manual",
	"setup": "admin_setup",
	"issues": "admin_duplicates"
}


### API

conf.auth.authapi.mount(server=webserver)
init_apis(webserver)

# redirects for backwards compatibility
@webserver.get("/api/s/<pth:path>")
@webserver.post("/api/s/<pth:path>")
def deprecated_api_s(pth):
	redirect("/apis/" + pth + "?" + request.query_string,308)

@webserver.get("/api/<pth:path>")
@webserver.post("/api/<pth:path>")
def deprecated_api(pth):
	redirect("/apis/mlj_1/" + pth + "?" + request.query_string,308)




### STATIC

# apps on other sites get image urls from the api, and may read the images, not just show them
def open_to_other_sites(response):
	response.set_header('Access-Control-Allow-Origin','*')
	return response

@webserver.route("/image")
def dynamic_image():
	open_to_other_sites(response)
	keys = FormsDict.decode(request.query)
	result = image_request(**{k:int(keys[k]) for k in keys})

	if result['type'] == 'noimage' and result['value'] == 'wait':
		# still being worked on
		response.status = 202
		response.set_header('Retry-After',15)
		response.set_header('Cache-Control','no-store')
		return
	if result['type'] in ('url','localurl'):
		# every cover on a page goes through here, so let browsers remember the target for a while
		# (a newly uploaded image can take up to this long to show without a reload)
		response.set_header('Cache-Control','public, max-age=3600')
		redirect(result['value'],307)

THUMBNAIL_SIZE = 300

def make_thumbnail(source,target):
	with Image.open(source) as img:
		img = ImageOps.exif_transpose(img) # phone photos store their rotation separately
		img.thumbnail((THUMBNAIL_SIZE,THUMBNAIL_SIZE)) # keeps the aspect ratio, never enlarges
		if img.mode not in ("RGB","RGBA"):
			img = img.convert("RGBA" if "transparency" in img.info or img.mode in ("LA","PA") else "RGB")
		# write to a temporary name first so a half-written file is never served
		tmp = target + ".tmp"
		img.save(tmp,"WEBP",quality=85)
		os.replace(tmp,target)

@webserver.route("/images/<pth:re:.*\\.jpeg>")
@webserver.route("/images/<pth:re:.*\\.jpg>")
@webserver.route("/images/<pth:re:.*\\.png>")
@webserver.route("/images/<pth:re:.*\\.gif>")
def static_image(pth):

	ext = pth.split(".")[-1].lower()
	original_mimetype = {"jpg":"image/jpeg","jpeg":"image/jpeg","png":"image/png","gif":"image/gif"}[ext]
	# thumbnails are always saved as webp, regardless of the original format
	thumbnail_mimetype = "image/webp"

	small_pth = pth + "-small"
	if os.path.exists(data_dir['images'](small_pth)):
		resp = static_file(small_pth,root=data_dir['images'](),mimetype=thumbnail_mimetype)
	else:
		try:
			make_thumbnail(data_dir['images'](pth),data_dir['images'](small_pth))
			resp = static_file(small_pth,root=data_dir['images'](),mimetype=thumbnail_mimetype)
		except Exception:
			resp = static_file(pth,root=data_dir['images'](),mimetype=original_mimetype)

	resp.set_header("Cache-Control", "public, max-age=86400")
	return open_to_other_sites(resp)

def image_mimetype(path):
	# cached files have no extension, so read the type from the file itself
	try:
		with Image.open(path) as img:
			return Image.MIME.get(img.format, "application/octet-stream")
	except (OSError, ValueError):
		return "application/octet-stream"

@webserver.route("/cacheimages/<uuid>")
def static_proxied_image(uuid):
	mimetype = image_mimetype(os.path.join(data_dir['cache']('images'),uuid))
	resp = static_file(uuid,root=data_dir['cache']('images'),mimetype=mimetype)
	if resp.status_code in (200, 304):
		# file names are random and never reused, so the content behind a url never changes
		resp.set_header("Cache-Control", "public, max-age=31536000, immutable")
	return open_to_other_sites(resp)

# the login page in maloja's own shell; doreah also shows it in place of any admin page to a visitor
def login_page():
	template = jinja_environment.get_template('login.jinja')
	return template.render(adminmode=False, request=request)
auth.get_login_page = login_page

@webserver.route("/login")
def login():
	return auth.get_login_page()

# templates add ?v=<fingerprint of all static files> to asset urls, so those urls change
# whenever a file changes and can be cached for good
def set_static_cache_header(response):
	versioned = request.query.get("v") and not malojaconfig["DEV_MODE"]
	if versioned and response.status_code in (200, 304):
		response.set_header("Cache-Control", "public, max-age=31536000, immutable")
	elif malojaconfig["DEV_MODE"]:
		# the fingerprint is taken at startup, so in dev mode browsers check every file again to see edits
		response.set_header("Cache-Control", "no-cache")
	else:
		response.set_header("Cache-Control", "public, max-age=3600")
	return response

# old
@webserver.route("/<name>.<ext>")
@webserver.route("/media/<name>.<ext>")
def static(name,ext):
	assert ext in ["txt","ico","jpeg","jpg","png","less","js","ttf","css"]
	staticfolder = resources.files('maloja') / 'web' / 'static'
	response = static_file(ext + "/" + name + "." + ext,root=staticfolder)
	return set_static_cache_header(response)

# new, direct reference
@webserver.route("/static/<path:path>")
def static(path):
	staticfolder = resources.files('maloja') / 'web' / 'static'
	response = static_file(path,root=staticfolder)
	if path.startswith("svg/placeholder_"): open_to_other_sites(response)
	return set_static_cache_header(response)

# static files not supplied by the package
@webserver.get("/static_custom/<category>/<path:path>")
def static_custom(category,path):
	rootpath = {
		'css':data_dir['css']()
	}
	response = static_file(path,root=rootpath[category])
	response.set_header("Cache-Control", "public, max-age=3600")
	return response


### DYNAMIC

@profile
def jinja_page(name):
	if name in aliases: redirect(aliases[name])
	keys = remove_identical(FormsDict.decode(request.query))

	adminmode = request.cookies.get("adminmode") == "true" and auth.check_request(request)

	with JinjaDBConnection() as conn:

		loc_context = {
			"dbc":conn,
			"adminmode":adminmode,
			"apikey":request.cookies.get("apikey") if adminmode else None,
			"apikeys":apikeystore,
			"_urikeys":keys, #temporary!
			"request":request,
		}
		try:
			loc_context["filterkeys"], loc_context["limitkeys"], loc_context["delimitkeys"], loc_context["amountkeys"], loc_context["specialkeys"] = uri_to_internal(keys)
		except InvalidParameter as e:
			abort(400,str(e))
		try:
			template = jinja_environment.get_template(name + '.jinja')
			res = template.render(**loc_context)
		except TemplateNotFound:
			abort(404,f"Not found: '{name}'")
		#except (ValueError, IndexError):
		#	abort(404,"This Artist or Track does not exist")

	if malojaconfig["DEV_MODE"]: jinja_environment.cache.clear()

	return res

@webserver.route("/<name:re:admin.*>")
@auth.authenticated_function()
def jinja_page_private(name):
	return jinja_page(name)

@webserver.route("/<name>")
def jinja_page_public(name):
	return jinja_page(name)

@webserver.route("")
@webserver.route("/")
def mainpage():
	return jinja_page("start")


# Shortlinks

@webserver.get("/artist/<artist>")
def redirect_artist(artist):
	redirect("/artist?artist=" + artist)
@webserver.get("/track/<artists:path>/<title>")
def redirect_track(artists,title):
	redirect("/track?title=" + title + "&" + "&".join("artist=" + artist for artist in artists.split("/")))




######
### RUNNING THE SERVER
#####


# warning interception
import logging

class WaitressLogHandler():
	def __init__(self):
		self.lastwarned = 0
		self.barrier = 5
		self.level = 20
		self.filters = []
	def handle(self,record):
		if record.name == 'waitress.queue':
			now = time.time()
			depth = record.args[0]

			if depth > self.barrier:
				log(f"Waitress Task Queue Depth at {depth}")
				self.lastwarned = now
				self.barrier = max(depth,self.barrier+5)
			elif now - self.lastwarned > 5:
				self.barrier = max(5,self.barrier-5)
		else:
			log(f"Waitress: {record.msg % record.args}")
logging.getLogger().addHandler(WaitressLogHandler())


def release_login_session(app):
	# doreah keeps one login database session per thread and never gives its connection back,
	# so once there are more server threads than pooled connections, a request waits 30 s and fails
	def wrapper(environ, start_response):
		try:
			return app(environ, start_response)
		finally:
			auth.ScopedSession.remove()
	return wrapper


def run_server():
	conf.AUX_MODE = False

	log("Starting up Maloja server...")

	## start database
	Thread(target=database.start_db).start()



	try:
		#run(webserver, host=HOST, port=MAIN_PORT, server='waitress')
		listen = f"{HOST}:{PORT}"
		log(f"Listening on {listen}")
		waitress.serve(release_login_session(GzipMiddleware(webserver)), listen=listen, threads=THREADS)
	except OSError:
		log("Error. Is another Maloja process already running?")
		raise
