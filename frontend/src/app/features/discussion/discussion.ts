import { AsyncPipe, DatePipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { BehaviorSubject, Observable, combineLatest, distinctUntilChanged, finalize, map, skip, switchMap } from 'rxjs';
import { AccountPrompt } from '../../core/account-prompt';
import { injectCatalogueOrigin } from '../../core/catalogue-origin';
import { CatalogueApi, requestMessage } from '../../core/catalogue-api';
import { readPage } from '../../core/catalogue-query';
import { DiscussionApi, TrackComment } from '../../core/discussion-api';
import { remote } from '../../core/remote-state';
import { Session, mayManageComment } from '../../core/session';
import { Pager } from '../../shared/pager';
import { EditionLayout } from '../../shared/edition-layout';

/** Separate query state from mutation state so failed submissions preserve the draft. */
@Component({ selector: 'app-track-discussion', imports: [AsyncPipe, DatePipe, ReactiveFormsModule, RouterLink, Pager, EditionLayout], templateUrl: './discussion.html' })
export class Discussion {
  private readonly route = inject(ActivatedRoute);
  private readonly catalogue = inject(CatalogueApi);
  private readonly api = inject(DiscussionApi);
  private readonly destroy = inject(DestroyRef);
  private readonly session = inject(Session);
  private readonly ids$ = this.route.paramMap.pipe(
    map(params => [params.get('releaseId')!, params.get('trackId')!] as const),
    distinctUntilChanged(([a, b], [c, d]) => a === c && b === d),
  );
  private readonly ids = toSignal(this.ids$, { requireSync: true });
  private readonly query = new BehaviorSubject({ page: 1, examples: false });
  protected readonly releaseId = () => this.ids()[0];
  private readonly trackPage$ = this.route.queryParamMap.pipe(map(params => readPage(params.get('tracks'))), distinctUntilChanged());
  protected readonly trackPage = toSignal(this.trackPage$, { requireSync: true });
  protected readonly catalogueHistory = { catalogueOrigin: injectCatalogueOrigin() };
  protected readonly account = this.session.account;
  protected readonly busy = signal(false);
  protected readonly notice = signal('');
  protected readonly error = signal('');
  protected readonly editingId = signal<string | null>(null);
  protected readonly confirmId = signal<string | null>(null);
  protected readonly showExamples = toSignal(this.query.pipe(map(query => query.examples)), { requireSync: true });
  protected readonly draft = new FormControl('', { nonNullable: true, validators: [Validators.maxLength(1000)] });
  protected readonly commentForm = new FormGroup({ text: this.draft });
  protected readonly prompt = inject(AccountPrompt);
  protected readonly header$ = this.ids$.pipe(switchMap(([releaseId, trackId]) => remote(combineLatest([
    this.catalogue.release(releaseId), this.api.track(releaseId, trackId),
  ]))));
  protected readonly comments$ = combineLatest([this.ids$, this.query]).pipe(switchMap(([[releaseId, trackId], query]) =>
    remote(this.api.list(releaseId, trackId, query.page, query.examples))));

  constructor() {
    this.ids$.pipe(skip(1), takeUntilDestroyed(this.destroy)).subscribe(() => {
      this.cancelEdit();
      this.notice.set('');
      this.changePage(1);
    });
  }

  protected canManage(comment: TrackComment): boolean { return mayManageComment(this.account(), comment.user_id); }

  protected beginEdit(comment: TrackComment, form: HTMLElement): void {
    if (!this.canManage(comment) || this.busy()) return;
    this.confirmId.set(null);
    this.editingId.set(comment.id);
    this.draft.reset(comment.text);
    this.notice.set('');
    this.error.set('');
    form.querySelector('textarea')?.focus();
  }

  protected cancelEdit(): void { this.editingId.set(null); this.draft.reset(); this.error.set(''); }

  protected changeExamples(examples: boolean): void {
    this.confirmId.set(null);
    this.query.next({ page: 1, examples });
  }

  protected changePage(page: number): void {
    this.confirmId.set(null);
    this.query.next({ ...this.query.value, page });
  }
  protected retry(): void { this.query.next(this.query.value); }

  protected submit(): void {
    if (!this.account() || this.busy()) return;
    this.draft.markAsTouched();
    const text = this.draft.value.trim();
    if (!text || this.draft.invalid) return;
    const [releaseId, trackId] = this.ids();
    const editing = this.editingId();
    this.commit(editing ? this.api.update(releaseId, trackId, editing, text) : this.api.create(releaseId, trackId, text),
      editing ? 'Comment updated.' : 'Comment posted.', () => {
        this.cancelEdit();
        if (editing) this.retry(); else this.changePage(1);
      });
  }

  protected remove(comment: TrackComment): void {
    if (!this.canManage(comment) || this.confirmId() !== comment.id || this.busy()) return;
    const [releaseId, trackId] = this.ids();
    this.commit(this.api.remove(releaseId, trackId, comment.id), 'Comment deleted.', () => {
      if (this.editingId() === comment.id) this.cancelEdit();
      this.changePage(1);
    });
  }

  private commit(operation: Observable<unknown>, success: string, after: () => void): void {
    const target = this.ids();
    this.busy.set(true);
    this.notice.set('');
    this.error.set('');
    operation.pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false))).subscribe({
      next: () => { if (this.ids() === target) { after(); this.notice.set(success); } },
      error: error => { if (this.ids() === target) this.error.set(requestMessage(error)); },
    });
  }
}
