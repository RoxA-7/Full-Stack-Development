import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { LibraryApi } from './library-api';
import { Account, Session, sessionInterceptor } from './session';

const path = '/api/v1/library';
const listener: Account = { id: 'alice', username: 'listener', role: 'user', created_at: '' };
const empty = { favorites: [], track_lists: [] };

describe('private library transport and state', () => {
  beforeEach(() => {
    sessionStorage.removeItem('side-a.session');
    TestBed.configureTestingModule({ providers: [provideHttpClient(withInterceptors([sessionInterceptor])), provideHttpClientTesting()] });
  });
  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
    sessionStorage.removeItem('side-a.session');
  });

  it('does not fetch for a guest and clears the previous account snapshot on session changes', () => {
    const api = TestBed.inject(LibraryApi);
    const session = TestBed.inject(Session);
    const http = TestBed.inject(HttpTestingController);
    TestBed.tick();
    http.expectNone(path);
    session.accept('alice-token', listener);
    TestBed.tick();
    const first = http.expectOne({ method: 'GET', url: path });
    expect(first.request.headers.get('Authorization')).toBe('Bearer alice-token');
    first.flush({ data: { ...empty, track_lists: [{ id: 'private', name: 'Private', tracks: [] }] } });
    expect(api.state()?.kind).toBe('ready');
    session.clear();
    expect(api.state()).toBeUndefined();
    session.accept('bob-token', { ...listener, id: 'bob' });
    expect(api.state()).toBeUndefined();
    TestBed.tick();
    const second = http.expectOne({ method: 'GET', url: path });
    expect(second.request.headers.get('Authorization')).toBe('Bearer bob-token');
    second.flush({ data: empty });
    expect(api.state()).toMatchObject({ kind: 'ready', result: empty });
  });

  it('uses edition-qualified PUT/DELETE and refreshes only after successful mutations', () => {
    const api = TestBed.inject(LibraryApi);
    const session = TestBed.inject(Session);
    const http = TestBed.inject(HttpTestingController);
    session.accept('token', listener);
    TestBed.tick();
    http.expectOne(path).flush({ data: empty });
    api.setTrack('list-id', 'release-id', 'track-id', true).subscribe();
    const item = `${path}/track-lists/list-id/tracks/release-id/track-id`;
    const add = http.expectOne({ method: 'PUT', url: item });
    expect(add.request.body).toBeNull();
    expect(add.request.headers.get('Authorization')).toBe('Bearer token');
    http.expectNone(path);
    add.flush(null, { status: 204, statusText: 'No Content' });
    http.expectOne(path).flush({ data: empty });
    api.setFavorite('release-id', false).subscribe({ error: () => undefined });
    http.expectOne({ method: 'DELETE', url: `${path}/favorites/release-id` }).flush(null, { status: 500, statusText: 'Server error' });
    http.expectNone(path);
  });
});
