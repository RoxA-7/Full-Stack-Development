import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { PlaceSearchApi, weatherCityLabel } from './place-search';
import { RecordShop, ShopToolsApi } from './shop-tools-api';

let http: HttpTestingController;
let api: ShopToolsApi;
beforeEach(() => {
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  http = TestBed.inject(HttpTestingController);
  api = TestBed.inject(ShopToolsApi);
});
afterEach(() => http.verify());

const city = { id: 1796236, name: 'Shanghai', latitude: 31.22, longitude: 121.46, timezone: 'Asia/Shanghai' };
const shop: RecordShop = { id: 'node/12', name: 'Vinyl Shop', latitude: 31.25, longitude: 121.45, vinylListed: true, mapUrl: 'https://www.openstreetmap.org/node/12' };

it('keeps region and country for distinct same-name cities', () => {
  TestBed.inject(PlaceSearchApi).searchCities(' 上海 ').subscribe(result => {
    expect(result.map(weatherCityLabel)).toEqual(['Shanghai, Shanghai Municipality, China', 'Shanghai, Alabama, United States']);
  });
  const request = http.expectOne(req => req.url === 'https://geocoding-api.open-meteo.com/v1/search');
  expect(request.request.params.get('name')).toBe('上海');
  expect(request.request.params.has('countryCode')).toBe(false);
  request.flush({ results: [{ ...city, admin1: 'Shanghai Municipality', country: 'China' },
    { ...city, id: 2, admin1: 'Alabama', country: 'United States' }, { ...city, id: 3, latitude: 180 }] });
});

it('bounds the shop query and distinguishes explicit vinyl tags from unknown stock', () => {
  api.shops(city).subscribe(results => {
    expect(results[0]).toEqual(shop);
    expect(results[1].vinylListed).toBe(false);
  });
  const request = http.expectOne(req => req.url === 'https://overpass-api.de/api/interpreter');
  expect(request.request.params.get('data')).toContain('around:8000,31.22000,121.46000');
  request.flush({ elements: [{ type: 'way', id: 5, center: { lat: 31.24, lon: 121.44 }, tags: { name: 'Music Shop' } },
    { type: 'node', id: 12, lat: 31.25, lon: 121.45, tags: { name: shop.name, music: 'cd;vinyl' } }] });
});

it('uses the backup Overpass endpoint when the primary is unavailable', () => {
  api.shops(city).subscribe(results => expect(results).toEqual([shop]));
  http.expectOne(req => req.url === 'https://overpass-api.de/api/interpreter').flush({}, { status: 503, statusText: 'Unavailable' });
  http.expectOne(req => req.url === 'https://overpass.private.coffee/api/interpreter').flush({ elements: [
    { type: 'node', id: 12, lat: shop.latitude, lon: shop.longitude, tags: { name: shop.name, music: 'vinyl' } },
  ] });
});

it('keeps documented fallback shops separate for the two Londons', () => {
  for (const [id, expected] of [[2643743, 'Sister Ray'], [6058560, 'Grooves Records · Downtown']] as const) {
    api.shops({ ...city, id, name: 'London' }).subscribe(results => {
      expect(results[0].name).toBe(expected);
      expect(results[0].reference).toMatch(/^https:\/\//);
    });
    http.expectOne(req => req.url === 'https://overpass-api.de/api/interpreter').flush({}, { status: 503, statusText: 'Unavailable' });
  }
  http.expectNone(req => req.url.includes('private.coffee'));
});

it('uses exact shop coordinates and reads current temperature rather than historical weather', () => {
  api.currentWeather(shop).subscribe(weather => expect(weather).toMatchObject({ temperature: 0, feelsLike: -2.5, precipitation: 0, wind: 12.4 }));
  const request = http.expectOne(req => req.url === 'https://api.open-meteo.com/v1/forecast');
  expect(request.request.params.get('longitude')).toBe('121.45');
  expect(request.request.params.has('start_date')).toBe(false);
  expect(request.request.params.get('current')).toContain('apparent_temperature,precipitation,wind_speed_10m');
  request.flush({ current: { temperature_2m: 0, weather_code: 0, time: '2026-12-02T12:00', apparent_temperature: -2.5, precipitation: 0, wind_speed_10m: 12.4 } });
});

it('checks the quoted pair and uses no provider request for the same currency', () => {
  api.rate('GBP', 'CNY').subscribe(result => expect(result).toEqual({ rate: 8.5, date: '2026-12-02' }));
  const request = http.expectOne(req => req.url === 'https://api.frankfurter.dev/v2/rates');
  expect(request.request.params.get('quotes')).toBe('CNY');
  request.flush([{ base: 'USD', quote: 'CNY', rate: 7 }, { base: 'GBP', quote: 'CNY', rate: 8.5, date: '2026-12-02' }]);
  api.rate('GBP', 'GBP').subscribe(result => expect(result).toEqual({ rate: 1, date: null }));
  http.expectNone(req => req.url.includes('frankfurter'));
});
