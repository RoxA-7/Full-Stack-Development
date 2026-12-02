import { afterRenderEffect, Component, ElementRef, effect, input, output, signal, viewChild } from '@angular/core';
import type { Map as MapLibreMap, Marker } from 'maplibre-gl';
import { weatherCityLabel, type WeatherCity } from '../core/place-search';
import type { RecordShop } from '../core/shop-tools-api';
import { mountArchiveMap } from './mount-archive-map';

const CITY_ZOOM = 11;
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty';

/** Shop locations overlay the city map, independently of the shop API's availability. */
@Component({
  selector: 'app-record-shop-map',
  template: `
    <section class="shop-map" aria-labelledby="shop-map-heading">
      <div class="shop-map-heading">
        <h4 id="shop-map-heading">City map · {{ cityLabel(city()) }}</h4>
        @if (state() === 'ready') {
          <div class="btn-group" role="group" aria-label="City map controls">
            <button type="button" class="btn btn-sm btn-outline-secondary" aria-label="Zoom out" (click)="zoom(-1)">−</button>
            <button type="button" class="btn btn-sm btn-outline-secondary" aria-label="Zoom in" (click)="zoom(1)">+</button>
            <button type="button" class="btn btn-sm btn-outline-secondary" (click)="reset()">Recenter</button>
          </div>
        }
      </div>
      <div class="shop-map-frame" [class.shop-map-frame-unavailable]="state() === 'unavailable'">
        <div #surface class="shop-map-canvas" [attr.aria-hidden]="state() !== 'ready' ? 'true' : null"></div>
        @if (state() === 'loading') { <p class="shop-map-message" role="status">Loading city map…</p> }
        @if (state() === 'unavailable') { <p class="shop-map-message" role="status">The embedded map is unavailable. Use the OpenStreetMap link below.</p> }
      </div>
      <p class="shop-map-credit">
        <a href="https://openfreemap.org/" target="_blank" rel="noopener noreferrer">OpenFreeMap</a> ·
        <a href="https://openmaptiles.org/" target="_blank" rel="noopener noreferrer">© OpenMapTiles</a> ·
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a>
      </p>
    </section>
  `,
  styles: `
    .shop-map-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: .35rem; margin-bottom: .35rem; }
    h4 { margin: 0; font: 700 1rem/1.2 var(--serif); }
    .shop-map-frame { position: relative; height: var(--shop-map-height, clamp(190px, 36vh, 320px)); overflow: hidden; border: 1px solid var(--line); background: #ede3d2; }
    .shop-map-frame-unavailable { height: auto; }
    .shop-map-canvas { position: absolute; inset: 0; }
    .shop-map-message { position: relative; margin: 0; padding: .55rem; font-size: .79rem; }
    .shop-map-credit { font-size: .69rem; color: var(--muted); margin: .25rem 0 0; }
  `,
})
export class RecordShopMap {
  readonly city = input.required<WeatherCity>();
  readonly shops = input<readonly RecordShop[]>([]);
  readonly selected = input<string | null>(null);
  readonly focusRequest = input<{ id: string } | null>(null);
  readonly shopChosen = output<RecordShop>();
  protected readonly state = signal<'loading' | 'ready' | 'unavailable'>('loading');
  protected readonly cityLabel = weatherCityLabel;
  private readonly surface = viewChild<ElementRef<HTMLElement>>('surface');
  private readonly engine = signal<{ map: MapLibreMap; marker: typeof Marker } | null>(null);
  private lastFocusRequest: { id: string } | null = null;

  constructor() {
    effect(onCleanup => {
      const city = this.city();
      const element = this.surface()?.nativeElement;
      if (!element) return;
      this.state.set('loading');
      this.engine.set(null);
      onCleanup(mountArchiveMap(element, {
        style: MAP_STYLE, center: [city.longitude, city.latitude], zoom: CITY_ZOOM,
        attributionControl: false, scrollZoom: false, dragRotate: false, pitchWithRotate: false, renderWorldCopies: false,
      }, {
        ready: (map, marker) => {
          map.getCanvas().setAttribute('aria-label', `Interactive map of ${city.name}. Use arrow keys to pan.`);
          this.engine.set({ map, marker });
          this.state.set('ready');
        },
        unavailable: () => this.state.set('unavailable'),
      }));
    });

    effect(onCleanup => {
      const renderer = this.engine();
      const shops = this.shops();
      const element = this.surface()?.nativeElement;
      if (!renderer || !element) return;
      const markers = shops.map((shop, i) => {
        const pin = element.ownerDocument.createElement('button');
        pin.type = 'button';
        pin.className = 'shop-map-pin';
        pin.dataset['shopId'] = shop.id;
        pin.textContent = String(i + 1);
        pin.setAttribute('aria-label', `Select map shop: ${shop.name}`);
        pin.title = shop.name;
        pin.addEventListener('click', () => this.shopChosen.emit(shop));
        return new renderer.marker({ element: pin }).setLngLat([shop.longitude, shop.latitude]).addTo(renderer.map);
      });
      onCleanup(() => markers.forEach(marker => marker.remove()));
    });

    effect(() => {
      const id = this.selected();
      this.shops();
      this.engine();
      this.surface()?.nativeElement.querySelectorAll<HTMLButtonElement>('.shop-map-pin').forEach(pin => {
        if (id && pin.dataset['shopId'] === id) pin.setAttribute('aria-current', 'true');
        else pin.removeAttribute('aria-current');
      });
    });

    // Locate can be requested before the map is ready. Wait for a rendered pin and a visible map.
    afterRenderEffect(() => {
      const request = this.focusRequest();
      if (!request || request === this.lastFocusRequest) return;
      const map = this.engine()?.map;
      const shop = this.shops().find(row => row.id === request.id);
      const surface = this.surface()?.nativeElement;
      if (!map || !shop || !surface) return;
      const pin = Array.from(surface.querySelectorAll<HTMLButtonElement>('.shop-map-pin'))
        .find(button => button.dataset['shopId'] === shop.id);
      if (!pin) return;
      this.lastFocusRequest = request;
      map.resize();
      map.jumpTo({ center: [shop.longitude, shop.latitude], zoom: Math.max(13, map.getZoom()) });
      pin.focus({ preventScroll: true });
    });
  }

  protected zoom(delta: number): void {
    const map = this.engine()?.map;
    if (map) map.jumpTo({ zoom: map.getZoom() + delta });
  }

  protected reset(): void {
    const city = this.city();
    this.engine()?.map.jumpTo({ center: [city.longitude, city.latitude], zoom: CITY_ZOOM });
  }
}
