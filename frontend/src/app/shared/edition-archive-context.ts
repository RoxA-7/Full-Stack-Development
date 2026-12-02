import { DecimalPipe } from '@angular/common';
import { Component, computed, inject, input } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { Params, RouterLink } from '@angular/router';
import { combineLatest, map, of, switchMap } from 'rxjs';
import { ArchiveCountScope, CatalogueApi, Release } from '../core/catalogue-api';
import { validYear } from '../core/catalogue-query';
import { remote } from '../core/remote-state';

interface ContextRow { label: string; scope: ArchiveCountScope | null; params?: Params; }

/** Exact local-catalogue counts, with independent loading and failure states per row. */
@Component({
  selector: 'app-edition-archive-context',
  imports: [DecimalPipe, RouterLink],
  template: `
    <section aria-labelledby="archive-context-heading">
      <h3 class="rail-label" id="archive-context-heading">Archive context</h3>
      <p class="rail-note">Edition counts in Side A</p>
      <ul class="list-unstyled mb-0">
        @for (row of rows(); track $index) {
          @let count = counts()?.[$index];
          <li>
            @if (row.params && count?.kind === 'ready') {
              <a class="context-row" routerLink="/releases" [queryParams]="row.params"><span>{{ row.label }}</span><strong>{{ count.result | number }}</strong><span class="context-arrow" aria-hidden="true">↗</span></a>
            } @else {
              <div class="context-row"><span>{{ row.label }}</span><small>{{ !row.scope ? 'Not listed' : count?.kind === 'error' ? 'Unavailable' : 'Loading…' }}</small></div>
            }
          </li>
        }
      </ul>
    </section>
  `,
  styles: `
    :host { display: block; margin-top: .9rem; padding-top: .55rem; border-top: 1px solid var(--line); }
    p { margin-bottom: .35rem; }
    li { border-block-end: 1px solid var(--line); }
    li:first-child { border-block-start: 1px solid var(--line); }
    .context-row { display: grid; grid-template-columns: minmax(0,1fr) auto .65rem; gap: .35rem; align-items: baseline; min-height: 2rem; padding: .34rem .2rem; color: var(--ink); font-size: .78rem; text-decoration: none; }
    .context-row strong, .context-arrow { color: var(--accent-dark); font: 680 .74rem/1.3 var(--mono); }
    .context-row small { color: var(--muted); }
    a.context-row:hover { background: #eee0cc; }
    a.context-row:hover > span:first-child { text-decoration: underline; }
    a.context-row:focus-visible { outline-offset: -2px; }
  `,
})
export class EditionArchiveContext {
  readonly edition = input.required<Release>();
  private readonly api = inject(CatalogueApi);
  protected readonly rows = computed<ContextRow[]>(() => {
    const edition = this.edition();
    const year = edition.year != null && validYear(String(edition.year)) ? edition.year : null;
    const usable = (value: string) => !!value.trim() && value.trim().length <= 120;
    const style = edition.styles?.find(usable)?.trim();
    const genre = edition.genres?.find(usable)?.trim();
    const label = style || genre;
    const labelScope = style ? { style } : genre ? { genre } : null;
    const yearParams = year !== null ? { year_min: year, year_max: year } : null;
    return [
      { label: year !== null ? `Year · ${year}` : 'Release year', scope: year !== null ? { year } : null, params: yearParams ?? undefined },
      { label: label ?? 'Style / genre', scope: labelScope, params: labelScope ?? undefined },
      { label: year !== null && label ? `${year} · ${label}` : 'Year + style / genre', scope: year !== null && labelScope ? { year, ...labelScope } : null,
        params: yearParams && labelScope ? { ...yearParams, ...labelScope } : undefined },
    ];
  });
  protected readonly counts = toSignal(toObservable(this.rows).pipe(
    map(rows => rows.map(row => row.scope)),
    switchMap(scopes => combineLatest(scopes.map(scope => scope ? remote(this.api.countEditions(scope)) : of(null)))),
  ));
}
