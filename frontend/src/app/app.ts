import { Component, effect, ElementRef, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { distinctUntilChanged, filter, finalize, map, skip, tap } from 'rxjs';
import { AccountPrompt } from './core/account-prompt';
import { AccountPage } from './features/account/account-page';
import { ArchiveDialog } from './shared/archive-dialog';
import { AuthApi, resumeUrl } from './core/auth-api';
import { catalogueParams, DEFAULT_QUERY, readCatalogueQuery } from './core/catalogue-query';
import { Session } from './core/session';

/** Shared application shell for catalogue and account workflows. */
@Component({
  imports: [RouterLink, RouterOutlet, ArchiveDialog, AccountPage],
  selector: 'app-root',
  templateUrl: './app.html',
})
export class App {
  private readonly session = inject(Session);
  private readonly auth = inject(AuthApi);
  private readonly router = inject(Router);
  protected readonly account = this.session.account;
  protected readonly isAdmin = this.session.isAdmin;
  protected readonly signingOut = signal(false);
  protected readonly notice = signal('');
  protected readonly searchTerm = signal('');
  protected readonly prompt = inject(AccountPrompt);
  private readonly accountDialog = viewChild<ArchiveDialog>('accountDialog');

  private readonly main = viewChild<ElementRef<HTMLElement>>('main');

  constructor() {
    this.auth.restore().pipe(takeUntilDestroyed()).subscribe();
    effect(() => {
      const request = this.prompt.request();
      if (request) this.accountDialog()?.open(request.trigger);
    });
    // Keep focus when only query parameters change; announce a new route via its main landmark.
    this.router.events.pipe(
      filter(event => event instanceof NavigationEnd),
      map(event => this.router.parseUrl(event.urlAfterRedirects)),
      tap(url => {
        const query = url.root.children['primary']?.toString() === 'releases' ? readCatalogueQuery(url.queryParamMap).q : '';
        this.searchTerm.set(query);
        const mode = url.queryParamMap.get('account');
        if (url.root.children['primary']?.toString() === 'releases' && (mode === 'login' || mode === 'register')) {
          const next = url.queryParamMap.get('next');
          this.prompt.fromUrl(mode, next ? resumeUrl(next) : undefined);
        }
      }),
      map(url => url.root.children['primary']?.toString()),
      distinctUntilChanged(), skip(1), takeUntilDestroyed(),
    ).subscribe(() => {
      const main = this.main()?.nativeElement;
      if (main) {
        main.scrollTop = 0;
        main.focus({ preventScroll: true });
      }
    });
  }

  protected accountCompleted(): void {
    const request = this.prompt.request();
    this.accountDialog()?.close();
    if (request?.next) {
      this.prompt.clear();
      void this.router.navigateByUrl(request.next, { replaceUrl: true });
    }
  }

  protected accountDismissed(): void {
    const request = this.prompt.request();
    this.prompt.clear();
    if (request?.fromUrl && this.router.parseUrl(this.router.url).queryParamMap.has('account')) {
      void this.router.navigate([], { queryParams: { account: null, next: null }, queryParamsHandling: 'merge', replaceUrl: true });
    }
    if (!request?.trigger?.isConnected && this.main()?.nativeElement.ownerDocument.activeElement === this.main()?.nativeElement.ownerDocument.body) {
      this.main()?.nativeElement.focus({ preventScroll: true });
    }
  }

  protected search(term: string): void {
    if (term.length > 120) return;
    const url = this.router.parseUrl(this.router.url);
    const current = url.root.children['primary']?.toString() === 'releases'
      ? readCatalogueQuery(url.queryParamMap) : DEFAULT_QUERY;
    void this.router.navigate(['/releases'], { queryParams: catalogueParams({ ...current, q: term, page: 1 }) })
      .then(() => {
        const main = this.main()?.nativeElement;
        if (!main) return;
        main.scrollTop = 0;
        main.querySelector<HTMLElement>('#catalogue-body')?.scrollTo({ top: 0 });
        main.querySelector<HTMLElement>('#catalogue-results')?.scrollTo({ top: 0 });
      });
  }

  protected signOut(): void {
    if (this.signingOut()) return;
    this.notice.set('');
    this.signingOut.set(true);
    this.auth.signOut().pipe(finalize(() => this.signingOut.set(false))).subscribe({
      next: () => this.finishSignOut(),
      error: () => {
        if (!this.account()) this.finishSignOut();
        else this.notice.set('Sign-out could not be confirmed. Please try again.');
      },
    });
  }

  private finishSignOut(): void {
    this.notice.set('Signed out.');
    if (this.router.url.startsWith('/admin/')) void this.router.navigateByUrl('/releases');
  }
}
