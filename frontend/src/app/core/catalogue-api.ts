import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable, catchError, forkJoin, map, of } from 'rxjs';
import { CatalogueQuery } from './catalogue-query';

/** Server-calculated paging information for the current query. */
export interface Pagination {
  /** One-based page requested. */
  page: number;
  /** Maximum items returned per page. */
  per_page: number;
  /** Number of records across matching pages. */
  total: number;
  /** Number of matching pages, zero when empty. */
  total_pages: number;
  /** Whether a subsequent page is available. */
  has_next: boolean;
  /** Whether the server found a prior matching page. */
  has_previous: boolean;
}

/** Shared success body shape for single and collection responses. */
export interface Envelope<T> {
  /** Resource payload. */
  data: T;
}

/** Collection payload and its server-side paging metadata. */
export interface Page<T> extends Envelope<T[]> {
  /** Paging metadata for the current collection. */
  pagination: Pagination;
}

/** Catalogue counts, not sales or popularity measurements. Genres can overlap. */
export interface MarketGenres {
  data: { genre: string; release_count: number }[];
  meta: { scope: { matched_releases: number } };
}

/** A release edition, not a canonical album. Source metadata may be missing. */
export interface Release {
  /** Identifier used in Side A routes. */
  id: string;
  /** Discogs source reference; absent for local records. */
  discogs_release_id: number | null;
  /** Display title when supplied by the source. */
  title: string | null;
  /** Ordered artist credits with optional source IDs. */
  artists: { name: string; discogs_artist_id?: number | null }[];
  /** Searchable release year. */
  year: number | null;
  /** Source date, which may have partial precision. */
  released: string | null;
  /** Country label recorded for this edition. */
  country: string | null;
  /** Pack quantities and distinguishing vinyl format notes. */
  formats: { name: string; quantity?: number | null; descriptions?: string[]; text?: string | null }[];
  /** Genre labels on the edition. */
  genres: string[];
  /** More granular style labels on the edition. */
  styles: string[];
  /** Labels and their catalogue numbers. */
  labels: { name: string; catalogue_number?: string | null }[];
  /** Count of tracks, independently paged. */
  track_count: number;
}

/** A track within one release edition. */
export interface Track {
  /** Track identifier scoped by the release route. */
  id: string;
  /** Track display title. */
  title: string | null;
  /** Format-specific position, such as A1. */
  position: string | null;
  /** Numeric sequence independent of the position label. */
  order: number;
  /** Display-ready duration. */
  duration: string | null;
  /** Editable duration in seconds. */
  duration_seconds: number | null;
  /** Total child comments, including demonstration data. */
  comment_count: number;
}

export interface TrackProfile {
  track_count: number;
  timed_tracks: number;
  total_seconds: number | null;
  sides: { side: string; track_count: number }[];
  unassigned_tracks: number;
}

/** An edition returned by the metadata similarity operation. */
export interface SimilarRelease extends Release {
  /** Server-calculated weighted label overlap. */
  score: number;
  /** Shared labels displayed to explain the score. */
  reasons: { genres: string[]; styles: string[] };
}

/** Render ordered credits without inventing missing artist names. */
export function artistText(release: Release): string {
  return release.artists?.map(artist => artist.name).filter(Boolean).join(', ') || 'Artist not listed';
}

/** Keep recoverable API failures separate from a valid empty response. */
export function requestMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse) {
    if (error.status === 0 || error.status >= 500) return 'The service is unavailable. Please try again.';
    if (error.status === 401 && error.error?.error?.code !== 'INVALID_CREDENTIALS') return 'Your session is no longer active. Sign in and try again.';
    if (error.status === 404) return 'This record could not be found. It may have been removed.';
    const message = error.error?.error?.message;
    if (typeof message === 'string') return message;
  }
  return 'The request could not be completed. Please try again.';
}

/** Editorial selectors, not placeholders: matching titles and years come from the catalogue. */
const CRATE_FEATURED_EDITION = '490c5702e5f64e2ba502e5fa'; // Blondie · Heart Of Glass · UK · 1979
const CRATE_PICKS = [
  { title: 'Discovery', artist: 'Daft Punk', year: 2001 },
  { title: 'My Baby Just Cares For Me', artist: 'Nina Simone', year: 1987 },
  { title: "Let's Dance", artist: 'David Bowie', year: 1983 },
  { title: 'Songs In The Key Of Life', artist: 'Stevie Wonder', year: 1976 },
] as const;

