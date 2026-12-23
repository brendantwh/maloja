# Scrobbling

Scrobbling can be done with the native API, see [below](#submitting-a-scrobble).
In order to scrobble from a wide selection of clients, you can also use Maloja's standard-compliant APIs with the following settings:

GNU FM | &nbsp;
------ | ---------
Gnukebox URL | Your Maloja URL followed by `/apis/audioscrobbler`
Username | Doesn't matter
Password | Any of your API keys

ListenBrainz | &nbsp;
------ | ---------
API URL | Your Maloja URL followed by `/apis/listenbrainz`
Username | Doesn't matter
Auth Token | Any of your API keys

Audioscrobbler v1.2 | &nbsp;
------ | ---------
Server URL | Your Maloja URL followed by `/apis/audioscrobbler_legacy`
Username | Doesn't matter
Password | Any of your API keys

| :warning:    | Note that these are the base URLs - some scrobblers ask you for the full endpoint instead. |
|---------------|:------------------------|

## Scrobbling Guideline

Maloja makes no assumptions about scrobbling behaviour. The clients should decide when and whether a play is scrobbled - the server will accept it as long as it contains all necessary data. However, a general guideline is:

* As soon as a track has been played for 50% of its length or 4 minutes, it should be counted as a scrobble
* That scrobble should be submitted when the play has ended in order to know its duration
* If the total play duration is enough to count as a scrobble, but not longer than the total track length + enough for a second scrobble, it should be submitted as a scrobble with the according duration
* If the duration exceeds this value, the first scrobble should be submitted as a scrobble with the duration of the full track length, while the second scrobble is queued up following the above suggestions in regards to remaining time


<table>
  <tr><td>:memo: Example </td><tr>
  <tr><td>

The user starts playing '(Fine Layers of) Slaysenflite', which is exactly 3:00 minutes long.
* If the user ends the play after 1:22, no scrobble is submitted
* If the user ends the play after 2:06, a scrobble with `"duration":126` is submitted
* If the user jumps back several times and ends the play after 3:57, a scrobble with `"duration":237` is submitted
* If the user jumps back several times and ends the play after 4:49, two scrobbles with `"duration":180` and `"duration":109` are submitted
    
  </td></tr>
<table>


# API version 2

The native API for apps, widgets and services is at `/apis/mlj_2`. Every endpoint, parameter and field is in the OpenAPI document at `/apis/mlj_2/openapi.json`. This section is the overview.

## Responses

Every response is JSON.

- **Success:** `{"data": …}`. A list also has `"pagination"`.
- **Error:** a 4xx or 5xx status and `{"error": {"type": …, "message": …, "details": …}}`. The `message` can be shown to people. `details` depends on the type.

| Status | `type` | When |
| --- | --- | --- |
| 400 | `invalid_parameter` | A parameter is missing, has a bad value, or isn't one the endpoint takes, so a typo or a v1 name like `perpage` doesn't go unnoticed. `details` names it: `{"parameter": "per_page", "value": "abc"}`. |
| 401 | `auth_required`, `invalid_key` | The request needs a key, or its key is unknown. |
| 403 | `forbidden` | The key's scope doesn't allow this. |
| 404 | `not_found` | The entity or endpoint doesn't exist. `details.entity` is what the request named: `{"type": "artist", "id": 12}` or `{"type": "track", "title": …, "artists": […]}`. |
| 405 | `method_not_allowed` | The endpoint exists, but not for this method. |
| 409 | `ambiguous_entity`, `duplicate_timestamp`, `exists` | A title matches several entities (`details.candidates` lists them), a different scrobble has the timestamp, or the entity already exists. For the last two, `details.existing` is that scrobble or entity, with its `id`. |
| 503 | `not_ready` | The database is being upgraded. `Retry-After` says when to try again. |

Like v1, new fields can be added at any time. Don't rely on a field being absent.

## Keys and access

- **Send a key** as `Authorization: Bearer <key>`. `?key=<key>` works too, for widgets that can't set headers, but it ends up in server and proxy logs.
- **Keys** are made on the API Keys admin page. Each has a scope:
  - `scrobble` (the default): it can submit scrobbles.
  - `full`: it can also edit, merge and delete in the library.
- **Reads** of listening data are public, unless the `api_reads_require_key` setting is on. Then any key opens them. The website stays public either way.
- **The admin's browser session** counts as full access, for changes made from Maloja's own pages. A change another site's page makes is answered as if no one were logged in.
- `GET /auth/check` tells an app whether its key works and what it may do.
- **Other websites** can call the API from the browser: every response allows any origin (CORS), and preflight requests are answered.

## The server

`GET /info` gives the server's name and version, and the time zone day, week, month and year ranges are counted in. It also says whether reads need a key.

## Lists, time ranges and filters

- **Pages:** lists take `page` (from 1) and `per_page` (50 by default, at most 500). `pagination` has the `total`, `total_pages`, and `next` and `prev` links. Follow `next` rather than counting pages: for `/scrobbles`, newest first, it has an `until`, so scrobbles that arrive meanwhile don't shift the pages. The links leave out a `?key=`, so add it again.
- **Time ranges:** either
  - `in`, `from` and `to`, as on the website: `2024`, `2024/06` or `2024-06`, `2024-06-01`, `2024/W23`, `today`, `thisweek`, `thismonth`, `thisyear`, `alltime`, a weekday or a month name; or
  - `since` and `until` in unix seconds, exact to the second and both included.
- **Syncing:** `since` goes by when something was played, not by when the server got it. A phone that was offline sends its scrobbles late, with older times. So ask again from some days before your last sync, and skip the `id`s you have.
- **Filters** narrow a list to one artist, track or album, by id or by name:

  | By id | By name |
  | --- | --- |
  | `artist_id=12` | `artist=Hana Seo` (add `associated=true` to count the artists credited as them) |
  | `track_id=33` | `title=Undertow&artist=Marrow&artist=Tide`, the artists in any order |
  | `album_id=7` | `album=Salt Year&artist=Marrow&artist=Tide` |

  A title alone is enough when only one track or album has it. When several do, the answer is a 409 `ambiguous_entity` listing them.

## Scrobbles

| Request | Does |
| --- | --- |
| `GET /scrobbles` | Scrobbles, newest first (`order=asc` for oldest first), with filters and a time range |
| `GET /scrobbles/{id}` | One scrobble. Its id is its time in unix seconds. |
| `POST /scrobbles` | Submit a scrobble (any key) |
| `DELETE /scrobbles/{id}` | Delete it (full access) |
| `POST /scrobbles/{id}/reparse` | Run it through the current rules again (full access) |

A scrobble to submit:

```json
{
  "artists": ["Marrow", "Tide"],
  "title": "Undertow",
  "album": "Salt Year",
  "time": 1717243200,
  "duration": 196,
  "length": 200
}
```

- `artists` and `title` are needed. `time` is now if left out. It's in seconds, and more than a day in the future is a 400.
- `album_artists` is the track artists if left out; `[]` means various artists.
- `"fix": false` skips the server's cleanup rules.
- An unknown field is a 400, so a typo like `artist` doesn't go unnoticed.
- The answer is 201 with `{"created": true, "scrobble": …}`. When the scrobble was already there, it's 200 with `"created": false`, so a client can stop resending it. That only works if the client sent the `time`: without one, every request is a new scrobble. Apps that queue or retry should always send it.
- A different track at the same second is a 409 `duplicate_timestamp`. Sending it again gives the same answer, so move it by a second or drop it.

Each scrobble comes with its track, and each track, album and artist has an `id`, an `image_url` and the `url` of its page on the website.

## Images

`image_url` and `url` are relative to the server's root (`https://maloja.example.com/image?artist_id=12`), not to `/apis/mlj_2`. Images never need a key.

- `image_url` is `null` when the server knows there's no image. Show your own placeholder.
- An image is looked up the first time someone asks for it, so an `image_url` can still turn out to have none. While the server is looking, it answers 202 with an empty body and `Retry-After`. If it finds nothing, it redirects to an SVG placeholder, and `image_url` is `null` from then on.
- Otherwise it redirects to the image. That can be on another site, if the `proxy_images` setting is off.
- By default a track shows its album's image (the `use_album_artwork_for_tracks` setting), also when it has one of its own.

## Artists, tracks and albums

| Request | Does |
| --- | --- |
| `GET /artists`, `/tracks`, `/albums` | All of them, by name. `/tracks` and `/albums` take an artist filter; `/tracks` counts scrobbles in a time range. |
| `GET /artists/{id}`, `/tracks/{id}`, `/albums/{id}` | One of them, with its all-time `stats`: scrobbles, rank, certification, medals (the years at No. 1, 2 and 3) and weeks at No. 1 |
| `GET /artists/lookup?artist=…` | The same, by name |
| `GET /tracks/lookup?title=…&artist=…` | The same, by title and artists in any order, or the title alone when it's unique |
| `GET /albums/lookup?album=…&artist=…` | The same for albums |
| `GET /artists/{id}/tracks` | The artist's tracks as a chart for a time range |
| `GET /artists/{id}/albums` | The artist's own albums, and the albums they appear on |
| `GET /albums/{id}/tracks` | The album's tracks as a chart for a time range |

An artist also has `associated` (the artists credited as them) and `credited_as` (who their scrobbles count for, if anyone). An album's `artists` is `[]` for various artists.

## Charts and stats

| Request | Does |
| --- | --- |
| `GET /charts/artists`, `/charts/tracks`, `/charts/albums` | The chart of a time range. Each entry has its `rank`, `scrobbles` and entity. Track charts take an artist or album filter, album charts an artist filter. |
| `GET /top/artists`, `/top/tracks`, `/top/albums` | The No. 1 of each step, all of them when they tie |
| `GET /pulse` | Scrobbles in each step, optionally of an artist, track or album |
| `GET /performance` | The rank of an artist, track or album in each step |
| `GET /summary` | A time range in short: scrobbles, the No. 1 artist, track and album, and the latest scrobble. With an artist, track or album filter, everything is counted among its scrobbles, and a No. 1 the filter can't narrow is `null`: the top artist with any filter, the top album with a track or album, the top track with a track. |
| `GET /wrapped`, `/wrapped/{year}` | A year of listening, as on the Wrapped page |
| `GET /search?q=…` | Artists, tracks and albums by name, best matches first (`type` narrows it, `limit` is 10 by default) |

Steps split a time range (`in`, `from`, `to`): `step` is `day`, `week`, `month` (the default) or `year`, `step_size` makes each step several units long, `trail` counts several steps together and `cumulative=true` counts everything up to each step. Steps are whole days, weeks, months or years: a range of one day in monthly steps gives that whole month. The last step of several units is cut short where the range ends, so the steps always cover the whole range. A request can have at most 1000 steps, about 2 years and 8 months of days; more is a 400. Artist charts count the artists credited as an artist into them; `separate=true` counts everyone on their own.

## Changing the library

These need a key with full access, or the admin's browser session. Each answers with the entity as it is afterwards. As with scrobbles, an unknown field in the body is a 400.

| Request | Body | Does |
| --- | --- | --- |
| `PATCH /artists/{id}` | `{"name": …}` | Rename. 409 `exists` when another artist has the name: merge them instead. |
| `PATCH /tracks/{id}`, `/albums/{id}` | `{"title": …}` | Rename |
| `POST /artists/{id}/merge`, `/tracks/{id}/merge`, `/albums/{id}/merge` | `{"source_ids": [3, 4]}` | Merge the sources into the one in the path |
| `POST` or `DELETE /tracks/{id}/artists/{artist_id}` | | Add an artist to a track, or take them off. A track keeps at least one artist: taking off the last is a 400. |
| `POST` or `DELETE /albums/{id}/artists/{artist_id}` | | The same for albums. An album can lose its last artist, which makes it an album by various artists. |
| `PUT /tracks/{id}/album` | `{"album_id": 7}` or `{"album_id": null}` | Put a track on an album, or take it off its album |
| `PUT /artists/{id}/image`, `/tracks/{id}/image`, `/albums/{id}/image` | `{"b64": "data:image/png;base64,…"}` | Set the image: a JPEG, PNG or GIF, whose type matches the data URL's. The answer is `{"image_url": …}`. |

Adding an artist who's already there, or taking off one who isn't, changes nothing and answers 200. A change of artists can make a track or album the same as another one; they're merged, and the answer is the one that's left, with its id. Renames and merges teach Maloja the old names (the `learn_aliases` setting), so later scrobbles with them go to the right place.

# API version 1 (frozen)

Version 1 gets bug fixes only. New apps should use [version 2](#api-version-2).

The native Maloja API is reachable at `/apis/mlj_1`. Endpoints are listed on `/api_explorer`.

All endpoints return JSON data. POST request can be made with query string or form data arguments, but this is discouraged - JSON should be used whenever possible.

No application should ever rely on the non-existence of fields in the JSON data - i.e., additional fields can be added at any time without this being considered a breaking change. Existing fields should usually not be removed or changed, but it is always a good idea to add basic handling for missing fields.
  
## Submitting a Scrobble

The POST endpoint `/newscrobble` is used to submit new scrobbles. These use a flat JSON structure with the following fields:
  
| Key | Type | Description |
| --- | --- | --- |
| `artists` | List(String) | Track artists |
| `title` | String | Track title |
| `album` | String | Name of the album (Optional) |
| `albumartists` | List(String) | Album artists (Optional) |
| `duration` | Integer | How long the song was listened to in seconds (Optional) |
| `length` | Integer | Actual length of the full song in seconds (Optional) |
| `time` | Integer | Timestamp of the listen if it was not at the time of submitting (Optional) |
| `nofix` | Boolean | Skip server-side metadata fixing (Optional) |

## Reading Data

The read endpoints (`scrobbles`, `numscrobbles`, `pulse`, `performance`, `charts/…`, `top/…`, `…info`, `summary`, `tracks`, `albums`) take the same keys. Each endpoint uses the filters that make sense for it and ignores the others; `/api_explorer` lists what each one takes.

### Filters

| Key | Description |
| --- | --- |
| `artist` | An artist. Together with `title` or `albumtitle`, it also names that track's or album's artists, in any order. Can be given several times. |
| `title`, `trackartist` | A track by its title and artists. `trackartist` can be given several times, and wins over `artist`. |
| `albumtitle`, `albumartist` | An album by its title and artists. `albumartist` can be given several times, and wins over `artist`. |
| `associated` | With an artist: also count the artists credited as them |

- A title alone is enough when only one track or album has it. When several do, the answer is a 409 `ambiguous_entity`, and `value` lists them.
- An artist, track or album that doesn't exist is a 404 `entity_does_not_exist`.

### Time Ranges

| Key | Description |
| --- | --- |
| `in` (or `within`, `during`) | A period |
| `from` (or `since`, `start`), `to` (or `until`, `end`) | The start and end of a range |
| `step`, `stepn`, `trail`, `cumulative` | For `pulse`, `performance` and `top/…`: steps of `day`, `week`, `month` or `year` (`month-3` is three months), up to 1000 units long, each counting `trail` steps (up to 1000) or everything before it |

A time is `2024`, `2024/06` or `2024-06`, `2024/06/01` or `2024-06-01`, `2024/W23`, `today`, `thisweek`, `thismonth`, `thisyear`, `alltime`, a weekday or a month name. In a JSON body a year can be a number.

### Pages and Flags

- `page` and `perpage` split a list into pages. Without them, the whole list comes back. `max` is the first page with that many entries.
- `reverse`, `associated` and `separate` take `yes`, `no`, `true`, `false`, `1` or `0`.

### Errors

- A value that isn't valid is a 400 `invalid_parameter`, and `value` names it: `{"parameter": "perpage", "value": "abc"}`.
- While the database is being upgraded, reads are a 503 `server_not_ready`.

## General Structure

The API is not fully consistent in order to ensure backwards-compatibility. Refer to the individual endpoints.  
Generally, most endpoints follow this structure:

| Key | Type | Description |
| --- | --- | --- |
| `status` | String | Status of the request. Can be `success`, `ok`, `error`, `failure`, `no_operation` |
| `error` | Mapping | Details about the error if one occured. |
| `warnings` | List | Any warnings that did not result in failure, but should be noted. Field is omitted if there are no warnings! |
| `desc` | String | Human-readable feedback. This can be shown directly to the user if desired. |
| `list` | List | List of returned [entities](#entity-structure) |

  
Both errors and warnings have the following structure:

| Key | Type | Description |
| --- | --- | --- |
| `type` | String | Name of the error or warning type |
| `value` | varies | Specific data for this error or warning instance |
| `desc` | String | Human-readable error or warning description. This can be shown directly to the user if desired. |


## Entity Structure

Whenever a list of entities is returned, they have the following fields:

### Scrobble

| Key | Type | Description |
| --- | --- | --- |
| `time` | Integer | Timestamp of the Scrobble in UTC |
| `track` | Mapping | The [track](#track) being scrobbled |
| `duration` | Integer | How long the track was played for in seconds |
| `origin` | String | Client that submitted the scrobble, or import source |


<table>
  <tr><td>:memo: Example </td><tr>
  <tr><td>
   
```json
{
  "time": 1650684324,
  "track": {
    "artists": ["Jennie Kim","HyunA","LE","SunMi"],
    "title": "Wow Thing",
    "length":200
  },
  "duration": 196,
  "origin": "client:navidrome_desktop"
}
```
    
  </tr></td>
</table>
  


### Track

| Key | Type | Description |
| --- | --- | --- |
| `artists` | List | The [artists](#artist) credited with the track |
| `title` | String | The title of the track |
| `length` | Integer | The full length of the track in seconds |

<table>
  <tr><td>:memo: Example </td><tr>
  <tr><td>
   
```json
{
  "artists": ["Blackpink","Chou Tzuyu"],
  "title": "MORE",
  "length": 171
}
```
    
  </tr></td>
</table>



### Artist

Artists are just represented as raw Strings.

**Example**

<table>
  <tr><td>:memo: Example </td><tr>
  <tr><td>
   
```json
"Red Velvet"
```
    
  </tr></td>
</table>
