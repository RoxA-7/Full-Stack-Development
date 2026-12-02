import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ExternalMusicApi, ExternalMusicLink } from './external-music-api';

let api: ExternalMusicApi;
let http: HttpTestingController;
beforeEach(() => {
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  api = TestBed.inject(ExternalMusicApi);
  http = TestBed.inject(HttpTestingController);
});
afterEach(() => http.verify());

it('accepts only Wikipedia article URLs and uses anonymous CORS', () => {
  let articles: ExternalMusicLink[] = [];
  api.reading$.subscribe(value => { articles = value; });
  const request = http.expectOne(r => r.url === 'https://en.wikipedia.org/w/api.php');
  expect(request.request.params.get('origin')).toBe('*');
  expect(request.request.headers.get('Api-User-Agent')).toContain('SideAVinylArchive');
  request.flush({ query: { pages: [
    { title: 'LP record', fullurl: 'https://en.wikipedia.org/wiki/LP_record' },
    { title: 'Extended play', fullurl: 'https://example.com/wiki/Extended_play' },
    { title: 'Missing', missing: true },
  ] } });
  expect(articles.map(article => article.title)).toEqual(['Phonograph record', 'LP record', 'Single (music)', 'Phonograph', 'Extended play', 'Record Store Day']);
  expect(articles[1].url).toBe('https://en.wikipedia.org/wiki/LP_record');
  expect(articles[4].url).toBe('https://en.wikipedia.org/wiki/Extended_play');
});

it('finds an exact Apple album after ignoring variants and invalid links, then reuses the result', () => {
  const results: (ExternalMusicLink | null)[] = [];
  api.appleAlbum('Miles Davis', 'Bitches Brew').subscribe(album => results.push(album));
  const request = http.expectOne(r => r.url === 'https://itunes.apple.com/search');
  expect(request.request.params.get('term')).toBe('Miles Davis Bitches Brew');
  expect(request.request.params.get('limit')).toBe('8');
  request.flush({ results: [
    { artistName: 'Miles Davis', collectionName: 'Bitches Brew Live', collectionViewUrl: 'https://music.apple.com/us/album/live/1' },
    { artistName: 'Miles Davis', collectionName: 'Bitches Brew', collectionViewUrl: 'https://music.apple.com.example.com/us/album/bitches-brew/1' },
    { artistName: 'Miles Davis', collectionName: 'Bitches Brew', collectionViewUrl: 'https://music.apple.com/us/album/bitches-brew/2' },
  ] });
  api.appleAlbum('miles davis', 'bitches brew').subscribe(album => results.push(album));
  http.expectNone(r => r.url === 'https://itunes.apple.com/search');
  const link = { title: 'Bitches Brew', url: 'https://music.apple.com/us/album/bitches-brew/2' };
  expect(results).toEqual([link, link]);
});

it('looks up a single same-name Wikipedia page and caches the verified result', () => {
  const matches: (ExternalMusicLink | null)[] = [];
  api.wikipediaArtist('Miles Davis').subscribe(match => matches.push(match));
  const request = http.expectOne(r => r.url === 'https://en.wikipedia.org/w/api.php');
  expect(request.request.params.get('titles')).toBe('Miles Davis');
  expect(request.request.params.get('ppprop')).toBe('disambiguation');
  request.flush({ query: { pages: [{ title: 'Miles Davis', fullurl: 'https://en.wikipedia.org/wiki/Miles_Davis' }] } });
  api.wikipediaArtist('miles davis').subscribe(match => matches.push(match));
  http.expectNone(r => r.url === 'https://en.wikipedia.org/w/api.php');
  expect(matches).toEqual(Array(2).fill({ title: 'Miles Davis', url: 'https://en.wikipedia.org/wiki/Miles_Davis' }));
});

it('excludes a disambiguation page or invalid multi-title artist lookup', () => {
  const matches: (ExternalMusicLink | null)[] = [];
  api.wikipediaArtist('Discovery').subscribe(match => matches.push(match));
  http.expectOne(r => r.url === 'https://en.wikipedia.org/w/api.php').flush({ query: { pages: [
    { title: 'Discovery', fullurl: 'https://en.wikipedia.org/wiki/Discovery', pageprops: { disambiguation: '' } },
  ] } });
  api.wikipediaArtist('Miles Davis|Daft Punk').subscribe(match => matches.push(match));
  http.expectNone(r => r.url === 'https://en.wikipedia.org/w/api.php');
  expect(matches).toEqual([null, null]);
});

it('ranks article search results and excludes disambiguation and off-site links', () => {
  let articles: ExternalMusicLink[] = [];
  api.searchWikipedia('  Discovery   Daft Punk  ').subscribe(value => { articles = value; });
  const request = http.expectOne(r => r.url === 'https://en.wikipedia.org/w/api.php');
  expect(request.request.params.get('gsrsearch')).toBe('Discovery Daft Punk');
  expect(request.request.params.get('gsrlimit')).toBe('5');
  expect(request.request.params.get('gsrnamespace')).toBe('0');
  expect(request.request.headers.has('Authorization')).toBe(false);
  request.flush({ query: { pages: [
    { title: 'Daft Punk discography', index: 3, fullurl: 'https://en.wikipedia.org/wiki/Daft_Punk_discography' },
    { title: 'Discovery', index: 2, fullurl: 'https://en.wikipedia.org/wiki/Discovery', pageprops: { disambiguation: '' } },
    { title: 'Discovery (Daft Punk album)', index: 1, fullurl: 'https://en.wikipedia.org/wiki/Discovery_(Daft_Punk_album)' },
    { title: 'Off-site', index: 4, fullurl: 'https://example.com/wiki/Discography' },
  ] } });
  expect(articles.map(item => item.title)).toEqual(['Discovery (Daft Punk album)', 'Daft Punk discography']);
  api.searchWikipedia('   ').subscribe(value => expect(value).toEqual([]));
  http.expectNone(r => r.url === 'https://en.wikipedia.org/w/api.php');
});

it('does not display a different artist or title as a match', () => {
  const results: (ExternalMusicLink | null)[] = [];
  api.appleAlbum('Daft Punk', 'Discovery').subscribe(album => results.push(album));
  http.expectOne(r => r.url === 'https://itunes.apple.com/search').flush({ results: [
    { artistName: 'Cover Artist', collectionName: 'Discovery', collectionViewUrl: 'https://music.apple.com/us/album/discovery/2' },
  ] });
  expect(results).toEqual([null]);
});
