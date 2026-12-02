import { DecimalPipe, Location } from '@angular/common';
import { afterNextRender, Component, computed, DestroyRef, ElementRef, inject, Injector, signal, viewChild } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import type { Subscription } from 'rxjs';
import { injectCatalogueOrigin } from '../../core/catalogue-origin';
import { citySearchTerm, PlaceSearchApi, WeatherCity, weatherCityLabel } from '../../core/place-search';
import { remote, remoteRequest, RemoteState } from '../../core/remote-state';
import { condition, RecordShop, ShopToolsApi, ShopWeather } from '../../core/shop-tools-api';
import { RecordShopMap } from '../../shared/record-shop-map';

/** Independent shop results and on-demand per-shop current weather. */
@Component({
  selector: 'app-shop-finder',
  imports: [DecimalPipe, RouterLink, RecordShopMap],
  templateUrl: './shop-finder.html',
  styleUrl: './shop-finder.css',
})
export class ShopFinder {
  private readonly places = inject(PlaceSearchApi);
  private readonly api = inject(ShopToolsApi);
  private readonly injector = inject(Injector);
  private readonly jobs = new Map<string, Subscription>();
  protected readonly suggestedCities = ['London', 'New York', 'Tokyo', 'Shanghai'];
  protected readonly term = signal('');
  protected readonly city = signal<WeatherCity | null>(null);
  protected readonly view = signal<'map' | 'list'>('map');
  protected readonly selected = signal<string | null>(null);
  protected readonly focusRequest = signal<{ id: string } | null>(null);
  protected readonly openWeather = signal<ReadonlySet<string>>(new Set());
  protected readonly weather = signal<ReadonlyMap<string, RemoteState<ShopWeather | null>>>(new Map());
  protected readonly cities = remoteRequest((name: string) => this.places.searchCities(name));
  protected readonly shops = remoteRequest((city: WeatherCity) => this.api.shops(city));
  protected readonly visibleShops = computed(() => {
    const result = this.shops.state();
    return result?.kind === 'ready' ? result.result : [];
  });
  protected readonly cityLabel = weatherCityLabel;
  protected readonly validTerm = citySearchTerm;
  protected readonly condition = condition;
  protected readonly origin = injectCatalogueOrigin();
  protected readonly back = this.backLink();
  private readonly list = viewChild<ElementRef<HTMLUListElement>>('shopList');

  constructor() { inject(DestroyRef).onDestroy(() => this.cancelWeather()); }

  private backLink(): string[] {
    const edition = inject(ActivatedRoute).snapshot.queryParamMap.get('edition');
    const history = inject(Location).getState() as Record<string, unknown> | null;
    const track: unknown = inject(Router).currentNavigation()?.extras.state?.['shopReturnTrack'] ?? history?.['shopReturnTrack'];
    if (!edition || !/^[a-f0-9]{24}$/.test(edition)) return ['/releases'];
    const path = ['/releases', edition];
    return typeof track === 'string' && /^[a-f0-9]{24}$/.test(track) ? [...path, 'tracks', track] : path;
  }

  protected editCity(value: string): void { this.term.set(value); this.cities.clear(); this.chooseCity(''); }

  protected search(): void {
    const name = citySearchTerm(this.term());
    if (!name || this.cities.state()?.kind === 'loading') return;
    this.chooseCity('');
    this.cities.run(name);
  }

  protected chooseCity(id: string): void {
    const state = this.cities.state();
    this.city.set(state?.kind === 'ready' ? state.result.find(city => String(city.id) === id) ?? null : null);
    this.shops.clear();
    this.cancelWeather();
    this.openWeather.set(new Set());
    this.weather.set(new Map());
    this.selected.set(null);
    this.focusRequest.set(null);
    this.showView('map');
  }

  protected showView(view: 'map' | 'list'): void {
    if (view === 'list') this.focusRequest.set(null);
    this.view.set(view);
  }

  protected findShops(): void {
    const city = this.city();
    if (!city || this.shops.state()?.kind === 'loading') return;
    this.showView('list');
    this.shops.run(city);
  }

  protected revealShop(shop: RecordShop): void {
    this.showView('list');
    this.selected.set(shop.id);
    afterNextRender(() => {
      const row = Array.from(this.list()?.nativeElement.querySelectorAll<HTMLElement>('li[data-shop-id]') ?? [])
        .find(element => element.dataset['shopId'] === shop.id);
      row?.focus({ preventScroll: true });
      row?.scrollIntoView({ block: 'nearest' });
    }, { injector: this.injector });
  }

  protected locate(shop: RecordShop): void {
    this.selected.set(shop.id);
    this.showView('map');
    this.focusRequest.set({ id: shop.id });
  }

  protected toggleWeather(shop: RecordShop): void {
    const next = new Set(this.openWeather());
    if (next.has(shop.id)) next.delete(shop.id);
    else {
      next.add(shop.id);
      if (!this.weather().has(shop.id)) this.loadWeather(shop);
    }
    this.openWeather.set(next);
  }

  protected loadWeather(shop: RecordShop): void {
    if (this.jobs.has(shop.id)) return;
    const job = remote(this.api.currentWeather(shop)).subscribe(state => {
      this.weather.update(previous => new Map(previous).set(shop.id, state));
    });
    if (!job.closed) {
      this.jobs.set(shop.id, job);
      job.add(() => this.jobs.delete(shop.id));
    }
  }

  private cancelWeather(): void { this.jobs.forEach(job => job.unsubscribe()); this.jobs.clear(); }

  protected mapSearch(city: WeatherCity): string {
    return `https://www.openstreetmap.org/#map=13/${city.latitude}/${city.longitude}`;
  }
}
