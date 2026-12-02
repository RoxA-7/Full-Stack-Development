import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { catchError, map, Observable, of, throwError, timeout } from 'rxjs';
import { WeatherCity } from './place-search';

export const CURRENCIES = ['GBP', 'USD', 'EUR', 'CNY', 'HKD', 'JPY', 'CAD', 'AUD', 'CHF', 'KRW', 'SGD', 'SEK', 'BRL', 'INR'] as const;
export type Currency = typeof CURRENCIES[number];
export interface RecordShop {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  vinylListed: boolean;
  mapUrl: string;
  reference?: string;
}
function verifiedShop(id: string, name: string, latitude: number, longitude: number, reference: string, osmPath?: string): RecordShop {
  return { id, name, latitude, longitude, vinylListed: true, reference,
    mapUrl: osmPath ? `https://www.openstreetmap.org/${osmPath}` : `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=18/${latitude}/${longitude}` };
}

// A small, sourced fallback. GeoNames IDs keep London (UK) and London (Ontario) separate.
const DOCUMENTED_SHOPS: Readonly<Partial<Record<number, readonly RecordShop[]>>> = {
  2643743: [
    verifiedShop('london-sister-ray', 'Sister Ray', 51.51444, -0.13571, 'https://sisterray.co.uk/pages/contact-us', 'node/13712090901'),
    verifiedShop('london-rough-trade-east', 'Rough Trade East', 51.52126, -0.07239, 'https://www.roughtrade.com/en-gb/stores/east-london', 'way/270424948'),
  ],
  6058560: [
    verifiedShop('ontario-grooves', 'Grooves Records · Downtown', 42.9846433, -81.2468651, 'https://www.groovesrecordstore.com/contact-grooves'),
  ],
};

interface Coordinates { lat?: number; lon?: number; }
interface MapElement extends Coordinates { type: string; id: number; center?: Coordinates; tags?: Record<string, string>; }
export interface ShopWeather {
  temperature: number; time: string; zone: string; code?: number;
  feelsLike?: number; precipitation?: number; wind?: number;
}
export interface ExchangeRate { rate: number; date: string | null; }

@Injectable({ providedIn: 'root' })
export class ShopToolsApi {
  private readonly http = inject(HttpClient);

  /** Search a bounded 8 km radius for named recorded-music shops, not sellers of a specific pressing. */
  shops(city: WeatherCity): Observable<RecordShop[]> {
    const query = `[out:json][timeout:6];nwr["shop"="music"]["name"](around:8000,${city.latitude.toFixed(5)},${city.longitude.toFixed(5)});out center 30;`;
    const documented = DOCUMENTED_SHOPS[city.id] ?? [];
    return this.requestShops('https://overpass-api.de/api/interpreter', query).pipe(
      catchError(error => documented.length || (error instanceof HttpErrorResponse && error.status === 429)
        ? throwError(() => error) : this.requestShops('https://overpass.private.coffee/api/interpreter', query)),
      map(shops => shops.length ? shops : [...documented]),
      catchError(error => documented.length ? of([...documented]) : throwError(() => error)),
    );
  }

  private requestShops(endpoint: string, query: string): Observable<RecordShop[]> {
    return this.http.get<{ elements?: MapElement[]; remark?: string }>(endpoint, { params: { data: query } }).pipe(timeout(6500), map(reply => {
      if (reply.remark && !reply.elements?.length) throw new Error('No complete map response');
      return (reply.elements ?? []).flatMap(row => {
        const name = row.tags?.['name']?.trim();
        const latitude = row.lat ?? row.center?.lat;
        const longitude = row.lon ?? row.center?.lon;
        if (!name || !['node', 'way', 'relation'].includes(row.type) || !Number.isSafeInteger(row.id) || row.id < 1
            || typeof latitude !== 'number' || !Number.isFinite(latitude) || Math.abs(latitude) > 90
            || typeof longitude !== 'number' || !Number.isFinite(longitude) || Math.abs(longitude) > 180) return [];
        const formats = row.tags?.['music']?.split(';').map(value => value.trim().toLowerCase());
        return [{ id: `${row.type}/${row.id}`, name, latitude, longitude, vinylListed: formats?.includes('vinyl') === true,
          mapUrl: `https://www.openstreetmap.org/${row.type}/${row.id}` }];
      }).sort((a, b) => Number(b.vinylListed) - Number(a.vinylListed)).slice(0, 12);
    }));
  }

  currentWeather(shop: RecordShop): Observable<ShopWeather | null> {
    return this.http.get<{ timezone_abbreviation?: string; current?: {
      temperature_2m?: number; time?: string; weather_code?: number; apparent_temperature?: number;
      precipitation?: number; wind_speed_10m?: number;
    } }>(
      'https://api.open-meteo.com/v1/forecast', { params: {
        latitude: shop.latitude, longitude: shop.longitude, current: 'temperature_2m,weather_code,apparent_temperature,precipitation,wind_speed_10m',
        temperature_unit: 'celsius', timezone: 'auto',
      } },
    ).pipe(timeout(7500), map(reply => {
      const data = reply.current;
      return data && typeof data.temperature_2m === 'number' && Number.isFinite(data.temperature_2m) && data.time
        ? { temperature: data.temperature_2m, time: data.time, zone: reply.timezone_abbreviation ?? '', code: data.weather_code,
          feelsLike: data.apparent_temperature, precipitation: data.precipitation, wind: data.wind_speed_10m } : null;
    }));
  }

  rate(from: Currency, to: Currency): Observable<ExchangeRate | null> {
    if (from === to) return of({ rate: 1, date: null });
    return this.http.get<{ date: string; base: string; quote: string; rate: number }[]>('https://api.frankfurter.dev/v2/rates', {
      params: { base: from, quotes: to },
    }).pipe(timeout(7500), map(rows => {
      const item = rows.find(row => row.base === from && row.quote === to && Number.isFinite(row.rate) && row.rate > 0);
      return item ? { rate: item.rate, date: item.date } : null;
    }));
  }
}

export function condition(code?: number): string {
  if (code === 0) return 'Clear';
  if (code !== undefined && code >= 1 && code <= 3) return 'Cloudy';
  if (code === 45 || code === 48) return 'Fog';
  if (code !== undefined && ((code >= 71 && code <= 77) || code === 85 || code === 86)) return 'Snow';
  if (code !== undefined && code >= 95 && code <= 99) return 'Thunderstorm';
  return code !== undefined && code >= 51 && code <= 82 ? 'Rain or drizzle' : 'Conditions not listed';
}