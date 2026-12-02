import { readCatalogueOrigin } from './catalogue-origin';

it('normalizes return filters and preserves an edition row without accepting an arbitrary destination', () => {
  const row = '0123456789abcdef01234567';
  expect(readCatalogueOrigin({ query: { q: ' A & B ', country: 'UK', page: 2, redirect: '/admin' }, row, url: '//other' }))
    .toEqual({ query: { q: 'A & B', country: 'UK', page: 2 }, row });
  expect(readCatalogueOrigin({ query: { page: '10000000' }, row: '#other' })).toEqual({ query: {}, row: undefined });
  expect(readCatalogueOrigin({ row })).toBeUndefined();
});
