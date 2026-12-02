"""Optional Discogs artwork lookup. Never persists images or exposes the service token."""
import json
import re
from collections import OrderedDict, deque
from threading import BoundedSemaphore, Lock
from time import monotonic
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import Blueprint, current_app, jsonify

from .common import database, object_id, query_arguments

artwork = Blueprint('artwork', __name__, url_prefix='/api/v1')


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward authorization to a redirected destination.
        return None


def _image_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if (url.scheme == 'https' and url.netloc == 'i.discogs.com' and url.path.startswith('/')):
        return value
    return None


def _fetch(release_id, token):
    req = Request(f'https://api.discogs.com/releases/{release_id}', headers={
        'Authorization': f'Discogs token={token}', 'Accept': 'application/json',
        'User-Agent': 'SideAVinylArchive/1.0 (COM661 coursework)',
    })
    with build_opener(_NoRedirect()).open(req, timeout=4) as response:
        payload = response.read(2_000_001)
    if len(payload) > 2_000_000:
        return None
    edition = json.loads(payload)
    if not isinstance(edition, dict) or edition.get('id') != release_id:
        return None
    for image in edition.get('images') or []:
        if not isinstance(image, dict) or image.get('type') != 'primary':
            continue
        full = _image_url(image.get('uri'))
        thumb = _image_url(image.get('uri150'))
        if full or thumb:
            return {'image_url': full or thumb, 'thumbnail_url': thumb or full,
                    'source_url': f'https://www.discogs.com/release/{release_id}'}
    return None


class DiscogsArtwork:
    """Bound concurrency and upstream calls; keep only short-lived URL metadata in memory."""

    def __init__(self, token):
        self.token = token.strip() if isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9]+', token.strip()) else None
        self.cache = OrderedDict()
        self.starts = deque()
        self.slots = BoundedSemaphore(2)
        self.lock = Lock()
        self.cooldown_until = 0

    def get(self, release_id):
        if not self.token:
            return None
        with self.lock:
            now = monotonic()
            cached = self.cache.get(release_id)
            if cached and now - cached[0] < 120:
                return cached[1]
            while self.starts and now - self.starts[0] >= 60:
                self.starts.popleft()
            if now < self.cooldown_until or len(self.starts) >= 45 or not self.slots.acquire(blocking=False):
                return None
            self.starts.append(now)
        try:
            try:
                result = _fetch(release_id, self.token)
            except (URLError, OSError, ValueError) as error:
                if getattr(error, 'code', None) == 429:
                    with self.lock:
                        self.cooldown_until = monotonic() + 60
                return None
            with self.lock:
                self.cache[release_id] = (monotonic(), result)
                self.cache.move_to_end(release_id)
                if len(self.cache) > 128:
                    self.cache.popitem(last=False)
            return result
        finally:
            self.slots.release()


@artwork.get('/artwork/status')
def artwork_status():
    query_arguments(set())
    return jsonify({'data': {'enabled': bool(current_app.extensions['discogs_artwork'].token)}})


@artwork.get('/releases/<release_id>/artwork')
def release_artwork(release_id):
    query_arguments(set())
    rid = object_id(release_id, 'release_id')
    client = current_app.extensions['discogs_artwork']
    if not client.token:
        return jsonify({'data': None})
    release = database().releases.find_one({'_id': rid}, {'discogs_release_id': 1}) or {}
    source_id = release.get('discogs_release_id')
    result = client.get(source_id) if type(source_id) is int and 0 < source_id <= 9_999_999_999 else None
    return jsonify({'data': result})
