import { AsyncPipe, NgTemplateOutlet } from '@angular/common';
import { Component, inject, input } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { distinctUntilChanged, switchMap } from 'rxjs';
import { CatalogueApi, TrackProfile } from '../core/catalogue-api';
import { remote, RemoteState } from '../core/remote-state';

/** Keep the original two-column edition summary while adding whole-release track statistics. */
@Component({
  selector: 'app-edition-track-profile',
  imports: [AsyncPipe, NgTemplateOutlet],
  template: `
    @let profile = profile$ | async;
    <section class="desktop-profile" aria-label="Edition summary">
      <h3 class="rail-label">At a glance</h3>
      <ng-container [ngTemplateOutlet]="facts" />
    </section>
    <details class="narrow-profile">
      <summary class="rail-label">At a glance</summary>
      <ng-container [ngTemplateOutlet]="facts" />
    </details>
    <ng-template #facts>
      <dl>
        <div><dt>Release year</dt><dd>{{ year() ?? 'Not listed' }}</dd></div>
        <div><dt>Tracks indexed</dt><dd>{{ trackCount() }}</dd></div>
        <div><dt>Total duration</dt><dd>{{ duration(profile) }}</dd></div>
        <div><dt>Tracks by side</dt><dd>
          @if (profile?.kind === 'ready') {
            @if (profile.result.sides.length) {
              <span class="side-list">
                @for (entry of profile.result.sides; track entry.side) {
                  <span><span class="visually-hidden">Side </span>{{ entry.side }} {{ entry.track_count }}</span>
                }
              </span>
              @if (profile.result.unassigned_tracks) { <small>{{ profile.result.unassigned_tracks }} without a clear side</small> }
            } @else { Not listed }
          } @else if (profile?.kind === 'error') { Unavailable }
          @else { Loading… }
        </dd></div>
      </dl>
    </ng-template>
  `,
  styles: `
    :host { display: block; border-top: 1px solid var(--line); padding-top: .55rem; }
    .narrow-profile { display: none; }
    dl { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); margin: 0; gap: .65rem .45rem; }
    dt { color: var(--muted); font-size: .69rem; font-weight: 600; }
    dd { margin: 0; font: var(--edition-fact-font, 700 1.05rem/1.25 var(--serif)); }
    dd small { display: block; color: var(--muted); font: var(--edition-fact-note-font, 500 .72rem/1.3 system-ui, sans-serif); }
    .side-list { display: flex; flex-wrap: wrap; gap: .15rem .45rem; }
    .desktop-profile dl { row-gap: .5rem; }
    .desktop-profile dd { font-size: 1rem; line-height: 1.2; }
    @media (max-width: 1199.98px), (max-height: 439.98px) {
      .desktop-profile { display: none; }
      .narrow-profile { display: block; }
    }
  `,
})
export class EditionTrackProfile {
  readonly releaseId = input.required<string>();
  readonly year = input<number | null>(null);
  readonly trackCount = input(0);
  private readonly api = inject(CatalogueApi);
  protected readonly profile$ = toObservable(this.releaseId).pipe(distinctUntilChanged(), switchMap(id => remote(this.api.trackProfile(id))));

  protected duration(state: RemoteState<TrackProfile> | null): string {
    if (!state || state.kind === 'loading') return 'Loading…';
    if (state.kind === 'error') return 'Unavailable';
    const { total_seconds: seconds, timed_tracks: timed, track_count: count } = state.result;
    if (seconds !== null) {
      const minutes = Math.floor(seconds / 60);
      const remaining = String(seconds % 60).padStart(2, '0');
      return minutes >= 60 ? `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}:${remaining}` : `${minutes}:${remaining}`;
    }
    return timed ? `${timed}/${count} timed` : 'Unavailable';
  }
}
