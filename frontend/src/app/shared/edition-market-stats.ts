import { AsyncPipe, DecimalPipe, NgTemplateOutlet } from '@angular/common';
import { Component, inject, input } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { distinctUntilChanged, switchMap } from 'rxjs';
import { CatalogueApi } from '../core/catalogue-api';
import { remote } from '../core/remote-state';

/** Local counts for the exact archive market label, not sales or popularity. */
@Component({
  selector: 'app-edition-market-stats',
  imports: [AsyncPipe, DecimalPipe, NgTemplateOutlet, RouterLink],
  template: `
    @let stats = stats$ | async;
    <section class="desktop-stats" aria-label="Market in the archive">
      <h3 class="rail-label">Market in the archive</h3>
      <ng-container [ngTemplateOutlet]="facts" />
    </section>
    <details class="narrow-stats">
      <summary class="rail-label">Market in the archive</summary>
      <ng-container [ngTemplateOutlet]="facts" />
    </details>
    <ng-template #facts>
      @if (stats?.kind === 'ready') {
        @let count = stats.result.meta.scope.matched_releases;
        <p class="archive-count"><strong>{{ count | number }}</strong> {{ count === 1 ? 'edition' : 'editions' }} in Side A</p>
        @if (stats.result.data.length) {
          <ul class="genres list-unstyled mb-0" aria-label="Genres by edition count">
            @for (genre of stats.result.data; track genre.genre) {
              <li><a [routerLink]="['/releases']" [queryParams]="{ country: country(), genre: genre.genre }">
                <span class="genre-label">{{ genre.genre }}</span><span>{{ genre.release_count | number }}</span>
                <span class="bar-track" aria-hidden="true"><span [style.width.%]="count ? 100 * genre.release_count / count : 0"></span></span>
              </a></li>
            }
          </ul>
        }
      } @else if (stats?.kind === 'error') { <p class="rail-note">Archive counts unavailable.</p> }
      @else { <p class="rail-note" role="status">Counting editions…</p> }
    </ng-template>
  `,
  styles: `
    :host { display: block; border-top: 1px solid var(--line); padding-top: .55rem; }
    .narrow-stats { display: none; }
    .archive-count { margin: 0 0 .3rem; color: var(--muted); font-size: .78rem; }
    .archive-count strong { margin-right: .18rem; color: var(--ink); font: 700 1.3rem/1 var(--serif); }
    .genres a { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: .12rem .5rem; padding: .19rem 0; font: 650 .75rem/1.2 system-ui, sans-serif; color: var(--accent-dark); text-decoration: none; }
    .genres a:hover .genre-label { text-decoration: underline; }
    .genre-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .bar-track { grid-column: 1 / -1; display: block; background: #4f3a251c; height: 3px; }
    .bar-track > span { display: block; height: 100%; background: var(--accent); }
    @media (max-width: 1199.98px), (max-height: 439.98px) {
      .desktop-stats { display: none; }
      .narrow-stats { display: block; }
    }
    @container edition-explore (max-height: 320px) { .genres li:nth-child(n+3) { display: none; } }
  `,
})
export class EditionMarketStats {
  readonly country = input.required<string>();
  private readonly api = inject(CatalogueApi);
  protected readonly stats$ = toObservable(this.country).pipe(distinctUntilChanged(), switchMap(label => remote(this.api.marketGenres(label))));
}