function editionKey(value: string | null | undefined): string {
  return (value ?? '').normalize('NFKC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('en-US');
}

export interface ArchiveCountScope { year?: number; style?: string; genre?: string; }

/** The sole transport layer for the public catalogue and related releases. */
@Injectable({ providedIn: 'root' })
export class CatalogueApi {
  private readonly http = inject(HttpClient);
  private readonly base = '/api/v1/releases';

  /** Request one catalogue page using normalized URL-derived filters. */
  list(query: CatalogueQuery): Observable<Page<Release>> {
    let params = new HttpParams({ fromObject: {
      page: query.page, per_page: 12, sort: query.sort, direction: query.direction,
    } });
    for (const key of ['q', 'genre', 'style', 'country', 'year_min', 'year_max'] as const) {
      if (query[key]) params = params.set(key, query[key]);
    }
    return this.http.get<Page<Release>>(this.base, { params });
  }

  /** Read the exact catalogue count from its pagination metadata without fetching the full result set. */
  countEditions(scope: ArchiveCountScope): Observable<number> {
    return this.http.get<Page<Release>>(this.base, { params: { per_page: 1, sort: 'id', ...scope } })
      .pipe(map(({ pagination }) => pagination.total));
  }

  /** Keep the editorial crate independent of the search; missing picks do not hide the others. */
  crate(): Observable<Release[]> {
    const primary = this.release(CRATE_FEATURED_EDITION).pipe(map(({ data }) => data), catchError(() => of(null)));
    const others = CRATE_PICKS.map(pick => this.http.get<Page<Release>>(this.base, {
      params: { ...pick, page: 1, per_page: 1, sort: 'id' },
    }).pipe(map(({ data }) => data[0] ?? null), catchError(() => of(null))));
    return forkJoin([primary, ...others]).pipe(map(items => items.filter((item): item is Release => item !== null)));
  }

  /** Load one edition's metadata without expanding its nested resources. */
  release(id: string): Observable<Envelope<Release>> {
    return this.http.get<Envelope<Release>>(this.releaseUrl(id));
  }

  /** Load one track page for the selected edition. */
  tracks(id: string, page: number): Observable<Page<Track>> {
    return this.http.get<Page<Track>>(`${this.releaseUrl(id)}/tracks`, { params: { page, per_page: 10 } });
  }

  /** One whole-edition summary, independent of the current track page. */
  trackProfile(id: string): Observable<TrackProfile> {
    return this.http.get<Envelope<TrackProfile>>(`${this.releaseUrl(id)}/track-profile`).pipe(map(reply => reply.data));
  }

  /** Fetch the highest-ranked alternatives and their shared labels. */
  similar(id: string): Observable<Page<SimilarRelease>> {
    return this.http.get<Page<SimilarRelease>>(`${this.releaseUrl(id)}/similar`, { params: { per_page: 24 } });
  }

  /** A bounded lead-artist search, excluding the current title and duplicate records. */
  sameArtist(edition: Release): Observable<Release[]> {
    const artist = edition.artists[0]?.name.trim();
    if (!artist || artist.length > 120) return of([]);
    const lead = editionKey(artist);
    return this.http.get<Page<Release>>(this.base, {
      params: { artist, per_page: 16, sort: 'year', direction: 'desc' },
    }).pipe(map(({ data }) => {
      const seenTitles = new Set([editionKey(edition.title)]);
      const seenSources = new Set([edition.discogs_release_id || edition.id]);
      return data.filter(candidate => {
        const title = editionKey(candidate.title);
        const source = candidate.discogs_release_id || candidate.id;
        if (!title || candidate.id === edition.id || seenTitles.has(title) || seenSources.has(source)
            || editionKey(candidate.artists[0]?.name) !== lead) return false;
        seenTitles.add(title);
        seenSources.add(source);
        return true;
      }).slice(0, 2);
    }));
  }

  /** Verify exact title/lead-artist matches from one bounded candidate page; no year filter for reissues. */
  otherPressings(edition: Release): Observable<Release[]> {
    const title = edition.title?.trim();
    const artist = edition.artists[0]?.name.trim();
    if (!title || !artist || title.length > 120 || artist.length > 120) return of([]);
    return this.http.get<Page<Release>>(this.base, {
      params: { title, artist, per_page: 16, sort: 'year', direction: 'asc' },
    }).pipe(map(({ data }) => {
      const seen = new Set([edition.discogs_release_id || edition.id]);
      return data.filter(candidate => {
        const source = candidate.discogs_release_id || candidate.id;
        if (candidate.id === edition.id || seen.has(source) || editionKey(candidate.title) !== editionKey(title)
            || editionKey(candidate.artists[0]?.name) !== editionKey(artist)) return false;
        seen.add(source);
        return true;
      }).slice(0, 2);
    }));
  }

  /** Read the three most represented genre labels in this exact release-market filter. */
  marketGenres(country: string): Observable<MarketGenres> {
    return this.http.get<MarketGenres>('/api/v1/stats/genres', {
      params: { country, per_page: 3, sort: 'release_count', direction: 'desc' },
    });
  }

  private releaseUrl(id: string): string {
    return `${this.base}/${encodeURIComponent(id)}`;
  }
}
