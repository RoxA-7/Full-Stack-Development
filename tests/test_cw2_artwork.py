import importlib
import json
from types import SimpleNamespace

from vinyl_api import create_app

artwork = importlib.import_module('vinyl_api.artwork')
RID = '7bc50506c5be278f10b368db'


def test_disabled_artwork_requires_no_database_or_token_in_response():
    client = create_app({'DISCOGS_TOKEN': None}, db=object()).test_client()
    assert client.get('/api/v1/artwork/status').json == {'data': {'enabled': False}}
    response = client.get(f'/api/v1/releases/{RID}/artwork')
    assert response.json == {'data': None}
    assert response.headers['Cache-Control'] == 'no-store'


def test_enabled_uses_catalogue_source_id_not_a_client_parameter(monkeypatch):
    calls = []
    monkeypatch.setattr(artwork, '_fetch', lambda source_id, token: calls.append((source_id, token)) or None)
    db = SimpleNamespace(releases=SimpleNamespace(find_one=lambda *_: {'discogs_release_id': 37006}))
    client = create_app({'DISCOGS_TOKEN': 'FakeTestToken'}, db=db).test_client()
    url = f'/api/v1/releases/{RID}/artwork'
    assert client.get(url + '?source_id=1').status_code == 400
    assert client.get(url).json == {'data': None}
    assert client.get(url).status_code == 200
    assert calls == [(37006, 'FakeTestToken')]


def test_only_primary_trusted_image_is_returned(monkeypatch):
    payload = {'id': 37006, 'images': [
        {'type': 'secondary', 'uri': 'https://i.discogs.com/secondary.jpg'},
        {'type': 'primary', 'uri': 'https://example.com/invalid.jpg'},
        {'type': 'primary', 'uri': 'https://i.discogs.com/edition.jpg', 'uri150': 'https://i.discogs.com/thumb.jpg'},
    ]}

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *exc): return None
        def read(self, size): return json.dumps(payload).encode()

    def fetch(request, timeout):
        assert request.full_url == 'https://api.discogs.com/releases/37006'
        assert request.get_header('Authorization') == 'Discogs token=FakeTestToken'
        return Reply()

    monkeypatch.setattr(artwork, 'build_opener', lambda *_: SimpleNamespace(open=fetch))
    assert artwork._fetch(37006, 'FakeTestToken') == {
        'image_url': 'https://i.discogs.com/edition.jpg', 'thumbnail_url': 'https://i.discogs.com/thumb.jpg',
        'source_url': 'https://www.discogs.com/release/37006',
    }
