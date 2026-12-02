import { documentedPressing, releaseFlagCode } from './release-geography';

it('maps Hong Kong, Macau and Taiwan to the China flag asset without changing other single-market lookups', () => {
  for (const label of ['Hong Kong', 'hong  kong, china', 'Macau', 'Macao', 'Taiwan', '台灣']) {
    expect(releaseFlagCode(label)).toBe('cn');
  }
  expect(releaseFlagCode(' USA ')).toBe('us');
  expect(releaseFlagCode('UK')).toBe('gb');
});

it('leaves regional, historical, composite and missing labels without a flag', () => {
  for (const label of ['Europe', 'UK & Europe', 'Hong Kong & Macau', 'German Democratic Republic (GDR)', 'USSR', '__proto__', null]) {
    expect(releaseFlagCode(label)).toBeNull();
  }
});

it('uses evidence for one exact pressing without inferring it for nearby releases', () => {
  expect(documentedPressing({ discogs_release_id: 37006 })).toMatchObject({ country: 'United States', plant: expect.stringContaining('Santa Maria') });
  expect(documentedPressing({ discogs_release_id: 37007 })).toBeNull();
  expect(documentedPressing({ discogs_release_id: null })).toBeNull();
});
