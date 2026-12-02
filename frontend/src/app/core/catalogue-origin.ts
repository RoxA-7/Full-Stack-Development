import { Location } from '@angular/common';
import { inject } from '@angular/core';
import { convertToParamMap, Params, Router } from '@angular/router';
import { catalogueParams, DEFAULT_QUERY, readCatalogueQuery } from './catalogue-query';

/** Local history state, not part of shareable release URLs. */
export interface CatalogueOrigin {
  query: Params;
  row?: string;
}

/** Recover only known catalogue fields; this state never supplies a navigation destination. */
export function readCatalogueOrigin(value: unknown): CatalogueOrigin | undefined {
  if (!value || typeof value !== 'object' || !('query' in value) || !value.query || typeof value.query !== 'object') return;
  const query: Params = {};
  for (const key of Object.keys(DEFAULT_QUERY)) {
    const entry = (value.query as Record<string, unknown>)[key];
    if (typeof entry === 'string' || typeof entry === 'number') query[key] = String(entry);
  }
  return {
    query: catalogueParams(readCatalogueQuery(convertToParamMap(query))),
    row: 'row' in value && typeof value.row === 'string' && /^[a-f0-9]{24}$/.test(value.row) ? value.row : undefined,
  };
}

/** During route activation read the incoming navigation, never the just-departed history entry. */
export function injectCatalogueOrigin(): CatalogueOrigin | undefined {
  const navigation = inject(Router).currentNavigation();
  const state = navigation ? navigation.extras.state : inject(Location).getState() as Record<string, unknown> | null;
  return readCatalogueOrigin(state?.['catalogueOrigin']);
}
