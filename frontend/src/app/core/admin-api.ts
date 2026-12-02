import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Envelope, Release, Track } from './catalogue-api';
import { requireSession } from './session';

/** Exact nine-field replacement contract; non-writable metadata is never submitted. */
export type ReleaseMetadata = Pick<Release, 'artists' | 'year' | 'released' | 'country' | 'genres' | 'styles' | 'labels'> & {
  title: string;
  formats: (Omit<Release['formats'][number], 'name'> & { name: 'Vinyl' })[];
};

/** Writable track fields sent inside the parent release route. */
export interface TrackMetadata {
  /** Track display title. */
  title: string;
  /** Printed position such as A1. */
  position: string;
  /** Whole seconds, or null for unknown duration. */
  duration_seconds: number | null;
  /** Optional sequence override; omitted to use or keep API order. */
  order?: number;
}

/** Catalogue mutations for authenticated administrators. */
@Injectable({ providedIn: 'root' })
export class AdminApi {
  private readonly http = inject(HttpClient);
  private readonly base = '/api/v1/releases';

  /** Insert a new edition without any embedded tracks. */
  createRelease(metadata: ReleaseMetadata): Observable<Envelope<Release>> {
    return this.http.post<Envelope<Release>>(this.base, metadata, { context: requireSession() });
  }

  /** Replace the writable metadata without editing children or source IDs. */
  replaceRelease(id: string, metadata: ReleaseMetadata): Observable<Envelope<Release>> {
    return this.http.put<Envelope<Release>>(`${this.base}/${encodeURIComponent(id)}`, metadata, { context: requireSession() });
  }

  /** Delete an edition and all its descendants after confirmation. */
  removeRelease(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/${encodeURIComponent(id)}`, { context: requireSession() });
  }

  /** Add a track under its parent edition. */
  createTrack(releaseId: string, metadata: TrackMetadata): Observable<Envelope<Track>> {
    return this.http.post<Envelope<Track>>(this.tracks(releaseId), metadata, { context: requireSession() });
  }

  /** Patch the editable fields of an existing track. */
  updateTrack(releaseId: string, trackId: string, metadata: TrackMetadata): Observable<Envelope<Track>> {
    return this.http.patch<Envelope<Track>>(`${this.tracks(releaseId)}/${encodeURIComponent(trackId)}`, metadata, { context: requireSession() });
  }

  /** Delete a track and its discussion after confirmation. */
  removeTrack(releaseId: string, trackId: string): Observable<void> {
    return this.http.delete<void>(`${this.tracks(releaseId)}/${encodeURIComponent(trackId)}`, { context: requireSession() });
  }

  private tracks(releaseId: string): string { return `${this.base}/${encodeURIComponent(releaseId)}/tracks`; }
}
