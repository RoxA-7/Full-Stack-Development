import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { CatalogueApi, Page, Release } from './catalogue-api';
import { DEFAULT_QUERY } from './catalogue-query';
import { remote } from './remote-state';

describe('CatalogueApi', () => {
  let api: CatalogueApi;
  let http: HttpTestingController;
  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
    api = TestBed.inject(CatalogueApi);
  });
  afterEach(() => http.verify());

  it('sends one server-page request with encoded search and omits empty filters', () => {
    const result: Page<Release> = { data: [], pagination: { page: 2, per_page: 12, total: 14, total_pages: 2, has_next: false, has_previous: true } };
    const received: Page<Release>[] = [];
    api.list({ ...DEFAULT_QUERY, q: 'A & B', genre: 'Jazz', page: 2 }).subscribe(page => received.push(page));
    const req = http.expectOne(r => r.url === '/api/v1/releases' && r.method === 'GET');
    expect(req.request.params.get('q')).toBe('A & B');
    expect(req.request.urlWithParams).toContain('q=A%20%26%20B');
    expect(req.request.params.get('genre')).toBe('Jazz');
    expect(req.request.params.get('country')).toBeNull();
    expect(req.request.params.get('page')).toBe('2');
    req.flush(result);
    expect(received).toEqual([result]);
  });

  it('fetches bounded editorial picks and keeps the available edition if other picks are missing or fail', () => {
    const available = { id: 'sample', title: 'Discovery' };
    let result: Release[] | undefined;
    api.crate().subscribe(picks => { result = picks; });
    const requests = http.match(req => req.url === '/api/v1/releases' && req.method === 'GET');
    expect(requests.map(req => req.request.params.get('title'))).toEqual([
      'Discovery', 'My Baby Just Cares For Me', "Let's Dance", 'Songs In The Key Of Life',
    ]);
    expect(requests.every(req => req.request.params.get('per_page') === '1' && req.request.params.has('year') && req.request.params.has('artist'))).toBe(true);
    const featured = { id: '490c5702e5f64e2ba502e5fa', title: 'Heart Of Glass', country: 'UK' };
    const fifth = { id: 'stevie', title: 'Songs In The Key Of Life' };
    requests[3].flush({ data: [fifth] });
    requests[2].flush({ data: [] });
    requests[0].flush({ data: [available] });
    requests[1].flush({}, { status: 503, statusText: 'Unavailable' });
    http.expectOne(`/api/v1/releases/${featured.id}`).flush({ data: featured });
    expect(result).toEqual([featured, available, fifth]);
  });

  it('finds at most two other pressings without accepting partial matches or the same Discogs record', () => {
    const edition = { id: 'current', title: 'Discovery', artists: [{ name: 'Daft Punk' }], discogs_release_id: 1 } as Release;
    const seen: Release[][] = [];
    api.otherPressings(edition).subscribe(result => seen.push(result));
    const req = http.expectOne(r => r.url === '/api/v1/releases' && r.method === 'GET');
    expect(req.request.params.get('artist')).toBe('Daft Punk');
    expect(req.request.params.get('title')).toBe('Discovery');
    expect(req.request.params.has('year')).toBe(false);
    const candidates = [edition, { ...edition, id: 'same-source' },
      { ...edition, id: 'partial-title', discogs_release_id: 2, title: 'Discovery Live' },
      { ...edition, id: 'different-lead', discogs_release_id: 3, artists: [{ name: 'Various' }, ...edition.artists] },
      { ...edition, id: 'uk', discogs_release_id: 4, title: 'discovery' },
      { ...edition, id: 'uk-copy', discogs_release_id: 4 },
      { ...edition, id: 'jp', discogs_release_id: 5 }, { ...edition, id: 'third', discogs_release_id: 6 }];
    req.flush({ data: candidates });
    expect(seen[0].map(match => match.id)).toEqual(['uk', 'jp']);
  });

  it('recommends different titles from the exact lead artist without repeated pressings', () => {
    const edition = { id: 'current', title: 'Discovery', artists: [{ name: 'Daft Punk' }], discogs_release_id: 1 } as Release;
    let ids: string[] = [];
    api.sameArtist(edition).subscribe(results => { ids = results.map(row => row.id); });
    const req = http.expectOne(r => r.url === '/api/v1/releases' && r.method === 'GET');
    expect(req.request.params.get('artist')).toBe('Daft Punk');
    expect(req.request.params.get('per_page')).toBe('16');
    expect(req.request.params.has('title')).toBe(false);
    req.flush({ data: [edition,
      { ...edition, id: 'same-title', title: ' DISCOVERY ', discogs_release_id: 2 },
      { ...edition, id: 'similar-credit', title: 'Mix', discogs_release_id: 3, artists: [{ name: 'Daft Punk Tribute' }] },
      { ...edition, id: 'first', title: 'Alive', discogs_release_id: 4 },
      { ...edition, id: 'first-copy', title: 'Alive', discogs_release_id: 6 },
      { ...edition, id: 'second', title: 'Human After All', discogs_release_id: 5 },
      { ...edition, id: 'extra', title: 'Homework', discogs_release_id: 7 },
    ] });
    expect(ids).toEqual(['first', 'second']);
  });

  it('profiles an exact market label with three genre rows ordered by archive count', () => {
    const payload = { data: [{ genre: 'Jazz', release_count: 4 }], meta: { scope: { matched_releases: 9 } } };
    const seen: unknown[] = [];
    api.marketGenres('UK & Europe').subscribe(result => seen.push(result));
    const request = http.expectOne(r => r.url === '/api/v1/stats/genres' && r.method === 'GET');
    expect(request.request.params.get('country')).toBe('UK & Europe');
    expect(request.request.urlWithParams).toContain('country=UK%20%26%20Europe');
    expect(request.request.params.get('per_page')).toBe('3');
    expect(request.request.params.get('sort')).toBe('release_count');
    expect(request.request.params.get('direction')).toBe('desc');
    request.flush(payload);
    expect(seen).toEqual([payload]);
  });

  it('requests only the selected track page', () => {
    api.tracks('release-id', 3).subscribe();
    const req = http.expectOne(r => r.url === '/api/v1/releases/release-id/tracks');
    expect(req.request.params.get('page')).toBe('3');
    expect(req.request.params.get('per_page')).toBe('10');
    req.flush({ data: [], pagination: {} });
  });

  it('reads an exact archive edition count, keeping zero distinct from an error', () => {
    const received: number[] = [];
    api.countEditions({ year: 1987, style: 'Acid House' }).subscribe(total => received.push(total));
    const request = http.expectOne(req => req.url === '/api/v1/releases');
    expect(request.request.params.get('per_page')).toBe('1');
    expect(request.request.params.get('year')).toBe('1987');
    expect(request.request.params.get('style')).toBe('Acid House');
    request.flush({ data: [], pagination: { total: 0 } });
    expect(received).toEqual([0]);
  });

  it('reads the whole-release track profile without paging', () => {
    const profile = { track_count: 12, timed_tracks: 10, total_seconds: null,
      sides: [{ side: 'A', track_count: 6 }, { side: 'B', track_count: 5 }], unassigned_tracks: 1 };
    api.trackProfile('release-id').subscribe(result => expect(result).toEqual(profile));
    http.expectOne('/api/v1/releases/release-id/track-profile').flush({ data: profile });
  });

  it('emits an error state for a failed request rather than pretending the collection is empty', () => {
    const states: string[] = [];
    remote(api.release('missing')).subscribe(state => states.push(state.kind));
    http.expectOne('/api/v1/releases/missing').flush({}, { status: 404, statusText: 'Not Found' });
    expect(states).toEqual(['loading', 'error']);
  });
});
