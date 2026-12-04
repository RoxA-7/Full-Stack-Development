import { DOCUMENT } from '@angular/common';
import { Component, computed, DestroyRef, effect, ElementRef, inject, input, signal, viewChildren } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Params, RouterLink } from '@angular/router';
import { artistText, CatalogueApi } from '../../core/catalogue-api';
import { EditionReference } from '../../shared/edition-reference';
import { ReleaseCover } from '../../shared/release-cover';
import { ReleaseMarketMap } from '../../shared/release-market-map';
import { CrateMarketProfile } from './crate-market-profile';

const PICK_INTERVAL_MS = 7_000;

/** A rotating edition picker. The active sleeve links to real catalogue data. */
@Component({
  selector: 'app-record-crate',
  imports: [RouterLink, ReleaseMarketMap, EditionReference, CrateMarketProfile, ReleaseCover],
  templateUrl: './record-crate.html',
  styleUrl: './record-crate.css',
})
export class RecordCrate {
  readonly catalogueQuery = input<Params>({});
  protected readonly tabs = ['Picks', 'Links', 'Market'] as const;
  protected readonly activeTab = signal<(typeof this.tabs)[number]>('Picks');
  private readonly tabButtons = viewChildren<ElementRef<HTMLButtonElement>>('crateTab');
  private readonly panes = viewChildren<ElementRef<HTMLElement>>('cratePane');

  protected moveTab(event: KeyboardEvent): void {
    const position = this.tabs.indexOf(this.activeTab());
    const last = this.tabs.length - 1;
    let next: number;
    switch (event.key) {
      case 'ArrowLeft': next = position === 0 ? last : position - 1; break;
      case 'ArrowRight': next = position === last ? 0 : position + 1; break;
      case 'Home': next = 0; break;
      case 'End': next = last; break;
      default: return;
    }
    event.preventDefault();
    this.activeTab.set(this.tabs[next]);
    this.tabButtons()[next]?.nativeElement.focus();
  }
  protected readonly catalogueHistory = computed(() => ({ catalogueOrigin: { query: this.catalogueQuery() } }));
  protected readonly picks = toSignal(inject(CatalogueApi).crate());
  protected readonly index = signal(0);
  protected readonly expanded = signal(false);
  protected readonly hovered = signal(false);
  protected readonly focusInside = signal(false);
  private readonly desktop = signal(false);
  private readonly motionAllowed = signal(false);
  protected readonly rotating = computed(() => this.activeTab() === 'Picks' && (this.desktop() || this.expanded())
    && this.motionAllowed() && !this.hovered() && !this.focusInside() && (this.picks()?.length ?? 0) > 1);
  protected readonly active = computed(() => this.picks()?.[this.index()]);
  protected readonly artists = artistText;
  protected readonly market = computed(() => {
    const label = this.active()?.country?.trim();
    return label && label.length <= 120 ? label : null;
  });

  constructor() {
    const document = inject(DOCUMENT);
    const destroy = inject(DestroyRef);
    const viewport = document.defaultView?.matchMedia?.('(min-width: 1200px)');
    const reducedMotion = document.defaultView?.matchMedia?.('(prefers-reduced-motion: reduce)');
    const syncEnvironment = () => {
      this.desktop.set(viewport?.matches === true);
      this.motionAllowed.set(document.visibilityState === 'visible' && !reducedMotion?.matches);
    };
    syncEnvironment();
    document.addEventListener('visibilitychange', syncEnvironment);
    viewport?.addEventListener('change', syncEnvironment);
    reducedMotion?.addEventListener('change', syncEnvironment);
    destroy.onDestroy(() => {
      document.removeEventListener('visibilitychange', syncEnvironment);
      viewport?.removeEventListener('change', syncEnvironment);
      reducedMotion?.removeEventListener('change', syncEnvironment);
    });

    effect(cleanup => {
      if (!this.rotating()) return;
      const next = (this.index() + 1) % (this.picks()?.length ?? 1);
      const timer = setTimeout(() => {
        if (this.rotating()) this.index.set(next);
      }, PICK_INTERVAL_MS);
      cleanup(() => clearTimeout(timer));
    });
  }

  protected leaveFocus(event: FocusEvent): void {
    const crate = event.currentTarget as HTMLElement;
    if (!crate.contains(event.relatedTarget as Node | null)) this.focusInside.set(false);
  }

  protected flip(step: number): void {
    const length = this.picks()?.length ?? 0;
    if (length < 2) return;
    this.index.update(index => (index + step + length) % length);
    const pane = this.panes()[this.tabs.indexOf(this.activeTab())]?.nativeElement;
    if (pane) pane.scrollTop = 0;
  }
}
