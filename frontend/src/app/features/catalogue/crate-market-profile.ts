import { AsyncPipe, DecimalPipe } from '@angular/common';
import { Component, inject, input } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { distinctUntilChanged, switchMap } from 'rxjs';
import { CatalogueApi } from '../../core/catalogue-api';
import { remote } from '../../core/remote-state';

/** A profile of the selected release's exact market label in the Side A catalogue. */
@Component({
  selector: 'app-crate-market-profile',
  imports: [AsyncPipe, DecimalPipe, RouterLink],
  template: `
    <section class="market-profile" aria-labelledby="market-profile-heading">
      <h3 id="market-profile-heading">In the archive</h3>
      @if (profile$ | async; as profile) {
        @switch (profile.kind) {
          @case ('loading') { <p role="status">Counting editions…</p> }
          @case ('error') { <p>Market counts are unavailable right now.</p> }
          @case ('ready') {
            @let count = profile.result.meta.scope.matched_releases;
            <p><strong>{{ count | number }}</strong> {{ count === 1 ? 'edition' : 'editions' }} in Side A</p>
            @if (profile.result.data.length) {
              <ul class="list-unstyled mb-0" aria-label="Top genres by catalogue count">
                @for (row of profile.result.data; track row.genre) {
                  <li><a routerLink="/releases" [queryParams]="{ country: country(), genre: row.genre }"><span>{{ row.genre }}</span><span class="genre-count">{{ row.release_count | number }}</span></a></li>
                }
              </ul>
            } @else { <p>No genre labels listed for this market.</p> }
          }
        }
      }
      <a class="market-browse" routerLink="/releases" [queryParams]="{ country: country() }">Browse this market <span aria-hidden="true">↗</span></a>
    </section>
  `,
  styles: `
    :host { display: block; margin-top: .72rem; }
    .market-profile { border-top: 1px solid var(--ink); padding-top: .45rem; }
    h3 { font: 720 .72rem/1.35 var(--mono); letter-spacing: .07em; text-transform: uppercase; margin: 0 0 .24rem; }
    p { margin: 0 0 .3rem; color: var(--muted); font-size: .77rem; }
    ul a, .market-browse { display: flex; justify-content: space-between; gap: .5rem; color: var(--accent-dark); font-size: .79rem; font-weight: 650; text-underline-offset: .15em; }
    ul a { border-top: 1px solid var(--line); padding: .23rem 0; overflow-wrap: anywhere; }
    .genre-count { color: var(--muted); flex: none; font: 660 .71rem/1.65 var(--mono); }
    .market-browse { border-top: 1px solid var(--line); margin-top: .15rem; padding-top: .25rem; }
    @media (min-width: 1200px) and (max-height: 560px) {
      :host { margin-top: .44rem; }
      ul a, .market-browse { padding-block: .12rem; }
    }
  `,
})
export class CrateMarketProfile {
  readonly country = input.required<string>();
  private readonly api = inject(CatalogueApi);
  protected readonly profile$ = toObservable(this.country).pipe(distinctUntilChanged(), switchMap(country => remote(this.api.marketGenres(country))));
}
