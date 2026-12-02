import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Observable, Subject, finalize, startWith, switchMap } from 'rxjs';
import { AdminApi } from '../../core/admin-api';
import { CatalogueApi, requestMessage } from '../../core/catalogue-api';
import { DiscussionApi } from '../../core/discussion-api';
import { remote } from '../../core/remote-state';
import { Session } from '../../core/session';
import { cleanText } from './metadata-form';

/** Edit one track within its release; track deletion also removes its child comments. */
@Component({ imports: [ReactiveFormsModule, RouterLink], templateUrl: './track-editor.html' })
export class TrackEditor {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly api = inject(AdminApi);
  private readonly discussion = inject(DiscussionApi);
  private readonly catalogue = inject(CatalogueApi);
  private readonly destroy = inject(DestroyRef);
  private readonly refresh = new Subject<void>();
  protected readonly isAdmin = inject(Session).isAdmin;
  protected readonly releaseId = this.route.snapshot.paramMap.get('releaseId')!;
  protected readonly trackId = this.route.snapshot.paramMap.get('trackId');
  protected readonly busy = signal(false);
  protected readonly loading = signal(true);
  protected readonly loadError = signal('');
  protected readonly error = signal('');
  protected readonly confirm = signal(false);
  protected readonly form = inject(FormBuilder).group({
    title: ['', cleanText(500, true)], position: ['', cleanText(32, true)],
    duration: [null as number | null, [Validators.min(0), Validators.max(86400), Validators.pattern(/^\d+$/)]],
    order: [null as number | null, [Validators.min(1), Validators.max(1_000_000), Validators.pattern(/^\d+$/)]],
  });

  constructor() {
    const id = this.trackId;
    this.refresh.pipe(startWith(undefined), switchMap(() => id
      ? remote(this.discussion.track(this.releaseId, id)) : remote(this.catalogue.release(this.releaseId))), takeUntilDestroyed()).subscribe(state => {
      this.loading.set(state.kind === 'loading');
      this.loadError.set(state.kind === 'error' ? state.message : '');
      if (state.kind === 'ready' && 'position' in state.result.data) {
        const track = state.result.data;
        this.form.reset({ title: track.title, position: track.position, duration: track.duration_seconds, order: track.order });
      }
    });
  }

  protected retry(): void { this.refresh.next(); }

  protected save(): void {
    if (this.busy() || !this.isAdmin() || this.confirm()) return;
    this.form.markAllAsTouched();
    if (this.form.invalid) return;
    const data = this.form.getRawValue();
    const body = { title: data.title!.trim(), position: data.position!.trim(), duration_seconds: data.duration, ...(data.order === null ? {} : { order: data.order }) };
    this.run(this.trackId ? this.api.updateTrack(this.releaseId, this.trackId, body) : this.api.createTrack(this.releaseId, body),
      this.trackId ? 'Track updated.' : 'Track added.');
  }

  protected remove(): void {
    if (this.trackId && this.confirm() && !this.busy() && this.isAdmin()) this.run(this.api.removeTrack(this.releaseId, this.trackId), 'Track deleted.');
  }

  private run(operation: Observable<unknown>, message: string): void {
    this.error.set('');
    this.busy.set(true);
    operation.pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false))).subscribe({
      next: () => { void this.router.navigate(['/releases', this.releaseId], { state: { releaseMessage: message } }); },
      error: error => this.error.set(requestMessage(error)),
    });
  }
}
