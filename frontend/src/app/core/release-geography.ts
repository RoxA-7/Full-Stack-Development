import { Release } from './catalogue-api';

/** Only exact, current single-market labels can select a flag asset. */
const MARKET_FLAGS: Readonly<Record<string, string>> = {
  australia: 'au', austria: 'at', belgium: 'be', brazil: 'br', canada: 'ca', china: 'cn',
  denmark: 'dk', finland: 'fi', france: 'fr', germany: 'de', greece: 'gr', ireland: 'ie',
  italy: 'it', jamaica: 'jm', japan: 'jp', mexico: 'mx', netherlands: 'nl', 'new zealand': 'nz',
  norway: 'no', poland: 'pl', portugal: 'pt', russia: 'ru', spain: 'es', sweden: 'se',
  switzerland: 'ch', venezuela: 've',
  uk: 'gb', 'u.k.': 'gb', 'united kingdom': 'gb', gb: 'gb',
  us: 'us', 'u.s.': 'us', usa: 'us', 'u.s.a.': 'us', 'united states': 'us', 'united states of america': 'us',
  'hong kong': 'cn', 'hong kong sar': 'cn', 'hong kong, china': 'cn', hk: 'cn', 香港: 'cn',
  macau: 'cn', macao: 'cn', 'macau sar': 'cn', 'macao sar': 'cn', 'macau, china': 'cn', 'macao, china': 'cn', mo: 'cn', 澳门: 'cn', 澳門: 'cn',
  taiwan: 'cn', 'taiwan, province of china': 'cn', tw: 'cn', 台湾: 'cn', 臺灣: 'cn', 台灣: 'cn',
};

/** Presentational only: the original release market remains the search/filter value. */
export function releaseFlagCode(value: string | null | undefined): string | null {
  const label = value?.trim().toLowerCase().replace(/\s+/g, ' ') ?? '';
  return Object.hasOwn(MARKET_FLAGS, label) ? MARKET_FLAGS[label] : null;
}

/** Explicit pressing evidence, independently of the distribution-market label. */
export interface PressingLocation {
  country: string;
  plant: string;
  evidenceUrl: string;
}

/** Curated by exact Discogs release ID, not artist, album title, label or market. */
const VERIFIED_PRESSINGS: Readonly<Partial<Record<number, PressingLocation>>> = {
  37006: {
    country: 'United States', plant: 'Columbia · Santa Maria, California',
    evidenceUrl: 'https://vinylscannerapp.com/vinyl/miles-davis/bitches-brew/37006',
  },
};

export function documentedPressing(edition: Pick<Release, 'discogs_release_id'>): PressingLocation | null {
  return edition.discogs_release_id ? VERIFIED_PRESSINGS[edition.discogs_release_id] ?? null : null;
}