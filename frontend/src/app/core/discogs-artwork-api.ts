import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, Subject, catchError, finalize, map, mergeMap, of, shareReplay, switchMap, takeUntil, timeout } from 'rxjs';
import { Envelope } from './catalogue-api';

export interface DiscogsArtwork {
  image_url: string;
  thumbnail_url: string;
  source_url: string;
}

interface ArtworkJob {
  id: string;
  stop: Subject<void>;
  active: () => boolean;
  respond: (result: DiscogsArtwork | null) => void;
}

/** Queue visible lookups, sharing in-flight work and never storing downloaded images. */
@Injectable({ providedIn: 'root' })
export class DiscogsArtworkApi {
  private readonly http = inject(HttpClient);
  private readonly jobs = new Subject<ArtworkJob>();
  private readonly pending = new Map<string, Observable<DiscogsArtwork | null>>();
  private readonly enabled$ = this.http.get<Envelope<{ enabled: boolean }>>('/api/v1/artwork/status').pipe(
    timeout(4000), map(reply => reply.data.enabled === true), catchError(() => of(false)), shareReplay(1),
  );

  constructor() {
    this.jobs.pipe(mergeMap(job => {
      if (!job.active()) return of(null);
      return this.http.get<Envelope<DiscogsArtwork | null>>(`/api/v1/releases/${encodeURIComponent(job.id)}/artwork`).pipe(
        timeout(7500), map(reply => reply.data), catchError(() => of(null)), takeUntil(job.stop),
        map(result => job.respond(result)),
      );
    }, 2)).subscribe();
  }

  lookup(id: string): Observable<DiscogsArtwork | null> {
    const pending = this.pending.get(id);
    if (pending) return pending;
    const request = this.enabled$.pipe(switchMap(enabled => enabled ? this.schedule(id) : of(null)),
      finalize(() => this.pending.delete(id)), shareReplay({ bufferSize: 1, refCount: true }));
    this.pending.set(id, request);
    return request;
  }

  private schedule(id: string): Observable<DiscogsArtwork | null> {
    return new Observable(subscriber => {
      const stop = new Subject<void>();
      this.jobs.next({ id, stop, active: () => !subscriber.closed, respond: result => {
        subscriber.next(result);
        subscriber.complete();
      } });
      return () => { stop.next(); stop.complete(); };
    });
  }
}
