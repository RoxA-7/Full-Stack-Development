import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, map, of, shareReplay, tap, timeout } from 'rxjs';

/** A verified link returned by an external metadata service. */
export interface ExternalMusicLink {
  /** Display title supplied by the provider. */
  title: string;
  /** HTTPS link restricted to the relevant provider. */
  url: string;
}

interface WikiResponse { query?: { pages?: { title: string; index?: number; fullurl?: string; missing?: boolean; pageprops?: { disambiguation?: string } }[] }; }

const WIKI_SEARCH_LIMIT = 160;
const VINYL_READING = ['Phonograph record', 'LP record', 'Single (music)', 'Phonograph', 'Extended play', 'Record Store Day'];
const readingUrl = (title: string) => `https://en.wikipedia.org/wiki/${title.replaceAll(' ', '_')}`;

/** Bound the separate, explicitly submitted Wikipedia search term. */
export function wikipediaSearchTerm(value: string): string {
  return Array.from(value.trim().replace(/\s+/g, ' ')).slice(0, WIKI_SEARCH_LIMIT).join('').trimEnd();
}

/** Identify the client for anonymous Wikimedia requests. */
const WIKI_HEADERS = { 'Api-User-Agent': 'SideAVinylArchive/1.0 (COM661 non-commercial coursework; local demo)' };
interface AppleResponse { results?: { artistName?: string; collectionName?: string; collectionViewUrl?: string }[]; }

/** Compare names without treating remasters, live sets, or tribute albums as exact matches. */
function normalizeTitle(value: string): string {
  return value.normalize('NFKC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('en-US');
}

function providerUrl(value: string | undefined, host: string, pathMatches: (path: string) => boolean): string | undefined {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    if (url.origin === `https://${host}` && !url.username && !url.password && pathMatches(url.pathname)) return url.href;
  } catch { /* Ignore invalid external URLs. */ }
  return undefined;
}

/** Anonymous metadata integrations; catalogue search and account credentials stay first-party. */
@Injectable({ providedIn: 'root' })
export class ExternalMusicApi {
  private readonly http = inject(HttpClient);
  private readonly albums = new Map<string, ExternalMusicLink | null>();
  private readonly artistPages = new Map<string, ExternalMusicLink | null>();

  /** Fetch a small fixed Wikipedia reading list via the anonymous CORS-enabled API. */
  readonly reading$ = this.http.get<WikiResponse>('https://en.wikipedia.org/w/api.php', {
    headers: WIKI_HEADERS,
    params: { action: 'query', prop: 'info', inprop: 'url', titles: VINYL_READING.join('|'), redirects: '1', format: 'json', formatversion: '2', origin: '*' },
  }).pipe(
    timeout(6000),
    catchError(() => of({} as WikiResponse)),
    map(({ query }) => VINYL_READING.map(title => {
      const page = query?.pages?.find(page => !page.missing && page.title === title);
      const url = providerUrl(page?.fullurl, 'en.wikipedia.org', path => path.startsWith('/wiki/')) ?? readingUrl(title);
      return { title, url };
    })),
    shareReplay({ bufferSize: 1, refCount: true }),
  );

  /** Look up a same-name article, skipping missing pages and disambiguation indexes. */
  wikipediaArtist(artist: string): Observable<ExternalMusicLink | null> {
    const name = artist.trim();
    const key = normalizeTitle(name);
    if (!key || name.length > 120 || name.includes('|')) return of(null);
    if (this.artistPages.has(key)) return of(this.artistPages.get(key) ?? null);
    return this.http.get<WikiResponse>('https://en.wikipedia.org/w/api.php', {
      headers: WIKI_HEADERS,
      params: { action: 'query', prop: 'info|pageprops', inprop: 'url', ppprop: 'disambiguation', titles: name,
        redirects: '1', format: 'json', formatversion: '2', origin: '*' },
    }).pipe(timeout(6000), map(({ query }) => {
      for (const page of query?.pages ?? []) {
        if (page.missing || !page.title || normalizeTitle(page.title) !== key || page.pageprops?.disambiguation !== undefined) continue;
        const url = providerUrl(page.fullurl, 'en.wikipedia.org', path => path.startsWith('/wiki/'));
        if (url) return { title: page.title, url };
      }
      return null;
    }), tap(page => this.artistPages.set(key, page)));
  }

  /** Search articles only after explicit submission. Never treat results as pressing metadata. */
  searchWikipedia(value: string): Observable<ExternalMusicLink[]> {
    const term = wikipediaSearchTerm(value);
    if (!term) return of([]);
    return this.http.get<WikiResponse>('https://en.wikipedia.org/w/api.php', {
      headers: WIKI_HEADERS,
      params: { action: 'query', generator: 'search', gsrsearch: term, gsrnamespace: 0, gsrlimit: 5,
        prop: 'info|pageprops', inprop: 'url', ppprop: 'disambiguation', format: 'json', formatversion: '2', origin: '*' },
    }).pipe(timeout(6000), map(({ query }) => [...(query?.pages ?? [])]
      .sort((a, b) => (a.index ?? Infinity) - (b.index ?? Infinity))
      .flatMap(page => {
        if (page.missing || !page.title || page.pageprops?.disambiguation !== undefined) return [];
        const url = providerUrl(page.fullurl, 'en.wikipedia.org', path => path.startsWith('/wiki/'));
        return url ? [{ title: page.title, url }] : [];
      }).slice(0, 5)));
  }

  /** Look up a public release using exact artist/title matches and cache completed lookups. */
  appleAlbum(artist: string, title: string): Observable<ExternalMusicLink | null> {
    const targetArtist = normalizeTitle(artist);
    const targetTitle = normalizeTitle(title);
    const key = JSON.stringify([targetArtist, targetTitle]);
    if (!targetArtist || !targetTitle) return of(null);
    if (this.albums.has(key)) return of(this.albums.get(key) ?? null);
    return this.http.get<AppleResponse>('https://itunes.apple.com/search', {
      params: { term: `${artist} ${title}`, media: 'music', entity: 'album', limit: 8, country: 'US' },
    }).pipe(
      timeout(6000),
      map(({ results }) => {
        for (const album of results ?? []) {
          if (normalizeTitle(album.artistName ?? '') !== targetArtist || normalizeTitle(album.collectionName ?? '') !== targetTitle) continue;
          const url = providerUrl(album.collectionViewUrl, 'music.apple.com', path => /^\/[a-z]{2}\/album\//i.test(path));
          if (url) return { title: album.collectionName!, url };
        }
        return null;
      }),
      tap(album => this.albums.set(key, album)),
    );
  }
}
