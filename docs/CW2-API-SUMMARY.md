# Side A — CW2 API endpoint summary

Angular uses the existing CW1 catalogue and authentication API plus a CW2 library extension under `/api/v1`. `R` is the release ID, `T` the track ID, `C` the comment ID, and `L` the private list ID. The relative base is proxied to Flask in local development.

| Method and path (after `/api/v1`) | Screen / purpose | Inputs and access |
| --- | --- | --- |
| `GET /releases` | Catalogue, editorial crate, lead-artist recommendations, archive context and References comparisons | Public; catalogue uses `q`, `genre`, `style`, `country`, `year_min`, `year_max`, `sort`, `direction`, `page`, `per_page`; four crate picks use `title`, `artist`, `year`, `sort=id`, `per_page=1`; the default UK Heart Of Glass edition uses its exact ID via `GET /releases/{R}`; recommendations request up to 16 `artist` candidates, verifying the lead credit and keeping up to two distinct titles; Archive context uses `per_page=1` and exact filters `year`, `style` or `genre` and reads `pagination.total`; References requests one 16-item candidate page by `title` and `artist`, verifying exact title/lead artist before displaying up to two other editions |
| `GET /stats/genres` | Homepage Market and edition sidebar: local edition count and up to three top genres for the exact edition market | Public; `country` (exact source label), `per_page=3`, `sort=release_count`, `direction=desc`; totals describe the local catalogue only and genres can overlap |
| `GET /releases/{R}` | Edition detail, discussion context, editor load | Public; release ID in path |
| `GET /releases/{R}/tracks` | Release detail track list | Public; `page`, `per_page` |
| `GET /releases/{R}/track-profile` | Edition At a glance | Public; no query arguments. Projects positions and durations only, summarizes all tracks. Returns a total duration only with complete positive durations, counts explicit side positions such as `A1` and reports unassigned tracks. |
| `GET /releases/{R}/similar` | Related editions and reasons | Public; `per_page=24` provides a bounded candidate pool; the sidebar deduplicates and shows at most ten recommendations including same-artist releases |
| `GET /releases/{R}/tracks/{T}` | Discussion heading and track editor | Public; release and track IDs |
| `GET /releases/{R}/tracks/{T}/comments` | Paginated discussion | Public; `page`, `per_page`, `is_demo=false` by default in UI; omitted to include demonstration data |
| `POST /releases/{R}/tracks/{T}/comments` | Create a comment | Any signed-in user; JSON `{text}` |
| `PATCH /releases/{R}/tracks/{T}/comments/{C}` | Edit a comment | Owner or administrator; JSON `{text}` |
| `DELETE /releases/{R}/tracks/{T}/comments/{C}` | Delete a comment | Owner or administrator; no body |
| `POST /auth/register` | Create ordinary account | Public; JSON `{username,password}` |
| `POST /auth/login` | Sign in | Public; JSON `{username,password}`; returns Bearer token and server account |
| `GET /auth/me` | Verify session on browser reload | Bearer token; returns current account |
| `POST /auth/logout` | Sign out and revoke token | Bearer token; no request body |
| `POST /releases` | Add release | Administrator; metadata JSON |
| `PUT /releases/{R}` | Replace editable release metadata | Administrator; exact nine-key JSON body, preserves source and child resources |
| `DELETE /releases/{R}` | Delete release with its tracks/comments | Administrator; no body |
| `POST /releases/{R}/tracks` | Add a track | Administrator; JSON with `title`, `position`, `duration_seconds` and optional `order` |
| `PATCH /releases/{R}/tracks/{T}` | Update track | Administrator; same writable track fields |
| `DELETE /releases/{R}/tracks/{T}` | Delete track and child comments | Administrator; no body |

## Private favorites and track lists (CW2 Flask extension)

| Method and path (after `/api/v1`) | Purpose | Body / success |
| --- | --- | --- |
| `GET /library` | Get the current account's saved editions and track lists | No body; `200` with `data.favorites` and `data.track_lists` |
| `PUT /library/favorites/{R}` | Save a release edition | No body; `204`; idempotent |
| `DELETE /library/favorites/{R}` | Unsave an edition | No body; `204`; idempotent |
| `POST /library/track-lists` | Create a private track list | `{name}` (1–80 characters); `201` with the new list |
| `PATCH /library/track-lists/{L}` | Rename a list | `{name}`; `204` |
| `DELETE /library/track-lists/{L}` | Delete a list without changing catalogue tracks | No body; `204` |
| `PUT /library/track-lists/{L}/tracks/{R}/{T}` | Add a track from the specified edition | No body; `204`; idempotent |
| `DELETE /library/track-lists/{L}/tracks/{R}/{T}` | Remove a track reference | No body; `204` |

All library endpoints require a Bearer token and are scoped to the current account (including administrators). Private responses use `Cache-Control: no-store`; a foreign or missing list returns `404`. A library supports up to 250 favorites, 25 lists, and 100 tracks per list (`409` when full). If an edition or track is deleted from the public catalogue, its saved reference is marked unavailable and can still be removed.

