import type { LngLatBoundsLike } from 'maplibre-gl';

/** Approximate country views for common Discogs market labels, not manufacture locations. */
const MARKET_VIEWS: Readonly<Record<string, LngLatBoundsLike>> = {
  us: [[-130, 22], [-65, 51]], uk: [[-9, 49], [2.5, 59.5]], germany: [[5, 46], [16, 56]],
  netherlands: [[3, 50.5], [7.5, 54]], france: [[-6, 41], [10, 52]],
  canada: [[-142, 41.5], [-51, 74]], belgium: [[2.5, 49.2], [7, 52]],
  sweden: [[10, 55], [25, 70]], brazil: [[-75, -35], [-33, 6]], italy: [[6, 36], [19, 48]],
  finland: [[19, 59], [32, 71]], japan: [[128, 30], [147, 46]], spain: [[-10, 35], [5, 44]],
  denmark: [[7.5, 54], [16, 58]], portugal: [[-10, 36.8], [-5.8, 42.5]],
  austria: [[9, 46], [18, 49.5]], switzerland: [[5.5, 45.5], [11, 48]],
  australia: [[111, -44], [155, -9]], ireland: [[-11, 51], [-5, 56]], jamaica: [[-79, 17.3], [-75.8, 19]],
  norway: [[4, 57], [32, 72]], greece: [[19, 34], [30, 42]], china: [[73, 18], [135, 54]],
};

/** Approximate continental overview extents; longitudes beyond 180° keep the Pacific edge intact. */
const CONTINENT_VIEWS: Readonly<Record<string, LngLatBoundsLike>> = {
  europe: [[-32, 34], [69, 83]], asia: [[24, -12], [192, 82]], africa: [[-26, -48], [61, 39]],
  'north america': [[-190, 5], [-11, 84]], 'south america': [[-92, -57], [-32, 14]],
  oceania: [[110, -55], [251, 30]],
};

/** Normalize only for matching. Original archive labels still drive display, links and counts. */
function labelKey(value: string | null): string {
  return value?.trim().toLowerCase().replace(/\s+/g, ' ') ?? '';
}

export function isContinentalMarket(value: string | null): boolean {
  return Object.hasOwn(CONTINENT_VIEWS, labelKey(value));
}

/** Missing, historical and composite markets do not receive an inferred view. */
export function releaseMarketView(value: string | null): LngLatBoundsLike | null {
  const label = labelKey(value);
  if (Object.hasOwn(CONTINENT_VIEWS, label)) return CONTINENT_VIEWS[label];
  const canonical = ['usa', 'united states', 'united states of america'].includes(label) ? 'us' : label === 'united kingdom' ? 'uk' : label;
  return Object.hasOwn(MARKET_VIEWS, canonical) ? MARKET_VIEWS[canonical] : null;
}
