import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { finalize, of, Subject, startWith, switchMap } from 'rxjs';
import { AdminApi } from '../../core/admin-api';
import { CatalogueApi, requestMessage } from '../../core/catalogue-api';
import { remote } from '../../core/remote-state';
import { Session } from '../../core/session';
import { artistRow, formatRow, labelRow, metadataForm, populateMetadata, serializeMetadata } from './metadata-form';

/** Manage nested release metadata through typed FormArrays and a full PUT serialization. */
@Component({ imports: [ReactiveFormsModule, RouterLink], templateUrl: './release-editor.html' })
export class ReleaseEditor {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly catalogue = inject(CatalogueApi);
  private readonly api = inject(AdminApi);
  private readonly destroy = inject(DestroyRef);
  private readonly fb = inject(FormBuilder).nonNullable;
  private readonly reload = new Subject<void>();
  protected readonly isAdmin = inject(Session).isAdmin;
  protected readonly id = this.route.snapshot.paramMap.get('releaseId');
  protected readonly form = metadataForm(this.fb);
  protected readonly loading = signal(false);
  protected readonly loadError = signal('');
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  protected readonly attempted = signal(false);
  protected readonly title = signal('');

  constructor() {
    const id = this.id;
    this.reload.pipe(startWith(undefined), switchMap(() => remote(id ? this.catalogue.release(id) : of(null))), takeUntilDestroyed()).subscribe(state => {
      this.loading.set(state.kind === 'loading');
      this.loadError.set(state.kind === 'error' ? state.message : '');
      if (state.kind === 'ready') {
        populateMetadata(this.form, this.fb, state.result?.data ?? null);
        this.title.set(state.result?.data.title ?? '');
      }
    });
  }

  protected retry(): void { this.reload.next(); }
  protected addArtist(): void { this.form.controls.artists.push(artistRow(this.fb)); }
  protected addFormat(): void { this.form.controls.formats.push(formatRow(this.fb)); }
  protected addLabel(): void { this.form.controls.labels.push(labelRow(this.fb)); }

  protected save(): void {
    if (this.busy() || this.loading() || !this.isAdmin()) return;
    this.attempted.set(true);
    this.form.markAllAsTouched();
    this.error.set('');
    if (this.form.invalid) return;
    const body = serializeMetadata(this.form);
    this.busy.set(true);
    (this.id ? this.api.replaceRelease(this.id, body) : this.api.createRelease(body))
      .pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false))).subscribe({
        next: ({ data }) => { void this.router.navigate(['/releases', data.id], { state: { releaseMessage: this.id ? 'Release updated.' : 'Release created.' } }); },
        error: error => this.error.set(requestMessage(error)),
      });
  }
}