Protected calls send `Authorization: Bearer <access token>`; JSON requests use `Content-Type: application/json`. The nine PUT fields are `title`, `artists`, `year`, `released`, `country`, `formats`, `genres`, `styles`, and `labels`. The client does not send IDs, source, tracks or comments in the PUT body. The Discogs source hyperlink is navigation, and Bootstrap is a bundled UI library. `/health` is used by local setup and the browser test harness only, not the Angular application.

## Optional Discogs artwork endpoints (CW2 Flask extension)

| Method and path (after `/api/v1`) | Purpose |
| --- | --- |
| `GET /artwork/status` | Returns whether the Flask process has artwork credentials; does not reveal them. |
| `GET /releases/{R}/artwork` | Uses the catalogue edition's stored Discogs ID to request a primary artwork URL and original release link, or returns `data: null`. No image bytes are stored. |

Flask contacts `https://api.discogs.com/releases/{discogs_id}` only when `DISCOGS_TOKEN` is configured locally. The service limits concurrency and requests per minute and briefly caches only response URL metadata in memory. Images load directly from `i.discogs.com` and link back to the original page; the token is never sent to Angular. The optional integration is independent of Discogs and subject to its [API Terms of Use](https://support.discogs.com/hc/en-us/articles/360009334593-API-Terms-of-Use).

## Third-party APIs (new in CW2)

| Provider and endpoint | Screen / purpose | Request details |
| --- | --- | --- |
| [Wikipedia Action API](https://www.mediawiki.org/wiki/API:Main_page) — `GET https://en.wikipedia.org/w/api.php` | Catalogue reading links, homepage Links and the edition References pane | Anonymous `action=query`, `inprop=url`, fixed reading titles or one artist name, `format=json`, `formatversion=2`, `origin=*`, and `Api-User-Agent`; artist lookup adds `prop=info\|pageprops`. The explicit References dialog submits editable title/artist text using `generator=search`, `gsrsearch`, `gsrnamespace=0` and `gsrlimit=5`. Both exclude disambiguation pages. |
| [Apple iTunes Search API](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/Searching.html) — `GET https://itunes.apple.com/search` | Right rail: digital album links for featured releases and the opt-in References pane | Public `term` from featured or Discogs-sourced edition metadata only, `media=music`, `entity=album`, `limit=8`, `country=US`; ignores artwork and previews |
| [OpenFreeMap](https://openfreemap.org/) — `GET https://tiles.openfreemap.org/styles/positron` or `/styles/liberty` and declared resources | Country/continent market overview and embedded shop-finder city map | MapLibre loads the style, vector tiles, sprites and glyphs. The city map centres on the explicitly chosen city and overlays returned shop markers. Attribution is visible beside the map. |
| [Flagpedia / FlagCDN](https://flagpedia.net/download/api) — `GET https://flagcdn.com/{code}.svg` | Small flags in the Market pane | Allowlisted two-letter asset codes; no key or referring page. Hong Kong, Macau and Taiwan use the `cn` asset as a display rule only; the original labels and filters are unchanged. Composite and historical labels have no flag. |
| [Open-Meteo Geocoding API](https://open-meteo.com/en/docs/geocoding-api) — `GET https://geocoding-api.open-meteo.com/v1/search` | Optional worldwide city search in Find record shops | Sends only the submitted city term (`name`, `count=8`, `language=en`, `format=json`), without a market filter. Region and country disambiguate same-name results. Coordinates and a local time zone are required. |
| [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API) — `GET https://overpass-api.de/api/interpreter`, with `https://overpass.private.coffee/api/interpreter` as backup | Find named recorded-music shops | Bounded search within 8 km of the selected city; `shop=music`, prioritizing `music=vinyl`. The two London cities have separate, sourced fallbacks. Map and shop listings load independently. No stock guarantees. |
| [Open-Meteo Forecast API](https://open-meteo.com/en/docs) — `GET https://api.open-meteo.com/v1/forecast` | Current weather on demand for individual shops | Each opened shop uses its public coordinates, with `timezone=auto` and `current=temperature_2m,weather_code,apparent_temperature,precipitation,wind_speed_10m`. Independent weather panels coexist; no request is made for a shop the user does not open. |
| [Frankfurter](https://frankfurter.dev/) — `GET https://api.frankfurter.dev/v2/rates` | Convert a manually entered amount | Sends only `base` and `quotes` currency codes. Angular multiplies the amount by the rate and shows its date; no transaction or fees. |

External calls run in the browser over HTTPS; Wikipedia and iTunes have six-second timeouts, weather and city searches have 7.5-second timeouts, and the map has a twelve-second loading fallback. None receives the CW1 bearer token, an account identifier or typed catalogue search text; Wikipedia receives only the query explicitly submitted in its own dialog. References also links to the original Discogs page without calling the Discogs API. Wikipedia links are for background reading, not proof of artist identity or a specific pressing. An Apple album page need not describe the physical pressing, and the Discogs market is not a manufacture location. Unavailable external responses do not affect the CW1 catalogue. Pressing locations are separate curated records keyed by exact Discogs release ID, with a linked source (currently *Bitches Brew*, Discogs #37006). FlagCDN does not provide pressing information. Other entries display “Not documented”.
