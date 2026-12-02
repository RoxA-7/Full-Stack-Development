import { Component, inject, input, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import type { Observable } from 'rxjs';
import { CatalogueApi, Page, Track } from '../core/catalogue-api';

interface TrackEntry { track: Track; page: number; }

/** Incrementally load the full track index without altering the centre table or its page. */
@Component({
  selector: 'app-edition-track-panel',
  imports: [RouterLink],
  template: `
    <div class="track-panel-scroll" role="region" aria-label="All track discussions" tabindex="0" (scroll)="nearEnd($event)" (wheel)="onWheel($event)">
      <ol class="list-unstyled mb-0">
        @for (entry of entries(); track entry.track.id) {
          <li>
            <a [routerLink]="['/releases', releaseId(), 'tracks', entry.track.id]"
              [queryParams]="entry.page > 1 ? { tracks: entry.page } : {}" [state]="navigationState()"
              [attr.aria-current]="entry.track.id === currentTrackId() ? 'page' : null"
              [attr.aria-label]="'Read discussion: ' + (entry.track.title || 'Untitled track')">
              <span class="position" aria-hidden="true">{{ entry.track.position || '—' }}</span>
              <span>{{ entry.track.title || 'Untitled track' }}</span><span class="arrow" aria-hidden="true">↗</span>
            </a>
          </li>
        }
      </ol>
      @if (loading()) { <p class="rail-note p-2" role="status">Loading tracks…</p> }
      @else if (failed()) { <p class="rail-note p-2" role="status">Tracks could not be loaded.</p> }
      @else if (!entries().length && !hasNext()) { <p class="rail-note p-2">No tracks listed.</p> }
      @if (hasNext() && !loading()) {
        <button type="button" class="btn btn-sm btn-outline-secondary m-2" (click)="loadNext()">{{ failed() ? 'Retry' : 'Load more tracks' }}</button>
      }
    </div>
  `,
  styles: `
    :host { display: flex; flex-direction: column; min-height: 0; }
    .track-panel-scroll { min-height: 0; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: none; }
    .track-panel-scroll::-webkit-scrollbar { display: none; }
    .track-panel-scroll:focus-visible, li a:focus-visible { outline-offset: -2px; }
    li + li { border-top: 1px solid var(--line); }
    li a { display: grid; grid-template-columns: minmax(1.35rem, auto) minmax(0, 1fr) auto; gap: .35rem; padding: .44rem .55rem; color: var(--ink); font-weight: 650; font-size: .79rem; text-decoration: none; }
    li a:hover { background: #eee0cc; }
    li a[aria-current='page'] { background: var(--accent); color: var(--accent-ink); }
    .position, .arrow { font: 650 .7rem/1.55 var(--mono); }
  `,
})
export class EditionTrackPanel implements OnInit {
  readonly releaseId = input.required<string>();
  readonly total = input.required<number>();
  readonly firstTrackPage = input<Observable<Page<Track>>>();
  readonly currentTrackId = input<string>();
  readonly navigationState = input<Record<string, unknown>>({});
  protected readonly entries = signal<TrackEntry[]>([]);
  protected readonly loading = signal(false);
  protected readonly failed = signal(false);
  protected readonly hasNext = signal(false);
  private readonly api = inject(CatalogueApi);
  private readonly untilDestroyed = takeUntilDestroyed<Page<Track>>();
  private nextPage = 1;

  ngOnInit(): void {
    if (this.total() > 0) {
      this.hasNext.set(true);
      this.loadNext();
    }
  }

  protected nearEnd(event: Event): void {
    const list = event.target as HTMLElement;
    if (!this.failed() && list.scrollHeight - list.clientHeight - list.scrollTop < 32) this.loadNext();
  }

  protected onWheel(event: WheelEvent): void {
    if (event.deltaY <= 0 || this.failed()) return;
    const list = event.currentTarget as HTMLElement;
    if (list.scrollHeight - list.clientHeight - list.scrollTop < event.deltaY + 32) this.loadNext();
  }

  protected loadNext(): void {
    if (!this.hasNext() || this.loading()) return;
    const page = this.nextPage;
    this.loading.set(true);
    this.failed.set(false);
    const shared = page === 1 ? this.firstTrackPage() : undefined;
    (shared ?? this.api.tracks(this.releaseId(), page)).pipe(this.untilDestroyed).subscribe({
      next: ({ data, pagination }) => {
        this.entries.update(entries => [...entries, ...data.map(track => ({ track, page }))]);
        this.nextPage = page + 1;
        this.hasNext.set(pagination.has_next);
        this.loading.set(false);
      },
      error: () => { this.failed.set(true); this.loading.set(false); },
    });
  }
}
