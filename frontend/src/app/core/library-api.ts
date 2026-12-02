import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { Observable, Subject, map, of, scan, startWith, switchMap, tap } from 'rxjs';
import { Envelope } from './catalogue-api';
import { remote } from './remote-state';
import { requireSession, Session } from './session';

/** A saved edition with current catalogue metadata, or a removable unavailable reference. */
export interface FavoriteEdition {
  release_id: string;
  title: string | null;
  artists: { name: string }[];
  year: number | null;
  country: string | null;
  available: boolean;
}

/** Track identity includes the release edition so that different pressings stay distinct. */
export interface SavedTrack {
  release_id: string;
  track_id: string;
  title: string | null;
  release_title: string | null;
  available: boolean;
}

/** A private, named list in insertion order. */
export interface TrackList { id: string; name: string; tracks: SavedTrack[]; }
/** Owner-scoped library payload. */
export interface LibraryData { favorites: FavoriteEdition[]; track_lists: TrackList[]; }

/** Share one read across the save controls and library page; never show a previous account's data. */
@Injectable({ providedIn: 'root' })
export class LibraryApi {
  private readonly http = inject(HttpClient);
  private readonly session = inject(Session);
  private readonly base = '/api/v1/library';
  private readonly changes = new Subject<void>();
  private readonly snapshot = toSignal(toObservable(this.session.account).pipe(switchMap(account => {
    if (!account) return of(null);
    const token = this.session.token();
    return this.changes.pipe(startWith(undefined), switchMap(() => remote(
      this.http.get<Envelope<LibraryData>>(this.base, this.options()).pipe(map(response => response.data)),
    )), scan((previous, next) => next.kind === 'loading' && previous.kind === 'ready' ? previous : next),
    map(state => ({ token, state })));
  })));

  /** Loading, ready or recoverable failure for the current account only. */
  readonly state = computed(() => {
    const snapshot = this.snapshot();
    return this.session.account() && snapshot?.token === this.session.token() ? snapshot?.state : undefined;
  });

  /** Refresh after a mutation or a failed load. */
  reload(): void { this.changes.next(); }

  setFavorite(id: string, saved: boolean): Observable<void> {
    const url = `${this.base}/favorites/${encodeURIComponent(id)}`;
    return this.changed(saved ? this.http.put<void>(url, null, this.options()) : this.http.delete<void>(url, this.options()));
  }

  createList(name: string): Observable<Envelope<TrackList>> {
    return this.changed(this.http.post<Envelope<TrackList>>(`${this.base}/track-lists`, { name }, this.options()));
  }

  renameList(id: string, name: string): Observable<void> {
    return this.changed(this.http.patch<void>(this.listUrl(id), { name }, this.options()));
  }

  deleteList(id: string): Observable<void> {
    return this.changed(this.http.delete<void>(this.listUrl(id), this.options()));
  }

  setTrack(id: string, releaseId: string, trackId: string, saved: boolean): Observable<void> {
    const url = `${this.listUrl(id)}/tracks/${encodeURIComponent(releaseId)}/${encodeURIComponent(trackId)}`;
    return this.changed(saved ? this.http.put<void>(url, null, this.options()) : this.http.delete<void>(url, this.options()));
  }

  private options() { return { context: requireSession() }; }
  private listUrl(id: string): string { return `${this.base}/track-lists/${encodeURIComponent(id)}`; }
  private changed<T>(operation: Observable<T>): Observable<T> {
    return operation.pipe(tap(() => this.reload()));
  }
}
