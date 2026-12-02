import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable, of, timeout } from 'rxjs';

/** A user-selected reference point, not the release venue or pressing plant. */
export interface WeatherCity {
  id: number;
  name: string;
  region?: string;
  country?: string;
  latitude: number;
  longitude: number;
  timezone: string;
}

/** Normalize a city search typed by the visitor. */
export function citySearchTerm(value: string): string | null {
  const term = value.trim();
  return term.length >= 2 && term.length <= 80 ? term : null;
}

export function weatherCityLabel(city: WeatherCity): string {
  return [...new Set([city.name, city.region?.trim(), city.country?.trim()].filter(Boolean))].join(', ');
}

interface GeocodingResult {
  id?: number; name?: string; admin1?: string; country?: string;
  latitude?: number; longitude?: number; timezone?: string;
}

@Injectable({ providedIn: 'root' })
export class PlaceSearchApi {
  private readonly http = inject(HttpClient);

  /** Search by name globally. A result must have coordinates and a local time zone. */
  searchCities(value: string): Observable<WeatherCity[]> {
    const name = citySearchTerm(value);
    if (!name) return of([]);
    return this.http.get<{ results?: GeocodingResult[] }>('https://geocoding-api.open-meteo.com/v1/search', {
      params: { name, count: 8, language: 'en', format: 'json' },
    }).pipe(timeout(7500), map(reply => {
      const seen = new Set<number>();
      return (reply?.results ?? []).flatMap(row => {
        const { id, name, admin1, country, latitude, longitude, timezone } = row;
        if (typeof id !== 'number' || !Number.isSafeInteger(id) || seen.has(id) || !name?.trim()
            || typeof latitude !== 'number' || !Number.isFinite(latitude) || Math.abs(latitude) > 90
            || typeof longitude !== 'number' || !Number.isFinite(longitude) || Math.abs(longitude) > 180
            || !timezone?.trim()) return [];
        seen.add(id);
        return [{ id, name: name.trim(), region: admin1, country, latitude, longitude, timezone }];
      });
    }));
  }

}
