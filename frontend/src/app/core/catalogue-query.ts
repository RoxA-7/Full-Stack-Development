import { AbstractControl, ValidationErrors } from '@angular/forms';
import { ParamMap, Params } from '@angular/router';

/** Supported server-side catalogue ordering keys. */
export const SORT_OPTIONS = ['title', 'year', 'country'] as const;
/** One of the sort keys allowed by the catalogue. */
type Sort = typeof SORT_OPTIONS[number];
/** Direction of the selected ordering. */
type Direction = 'asc' | 'desc';

/** Committed search, filter and pagination state. */
export interface CatalogueQuery {
  /** Partial match across titles and artist credits. */
  q: string;
  /** Exact genre label. */
  genre: string;
  /** Exact style label. */
  style: string;
  /** Exact country label. */
  country: string;
  /** Inclusive minimum year or blank. */
  year_min: string;
  /** Inclusive maximum year or blank. */
  year_max: string;
  /** Active server-side sort column. */
  sort: Sort;
  /** Active sorting direction. */
  direction: Direction;
  /** Active page, starting at one. */
  page: number;
}

/** Committed state for a cleared search. */
export const DEFAULT_QUERY: CatalogueQuery = {
  q: '', genre: '', style: '', country: '', year_min: '', year_max: '',
  sort: 'title', direction: 'asc', page: 1,
};

/** Year input is optional, but must agree with the API's integer range when present. */
export function validYear(value: string): boolean {
  return value === '' || (/^\d{4}$/.test(value) && +value >= 1800 && +value <= 2100);
}

/** Check both year fields and their relative ordering together. */
export function yearRangeValidator(control: AbstractControl): ValidationErrors | null {
  const lower = `${control.get('year_min')?.value ?? ''}`.trim();
  const upper = `${control.get('year_max')?.value ?? ''}`.trim();
  if (!validYear(lower) || !validYear(upper)) return { invalidYear: true };
  return lower && upper && +lower > +upper ? { yearOrder: true } : null;
}

/** Treat shareable URL state as untrusted input and canonicalize it before calling the API. */
export function readCatalogueQuery(params: ParamMap): CatalogueQuery {
  const text = (key: string) => (params.get(key) ?? '').trim().slice(0, 120);
  const lower = text('year_min');
  const upper = text('year_max');
  const reversed = lower && upper && validYear(lower) && validYear(upper) && +lower > +upper;
  const sort = SORT_OPTIONS.find(option => option === params.get('sort')) ?? 'title';
  return {
    q: text('q'), genre: text('genre'), style: text('style'), country: text('country'),
    year_min: validYear(lower) && !reversed ? lower : '',
    year_max: validYear(upper) && !reversed ? upper : '',
    sort, direction: params.get('direction') === 'desc' ? 'desc' : 'asc',
    page: readPage(params.get('page')),
  };
}

/** Fall back to page one for malformed or out-of-bounds links. */
export function readPage(raw: string | null): number {
  const page = raw && /^\d{1,7}$/.test(raw) ? Number(raw) : 1;
  return page >= 1 && page <= 1_000_000 ? page : 1;
}

export type CatalogueFacet = 'country' | 'genre' | 'style' | 'years';

/** Only committed facets appear; one chip represents the whole year range. */
export function activeCatalogueFacets(query: CatalogueQuery): { key: CatalogueFacet; label: string; value: string }[] {
  const years = query.year_min && query.year_max ? `${query.year_min}–${query.year_max}`
    : query.year_min ? `From ${query.year_min}` : query.year_max ? `Through ${query.year_max}` : '';
  return ([
    { key: 'country', label: 'Market', value: query.country }, { key: 'genre', label: 'Genre', value: query.genre },
    { key: 'style', label: 'Style', value: query.style }, { key: 'years', label: 'Years', value: years },
  ] satisfies { key: CatalogueFacet; label: string; value: string }[]).filter(item => !!item.value);
}

/** Clearing one facet retains search, sort and all unrelated filters, and starts at page one. */
export function withoutCatalogueFacet(query: CatalogueQuery, key: CatalogueFacet): CatalogueQuery {
  return key === 'years' ? { ...query, year_min: '', year_max: '', page: 1 } : { ...query, [key]: '', page: 1 };
}

/** Omit default and empty fields so URLs remain readable and stable. */
export function catalogueParams(query: CatalogueQuery): Params {
  return Object.fromEntries(Object.entries(query)
    .filter(([key, val]) => val !== DEFAULT_QUERY[key as keyof CatalogueQuery])
    .map(([key, val]) => [key, typeof val === 'string' ? val.trim() : val])
    .filter(([, val]) => val !== ''));
}
