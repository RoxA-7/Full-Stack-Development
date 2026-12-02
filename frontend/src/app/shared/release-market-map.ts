import { Component, ElementRef, computed, effect, input, output, signal, viewChild } from '@angular/core';
import { PressingLocation, releaseFlagCode } from '../core/release-geography';
import { isContinentalMarket, releaseMarketView } from '../core/release-market';
import { CountryFlag } from './country-flag';
import { mountArchiveMap } from './mount-archive-map';

/** Public OpenFreeMap style. The SDK and map requests are deferred until explicitly opened. */
const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/positron';

/** An optional country or continent overview. The original market label remains available without WebGL or network. */
@Component({
  selector: 'app-release-market-map',
  imports: [CountryFlag],
  templateUrl: './release-market-map.html',
  styleUrl: './release-market-map.css',
})
export class ReleaseMarketMap {
  /** The release market label from Discogs or the local catalogue. */
  readonly market = input.required<string | null>();
  readonly pressing = input<PressingLocation | null>();
  readonly summaryOnly = input(false);
  readonly openMap = input(false);
  readonly overviewRequested = output<HTMLButtonElement>();
  protected readonly flagCode = releaseFlagCode;
  protected readonly label = computed(() => this.market()?.trim() || null);
  protected readonly bounds = computed(() => releaseMarketView(this.label()));
  protected readonly continental = computed(() => isContinentalMarket(this.label()));
  private readonly toggled = signal(false);
  protected readonly showing = computed(() => this.openMap() || this.toggled());
  protected readonly state = signal<'loading' | 'ready' | 'unavailable'>('loading');
  private readonly canvas = viewChild<ElementRef<HTMLElement>>('canvas');

  constructor() {
    effect(onCleanup => {
      const container = this.canvas()?.nativeElement;
      const bounds = this.bounds();
      const continental = this.continental();
      if (!this.showing() || !container || !bounds) return;
      this.state.set('loading');
      onCleanup(mountArchiveMap(container, {
        style: BASEMAP_STYLE, bounds, fitBoundsOptions: { padding: 16, animate: false },
        interactive: false, attributionControl: false, renderWorldCopies: continental,
      }, {
        ready: () => this.state.set('ready'),
        unavailable: () => this.state.set('unavailable'),
      }));
    });
  }

  protected toggle(): void {
    if (!this.showing()) this.state.set('loading');
    this.toggled.update(value => !value);
  }
}
