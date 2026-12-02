import { AsyncPipe, DecimalPipe, NgTemplateOutlet } from '@angular/common';
import { afterRenderEffect, Component, computed, ElementRef, inject, signal, viewChildren } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { combineLatest, distinctUntilChanged, map, startWith, Subject, switchMap, tap } from 'rxjs';
import { artistText, CatalogueApi } from '../../core/catalogue-api';
import { injectCatalogueOrigin } from '../../core/catalogue-origin';
import { activeCatalogueFacets, CatalogueFacet, CatalogueQuery, catalogueParams, DEFAULT_QUERY, readCatalogueQuery, SORT_OPTIONS, withoutCatalogueFacet, yearRangeValidator } from '../../core/catalogue-query';
import { ExternalMusicApi } from '../../core/external-music-api';
import { remote } from '../../core/remote-state';
import { ReleaseCover } from '../../shared/release-cover';
import { Pager } from '../../shared/pager';
import { RecordCrate } from './record-crate';
import { HomeLibrary } from './home-library';
import { FavoriteEditionButton } from '../../shared/favorite-edition';
import { Session } from '../../core/session';
import { ArchiveDialog } from '../../shared/archive-dialog';

/** Shareable, server-paged vinyl catalogue with query state owned by the router. */
@Component({
  selector: 'app-catalogue',
  imports: [AsyncPipe, DecimalPipe, ReactiveFormsModule, RouterLink, Pager, RecordCrate, ReleaseCover, HomeLibrary, FavoriteEditionButton, NgTemplateOutlet, ArchiveDialog],
  templateUrl: './catalogue.html',
})
export class Catalogue {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly api = inject(CatalogueApi);
  private readonly reload = new Subject<void>();
  protected readonly artists = artistText;
  protected readonly account = inject(Session).account;
  protected readonly reading$ = remote(inject(ExternalMusicApi).reading$);
  protected readonly genres = ['Rock', 'Electronic', 'Jazz', 'Funk / Soul', 'Pop'];
  protected readonly filtersExpanded = signal(false);
  protected readonly committed = signal(readCatalogueQuery(this.route.snapshot.queryParamMap));
  protected readonly catalogueQuery = computed(() => catalogueParams(this.committed()));
  protected readonly facets = computed(() => activeCatalogueFacets(this.committed()));
  private readonly restoredRow = signal(injectCatalogueOrigin()?.row);
  private readonly resultLinks = viewChildren<ElementRef<HTMLAnchorElement>>('resultLink');

  constructor() {
    // Wait for the server page to render before restoring focus inside the scrolling centre.
    afterRenderEffect(() => {
      const id = this.restoredRow();
      if (!id) return;
      const links = this.resultLinks();
      if (!links.length) return;
      this.restoredRow.set(undefined);
      const link = links.find(({ nativeElement }) => nativeElement.dataset['releaseId'] === id)?.nativeElement;
      link?.focus({ preventScroll: true });
      link?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });
  }
  protected readonly notice = this.router.currentNavigation()?.extras.state?.['catalogueMessage'] as string | undefined;

  protected readonly filters = inject(FormBuilder).nonNullable.group({
    genre: ['', Validators.maxLength(120)], style: ['', Validators.maxLength(120)],
    country: ['', Validators.maxLength(120)], year_min: '', year_max: '',
  }, { validators: yearRangeValidator });

  private readonly query$ = this.route.queryParamMap.pipe(
    map(readCatalogueQuery),
    distinctUntilChanged((a, b) => JSON.stringify(a) === JSON.stringify(b)),
    tap(query => {
      this.committed.set(query);
      this.filters.reset(query, { emitEvent: false });
    }),
  );

  protected readonly state$ = combineLatest([this.query$, this.reload.pipe(startWith(undefined))]).pipe(
    switchMap(([query]) => remote(this.api.list(query))),
  );

  protected apply(): void {
    if (this.filters.invalid) {
      this.filters.markAllAsTouched();
      return;
    }
    void this.navigate({ ...this.committed(), ...this.filters.getRawValue(), page: 1 });
  }

  protected selectGenre(genre: string): void {
    const query = this.committed();
    void this.navigate({ ...query, genre: query.genre === genre ? '' : genre, page: 1 });
  }

  protected removeFacet(key: CatalogueFacet, resultsHeading: HTMLElement): void {
    void this.navigate(withoutCatalogueFacet(this.committed(), key)).then(changed => { if (changed) resultsHeading.focus(); });
  }

  protected changeSort(value: string): void {
    const [key, order] = value.split(':');
    const sort = SORT_OPTIONS.find(option => option === key);
    if (!sort || (order !== 'asc' && order !== 'desc')) return;
    void this.navigate({ ...this.committed(), sort, direction: order, page: 1 });
  }

  protected clear(): void {
    const { q, sort, direction } = this.committed();
    const query = { ...DEFAULT_QUERY, q, sort, direction };
    this.filters.reset(query, { emitEvent: false });
    void this.navigate(query);
  }

  protected pageChange(page: number, resultsHeading: HTMLElement): void {
    void this.navigate({ ...this.committed(), page }).then(changed => { if (changed) resultsHeading.focus(); });
  }

  protected retry(): void { this.reload.next(); }

  private navigate(query: CatalogueQuery): Promise<boolean> {
    return this.router.navigate([], { relativeTo: this.route, queryParams: catalogueParams(query) });
  }
}
