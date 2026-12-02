import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Envelope, Page, Track } from './catalogue-api';
import { requireSession } from './session';

/** One discussion entry for a track on a specific edition. */
export interface TrackComment {
  /** Identifier of the comment. */
  id: string;
  /** Owner identifier; null when unavailable. */
  user_id: string | null;
  /** Display name, not used to authorize actions. */
  username: string;
  /** Comment as plain text. */
  text: string;
  /** Original creation timestamp. */
  created_at: string;
  /** Last edit timestamp, if edited. */
  updated_at?: string;
  /** True for generated seed data. */
  is_demo: boolean;
}

/** Resource IDs are nested; comments are addressed within their release and track. */
@Injectable({ providedIn: 'root' })
export class DiscussionApi {
  private readonly http = inject(HttpClient);

  /** Fetch discussion context and the fields used by the track editor. */
  track(releaseId: string, trackId: string): Observable<Envelope<Track>> {
    return this.http.get<Envelope<Track>>(this.url(releaseId, trackId));
  }

  /** Load a server page, excluding seeded examples unless requested. */
  list(releaseId: string, trackId: string, page: number, includeExamples: boolean): Observable<Page<TrackComment>> {
    return this.http.get<Page<TrackComment>>(`${this.url(releaseId, trackId)}/comments`, {
      params: { page, per_page: 8, ...(!includeExamples ? { is_demo: false } : {}) },
    });
  }

  /** Post text using the active listener account. */
  create(releaseId: string, trackId: string, text: string): Observable<Envelope<TrackComment>> {
    return this.http.post<Envelope<TrackComment>>(`${this.url(releaseId, trackId)}/comments`, { text }, { context: requireSession() });
  }

  /** Patch comment text without changing its owner or parent. */
  update(releaseId: string, trackId: string, id: string, text: string): Observable<Envelope<TrackComment>> {
    return this.http.patch<Envelope<TrackComment>>(`${this.url(releaseId, trackId)}/comments/${encodeURIComponent(id)}`, { text }, { context: requireSession() });
  }

  /** Delete a comment with owner or administrator permission. */
  remove(releaseId: string, trackId: string, id: string): Observable<void> {
    return this.http.delete<void>(`${this.url(releaseId, trackId)}/comments/${encodeURIComponent(id)}`, { context: requireSession() });
  }

  private url(releaseId: string, trackId: string): string {
    return `/api/v1/releases/${encodeURIComponent(releaseId)}/tracks/${encodeURIComponent(trackId)}`;
  }
}
