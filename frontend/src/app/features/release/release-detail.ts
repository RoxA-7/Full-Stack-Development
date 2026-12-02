import { AsyncPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { combineLatest, distinctUntilChanged, finalize, map, shareReplay, startWith, Subject, switchMap } from 'rxjs';
import { AdminApi } from '../../core/admin-api';
import { artistText, CatalogueApi, Release, requestMessage } from '../../core/catalogue-api';
import { injectCatalogueOrigin } from '../../core/catalogue-origin';
import { readPage } from '../../core/catalogue-query';
import { remote } from '../../core/remote-state';
import { Session } from '../../core/session';
import { Pager } from '../../shared/pager';
import { ReleaseCover } from '../../shared/release-cover';
import { EditionLayout } from '../../shared/edition-layout';

/** Keep parent metadata and similar editions independent of track pagination. */
@Component({
  selector: 'app-release-detail',
  imports: [AsyncPipe, RouterLink, Pager, ReleaseCover, EditionLayout],
  templateUrl: './release-detail.html',
})
export class ReleaseDetail {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly api = inject(CatalogueApi);
  private readonly admin = inject(AdminApi);
  private readonly destroy = inject(DestroyRef);
  private readonly session = inject(Session);
  protected readonly catalogueOrigin = injectCatalogueOrigin();
  protected readonly catalogueHistory = { catalogueOrigin: this.catalogueOrigin };
  protected readonly account = this.session.account;
  protected readonly isAdmin = this.session.isAdmin;
  protected readonly deleteId = signal<string | null>(null);
  protected readonly deleting = signal(false);
  protected readonly deleteError = signal('');
  protected readonly notice = this.router.currentNavigation()?.extras.state?.['releaseMessage'] as string | undefined;
  private readonly retryRequest = new Subject<void>();
  private readonly id$ = this.route.paramMap.pipe(map(params => params.get('releaseId') ?? ''), distinctUntilChanged());
  private readonly trackPage$ = this.route.queryParamMap.pipe(map(params => readPage(params.get('tracks'))), distinctUntilChanged());
  private readonly refresh$ = this.retryRequest.pipe(startWith(undefined));
  protected readonly artists = artistText;

  protected readonly release$ = combineLatest([this.id$, this.refresh$]).pipe(switchMap(([id]) => remote(this.api.release(id))));
  protected readonly trackPage = toSignal(this.trackPage$, { requireSync: true });
  protected readonly trackRead = toSignal(combineLatest([this.id$, this.trackPage$, this.refresh$]).pipe(
    switchMap(([releaseId, page]) => {
      // Share this table read with the overlay, not across releases, pages or retries.
      const request = this.api.tracks(releaseId, page).pipe(shareReplay({ bufferSize: 1, refCount: true }));
      return remote(request).pipe(map(state => ({ releaseId, page, request, state })));
    }),
  ), { requireSync: true });

  protected pageTracks(page: number, tracksHeading: HTMLElement): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { tracks: page === 1 ? null : page }, queryParamsHandling: 'merge' })
      .then(changed => { if (changed) tracksHeading.focus(); });
  }

  protected remove(release: Release): void {
    if (!this.isAdmin() || this.deleteId() !== release.id || this.deleting()) return;
    this.deleting.set(true);
    this.deleteError.set('');
    this.admin.removeRelease(release.id).pipe(takeUntilDestroyed(this.destroy), finalize(() => this.deleting.set(false))).subscribe({
      next: () => { void this.router.navigate(['/releases'], { state: { catalogueMessage: 'Release deleted.' } }); },
      error: error => this.deleteError.set(requestMessage(error)),
    });
  }

  protected retry(): void { this.retryRequest.next(); }
}
