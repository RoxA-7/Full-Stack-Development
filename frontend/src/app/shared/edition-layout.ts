import { Component, DestroyRef, ElementRef, afterNextRender, computed, effect, inject, input, signal, viewChild } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import type { Observable } from 'rxjs';
import { artistText, Page, Release, Track } from '../core/catalogue-api';
import { documentedPressing } from '../core/release-geography';
import { EditionArchiveContext } from './edition-archive-context';
import { RecentEditions } from '../core/recent-editions';
import { Session } from '../core/session';
import { EditionExplore } from './edition-explore';
import { EditionMarketStats } from './edition-market-stats';
import { EditionTrackProfile } from './edition-track-profile';
import { EditionTrackIndex } from './edition-track-index';
import { EditionReference } from './edition-reference';
import { ArchiveDialog } from './archive-dialog';
import { EditionTrackLists } from './edition-track-lists';
import { FavoriteEditionButton } from './favorite-edition';
import { ReleaseMarketMap } from './release-market-map';
import { MarketTools } from './market-tools';

/** Shared edition rails; the routed page supplies only the centre content. */
@Component({
  selector: 'app-edition-layout',
  imports: [RouterLink, ReleaseMarketMap, EditionReference, FavoriteEditionButton, ArchiveDialog, EditionTrackLists, EditionTrackIndex, EditionExplore, EditionMarketStats, EditionTrackProfile, EditionArchiveContext, MarketTools],
  templateUrl: './edition-layout.html',
  styleUrl: './edition-layout.css',
})
export class EditionLayout {
  /** The edition under discussion or displayed in the centre. */
  readonly release = input.required<Release>();
  /** Show shortcuts appropriate to the projected centre content. */
  readonly mode = input<'release' | 'discussion'>('release');
  readonly navigationState = input<Record<string, unknown>>({});
  readonly currentTrack = input<Track>();
  readonly trackPage = input(1);
  /** Optional first-page read owned by the current release table. */
  readonly firstTrackPage = input<Observable<Page<Track>>>();
  protected readonly pendingTrack = signal<Track | null>(null);
  protected readonly archiveDate = computed(() => {
    const { released, year } = this.release();
    const recorded = released?.trim();
    if (recorded) {
      const yearOnly = /^(\d{4})(?:-00(?:-00)?)?$/.exec(recorded);
      if (yearOnly) return { value: yearOnly[1], precision: 'Year only' };
      const monthOnly = /^(\d{4}-(?:0[1-9]|1[0-2]))(?:-00)?$/.exec(recorded);
      return monthOnly ? { value: monthOnly[1], precision: 'Month only' } : { value: recorded, precision: null };
    }
    return year == null ? null : { value: String(year), precision: 'Year only' };
  });
  private readonly references = viewChild.required<ArchiveDialog>('references');
  private readonly discovery = viewChild<ElementRef<HTMLElement>>('discovery');
  private readonly playlist = viewChild<ArchiveDialog>('playlist');
  private readonly centre = viewChild<ElementRef<HTMLElement>>('centre');
  private readonly destroy = inject(DestroyRef);
  protected readonly sectionAhead = signal(false);
  protected readonly sectionAway = signal(false);
  protected readonly sectionLabel = computed(() => this.mode() === 'release' ? 'Edition overview' : 'Discussion');
  protected readonly sectionAction = computed(() => {
    const section = this.mode() === 'release' ? 'overview' : 'discussion';
    return this.sectionAhead() ? `Jump to ${section}` : `Back to ${section}`;
  });
  protected readonly artists = artistText;
  protected readonly pressing = documentedPressing;
  protected readonly account = inject(Session).account;

  constructor() {
    const route = inject(ActivatedRoute);
    const recent = inject(RecentEditions);
    effect(() => recent.record(this.release()));
    afterNextRender(() => {
      if (this.mode() === 'release' && route.snapshot.fragment === 'tracks-heading') this.jump('tracks-heading');
      const centre = this.centre()?.nativeElement;
      const target = this.contextSection();
      if (!centre || !target) return;
      const root = centre.closest<HTMLElement>('#main-content');
      const update = () => {
        const bounds = (getComputedStyle(centre).overflowY === 'auto' ? centre : root ?? centre).getBoundingClientRect();
        const rect = target.getBoundingClientRect();
        this.sectionAhead.set(rect.top >= bounds.bottom - 6);
        this.sectionAway.set(rect.top < bounds.top - 16 || this.sectionAhead());
      };
      const observer = new ResizeObserver(update);
      observer.observe(centre);
      observer.observe(target);
      centre.addEventListener('scroll', update, { passive: true });
      root?.addEventListener('scroll', update, { passive: true });
      this.destroy.onDestroy(() => {
        observer.disconnect();
        centre.removeEventListener('scroll', update);
        root?.removeEventListener('scroll', update);
      });
      update();
    });
  }

  /** Open the playlist picker without changing the release or discussion route. */
  openTrackLists(track: Track): void {
    if (!this.account()) return;
    this.pendingTrack.set(track);
    this.playlist()?.open();
  }

  /** Move both scroll and keyboard focus to the requested section. */
  protected jump(id: string): void {
    this.focusSection(this.centre()?.nativeElement.querySelector<HTMLElement>(`#${id}`));
  }

  private contextSection(): HTMLElement | null | undefined {
    return this.centre()?.nativeElement.querySelector<HTMLElement>(this.mode() === 'release' ? '#edition-overview' : '#edition-discussion');
  }

  protected returnToContext(): void {
    const section = this.contextSection();
    section?.querySelector<HTMLElement>('[tabindex="-1"]')?.focus({ preventScroll: true });
    section?.scrollIntoView({ block: 'start', inline: 'nearest' });
  }

  protected jumpToReferences(): void { this.references().open(); }

  protected discoveryTitle(): HTMLElement | null | undefined {
    const root = this.discovery()?.nativeElement;
    const mobile = root?.querySelector<HTMLElement>('#edition-explore-mobile');
    if (mobile?.getClientRects().length) {
      const details = mobile.closest('details');
      if (details) details.open = true;
      return mobile;
    }
    return root?.querySelector<HTMLElement>('#edition-explore-next');
  }

  protected focusSection(section: HTMLElement | null | undefined): void {
    section?.focus({ preventScroll: true });
    section?.scrollIntoView({ block: 'start' });
  }
}
