#!/bin/zsh
# Saves every route of the dev server as rendered HTML, logged out and in admin mode.
# usage: capture-html.sh <outdir>
set -e
OUT=${1:?outdir}
BASE=http://127.0.0.1:42110
mkdir -p $OUT/public $OUT/admin
TOKEN=$(curl -s -X POST -d 'user=admin&password=redesign-dev' $BASE/auth/authenticate | sed -E 's/.*"token": "([^"]+)".*/\1/')
ADMIN="maloja_sessiontoken=$TOKEN; adminmode=true"

typeset -A ROUTES
ROUTES=(
	start "/"
	artist "/artist?artist=Bruno+Kastell"
	artist_nonlatin "/artist?artist=%EC%9C%A4%EC%8A%AC"
	track "/track?trackartist=Bruno+Kastell&title=Elektro"
	album "/album?albumartist=Hana+Seo&albumtitle=Second+Skin"
	charts_artists "/charts_artists?in=year"
	charts_tracks "/charts_tracks?in=month"
	charts_albums "/charts_albums?in=alltime"
	top_artists "/top_artists"
	top_tracks "/top_tracks"
	top_albums "/top_albums"
	pulse "/pulse"
	performance "/performance?artist=Bruno+Kastell"
	scrobbles "/scrobbles?in=week"
	about "/about"
	wrapped "/wrapped"
	notfound "/this_does_not_exist"
)
typeset -a ADMINPAGES
ADMINPAGES=(overview setup settings apikeys manual albumless rules rulesets aliases duplicates reparse wrapped import)

for name url in ${(kv)ROUTES}; do
	curl -s "$BASE$url" -o $OUT/public/$name.html
	curl -s -H "Cookie: $ADMIN" "$BASE$url" -o $OUT/admin/$name.html
done
for a in $ADMINPAGES; do
	curl -s -H "Cookie: $ADMIN" "$BASE/admin_$a" -o $OUT/admin/admin_$a.html
done
ls $OUT/public $OUT/admin | wc -l
