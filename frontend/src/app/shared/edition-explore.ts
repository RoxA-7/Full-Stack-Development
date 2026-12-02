import { AsyncPipe, NgTemplateOutlet } from '@angular/common';
import { Component, inject, input } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, distinctUntilChanged, forkJoin, map, of, switchMap } from 'rxjs';
import { CatalogueApi, Release } from '../core/catalogue-api';
import { remote } from '../core/remote-state';

/** Up to ten distinct releases, ranked by lead artist, style, then genre. */
@Component({
  selector: 'app-edition-explore',
  imports: [AsyncPipe, NgTemplateOutlet, RouterLink],
  template: `
    @let state = matches$ | async;
    <section class="explore" aria-labelledby="edition-explore-next">
      <header>
        <h3 class="rail-label" id="edition-explore-next" tabindex="-1">Keep exploring</h3>
        <p class="rail-note">From the catalogue · Artist, style &amp; genre</p>
      </header>
      <ng-container [ngTemplateOutlet]="results" />
    </section>
    <details class="explore-mobile">
      <summary class="rail-label" id="edition-explore-mobile">Keep exploring</summary>
      <ng-container [ngTemplateOutlet]="results" />
    </details>
    <ng-template #results>
      @if (state?.kind === 'ready' && state.result.length) {
        <div class="explore-scroll" role="region" aria-label="Recommended editions" tabindex="0">
          <ol class="list-unstyled mb-0">
            @for (match of state.result; track match.id; let i = $index) {
              <li><a [routerLink]="['/releases', match.id]" [state]="navigationState()" [title]="match.title || 'Untitled release'">
                <span class="recommendation-number" aria-hidden="true">{{ i < 9 ? '0' : '' }}{{ i + 1 }}</span>
                <span class="match-copy"><strong>{{ match.title || 'Untitled release' }}</strong><small>{{ match.reason }}</small></span>
                <span class="recommendation-arrow" aria-hidden="true">↗</span>
              </a></li>
            }
          </ol>
        </div>
      } @else if (!state || state.kind === 'loading') {
        <p class="rail-note mt-2" role="status">Finding related releases…</p>
      } @else {
        @if (release().styles[0]; as style) {
          <a class="genre-fallback" routerLink="/releases" [queryParams]="{ style }">Browse {{ style }} <span aria-hidden="true">↗</span></a>
        } @else if (release().genres[0]; as genre) {
          <a class="genre-fallback" routerLink="/releases" [queryParams]="{ genre }">Browse {{ genre }} <span aria-hidden="true">↗</span></a>
        } @else {
          <a class="genre-fallback" routerLink="/releases">Browse the full catalogue <span aria-hidden="true">↗</span></a>
        }
      }
    </ng-template>
  `,
  styles: `
    :host { display: block; min-height: 0; min-width: 0; }
    .explore, .explore-mobile { padding-top: .72rem; border-top: 1px solid var(--ink); }
    .explore h3 { margin-bottom: .2rem; }
    .explore-mobile { display: none; }
    .explore-scroll { min-height: 0; margin-top: .5rem; }
    .explore-scroll:focus-visible, .explore-scroll a:focus-visible { outline-offset: -2px; }
    li a { display: grid; grid-template-columns: 1.2rem minmax(0, 1fr) auto; align-items: center; gap: .45rem; padding: .36rem 0; border-top: 1px solid var(--line); color: var(--ink); text-decoration: none; }
    li a:hover { background: #f0e3d2; }
    li a:hover strong { text-decoration: underline; }
    .recommendation-number, .recommendation-arrow { color: var(--accent-dark); font: 650 .72rem/1 var(--mono); }
    .match-copy > * { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .match-copy strong { font-size: .83rem; line-height: 1.35; }
    .match-copy small { color: var(--muted); font-size: .71rem; line-height: 1.35; }
    .genre-fallback { display: flex; justify-content: space-between; gap: .5rem; margin-top: .4rem; color: var(--accent-dark); font-size: .79rem; font-weight: 650; }
    @media (max-width: 1199.98px), (max-height: 439.98px) {
      .explore { display: none; }
      .explore-mobile { display: block; }
    }
    @media (min-width: 1200px) and (min-height: 440px) {
      .explore { display: flex; flex-direction: column; height: 100%; }
      .explore header { flex: none; }
      .explore-scroll { overflow-y: auto; overscroll-behavior: contain; scrollbar-width: none; padding-right: .2rem; }
      .explore-scroll::-webkit-scrollbar { display: none; }
      @container edition-explore (max-height: 91px) { .explore { display: none; } }
    }
  `,
})
export class EditionExplore {
  readonly release = input.required<Release>();
  readonly navigationState = input<Record<string, unknown>>({});
  private readonly api = inject(CatalogueApi);
  protected readonly matches$ = toObservable(this.release).pipe(
    distinctUntilChanged((a, b) => a.id === b.id && a.title === b.title && a.artists[0]?.name === b.artists[0]?.name),
    switchMap(edition => remote(forkJoin({
      artist: this.api.sameArtist(edition).pipe(catchError(() => of([]))),
      neighbours: this.api.similar(edition.id).pipe(map(({ data }) => data), catchError(() => of([]))),
    }).pipe(map(({ artist, neighbours }) => {
      const source = (match: Release) => match.discogs_release_id || match.id;
      const identity = (match: Release) => match.title?.trim() ? [match.title, match.artists?.[0]?.name]
        .map(value => (value ?? '').normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase()).join('\u0000') : match.id;
      const seenSources = new Set([edition, ...artist].map(source));
      const seenTitles = new Set([edition, ...artist].map(identity));
      const ranked = [...neighbours.filter(row => row.reasons.styles.length), ...neighbours.filter(row => !row.reasons.styles.length)];
      const distinct = ranked.filter(match => {
        const key = source(match);
        const title = identity(match);
        if (seenSources.has(key) || seenTitles.has(title)) return false;
        seenSources.add(key);
        seenTitles.add(title);
        return true;
      });
      return [
        ...artist.map(match => ({ ...match, reason: `Same artist: ${match.artists[0].name}` })),
        ...distinct.slice(0, 10 - artist.length).map(match => ({ ...match, reason: match.reasons.styles[0]
          ? `Shared style: ${match.reasons.styles[0]}` : `Shared genre: ${match.reasons.genres[0]}` })),
      ];
    })))),
  );
}
