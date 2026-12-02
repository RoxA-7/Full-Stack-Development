import { isContinentalMarket, releaseMarketView } from './release-market';

it('uses the same view for known aliases without changing the displayed label', () => {
  expect(releaseMarketView(' USA ')).toEqual(releaseMarketView('US'));
  expect(releaseMarketView('US')).not.toBeNull();
  expect(releaseMarketView('United  Kingdom')).toEqual(releaseMarketView('UK'));
  expect(releaseMarketView('UK')).not.toBeNull();
});

it('supports exact continental labels, including the far side of the antimeridian in Asia', () => {
  for (const label of ['Europe', 'Asia', 'Africa', 'North America', 'South America', 'Oceania']) {
    expect(isContinentalMarket(label)).toBe(true);
    expect(releaseMarketView(label)).not.toBeNull();
  }
  expect(releaseMarketView(' Asia ')).toEqual([[24, -12], [192, 82]]);
  expect(isContinentalMarket('United Kingdom')).toBe(false);
});

it('does not infer an overview for composite, historical or missing labels', () => {
  for (const label of ['UK & Europe', 'Worldwide', 'US & Canada', 'USSR', '__proto__', null]) {
    expect(releaseMarketView(label)).toBeNull();
  }
});
