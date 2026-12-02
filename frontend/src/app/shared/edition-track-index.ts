import { afterNextRender, Component, computed, effect, ElementRef, inject, Injector, input, signal, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';
import type { Observable } from 'rxjs';
import type { Page, Track } from '../core/catalogue-api';
import { EditionTrackPanel } from './edition-track-panel';

/** Public shortcuts into existing track discussions; no write controls. */
@Component({
  selector: 'app-edition-track-index',
  imports: [RouterLink, EditionTrackPanel],
  template: `
    <nav class="track-index" aria-label="Track index" (keydown.escape)="escape($event)">
      <div #anchor class="track-trigger">
        <button #trigger class="full-tracks" [class.track-trigger-covered]="open()" type="button" aria-label="Track listing" aria-describedby="edition-track-count" [attr.aria-expanded]="open()" [attr.aria-controls]="open() ? 'edition-full-track-panel' : null" (click)="show()">
          <span>Track listing</span><span id="edition-track-count" class="index-count">{{ total() }} {{ total() === 1 ? 'track' : 'tracks' }}</span><span aria-hidden="true">+</span>
        </button>
        @if (open()) {
          <section id="edition-full-track-panel" class="track-overlay" [style.max-height.px]="availableHeight()" aria-label="Track listing panel">
            <header class="overlay-header">
              <div><h4>Track listing</h4><p>{{ total() }} {{ total() === 1 ? 'track' : 'tracks' }}</p></div>
              <button #closeButton type="button" class="btn btn-sm btn-outline-secondary" aria-label="Close track listing" (click)="hide()">Close</button>
            </header>
            <app-edition-track-panel [releaseId]="releaseId()" [total]="total()" [firstTrackPage]="firstTrackPage()"
              [currentTrackId]="currentTrack()?.id" [navigationState]="navigationState()" />
            @if (inDiscussion()) {
              <a class="table-link" [routerLink]="['/releases', releaseId()]" [queryParams]="pageParams()" fragment="tracks-heading" [state]="navigationState()">Open track table <span aria-hidden="true">↗</span></a>
            }
          </section>
        }
      </div>
    </nav>
  `,
  styles: `
    .track-index { margin-top: 1rem; }
    .index-count { color: var(--muted); font: 650 .69rem/1.35 var(--mono); white-space: nowrap; }
    .full-tracks { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; width: 100%; gap: .4rem; margin: 0; padding: .35rem .5rem; text-align: left; background: #f3e7d8; border: 1px solid var(--accent); color: var(--accent-dark); font-size: .79rem; font-weight: 680; }
    .track-trigger { position: relative; }
    .track-trigger-covered { visibility: hidden; }
    .track-overlay { position: absolute; z-index: 4; inset: 0 0 auto; display: flex; flex-direction: column; overflow: hidden; background: var(--panel); border: 1px solid var(--accent); box-shadow: 0 .4rem 1rem #2119142c; }
    .overlay-header { display: flex; flex: none; align-items: center; justify-content: space-between; gap: .35rem; padding: .4rem .5rem; border-bottom: 1px solid var(--line); background: #f3e7d8; }
    .overlay-header h4 { margin: 0; color: var(--accent-dark); font: 700 .84rem/1.35 system-ui, sans-serif; }
    .overlay-header p { margin: 0; color: var(--muted); font: 650 .68rem/1.35 var(--mono); }
    .table-link { display: flex; justify-content: space-between; gap: .25rem; flex: none; padding: .35rem .5rem; border-top: 1px solid var(--line); color: var(--accent-dark); font-size: .73rem; font-weight: 650; }
    .full-tracks:hover { background: #ead5bd; text-decoration: underline; }
    .full-tracks:focus-visible { outline-offset: 2px; }
  `,
})
export class EditionTrackIndex {
  readonly releaseId = input.required<string>();
  readonly currentTrack = input<Track>();
  readonly inDiscussion = input(false);
  readonly navigationState = input<Record<string, unknown>>({});
  readonly total = input(0);
  readonly page = input(1);
  readonly firstTrackPage = input<Observable<Page<Track>>>();
  protected readonly open = signal(false);
  protected readonly availableHeight = signal(0);
  private readonly injector = inject(Injector);
  private readonly anchor = viewChild.required<ElementRef<HTMLElement>>('anchor');
  private readonly trigger = viewChild.required<ElementRef<HTMLButtonElement>>('trigger');
  private readonly closeButton = viewChild<ElementRef<HTMLButtonElement>>('closeButton');

  constructor() {
    effect(cleanup => {
      if (!this.open()) return;
      const anchor = this.anchor().nativeElement;
      const doc = anchor.ownerDocument;
      const rail = anchor.closest<HTMLElement>('.edition-rail-left');
      const viewport = anchor.closest<HTMLElement>('#main-content');
      const update = () => this.measure();
      const observer = new ResizeObserver(update);
      for (const element of [anchor, rail, viewport]) if (element) observer.observe(element);
      doc.addEventListener('scroll', update, { capture: true, passive: true });
      cleanup(() => {
        observer.disconnect();
        doc.removeEventListener('scroll', update, true);
      });
    });
  }

  private measure(): number {
    const anchor = this.anchor().nativeElement;
    const rail = anchor.closest('.edition-rail-left');
    const viewport = anchor.closest('#main-content');
    const bottom = Math.min(rail?.getBoundingClientRect().bottom ?? Infinity, viewport?.getBoundingClientRect().bottom ?? window.innerHeight);
    const height = Math.max(0, Math.floor(bottom - anchor.getBoundingClientRect().top - 10));
    this.availableHeight.set(height);
    return height;
  }

  protected show(): void {
    if (this.measure() < 156) {
      this.anchor().nativeElement.scrollIntoView({ block: 'start', inline: 'nearest' });
      this.measure();
    }
    this.open.set(true);
    afterNextRender(() => this.closeButton()?.nativeElement.focus({ preventScroll: true }), { injector: this.injector });
  }

  protected hide(): void {
    this.open.set(false);
    afterNextRender(() => this.trigger().nativeElement.focus({ preventScroll: true }), { injector: this.injector });
  }

  protected escape(event: Event): void {
    if (!this.open()) return;
    event.stopPropagation();
    this.hide();
  }
  protected readonly pageParams = computed(() => this.page() > 1 ? { tracks: this.page() } : {});
}
