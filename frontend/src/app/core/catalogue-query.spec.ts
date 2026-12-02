import { FormControl, FormGroup } from '@angular/forms';
import { convertToParamMap } from '@angular/router';
import { activeCatalogueFacets, catalogueParams, DEFAULT_QUERY, readCatalogueQuery, withoutCatalogueFacet, yearRangeValidator } from './catalogue-query';

describe('catalogue query state', () => {
  it('retains equivalent multi-filter state in shareable URLs', () => {
    const query = readCatalogueQuery(convertToParamMap({ q: '  AC/DC  ', genre: 'Rock', style: 'Hard Rock', country: 'UK', year_min: '1970', year_max: '1989', sort: 'year', direction: 'desc', page: '2' }));
    const params = catalogueParams(query);
    expect(params).toEqual({ q: 'AC/DC', genre: 'Rock', style: 'Hard Rock', country: 'UK', year_min: '1970', year_max: '1989', sort: 'year', direction: 'desc', page: 2 });
  });

  it('falls back to defaults for reversed years, unsupported sorting and oversized page', () => {
    expect(readCatalogueQuery(convertToParamMap({ year_min: '2000', year_max: '1970', sort: 'name', direction: 'up', page: '1000001' }))).toEqual(DEFAULT_QUERY);
    expect(catalogueParams(DEFAULT_QUERY)).toEqual({});
  });

  it('shows committed filters and clears only the chosen facet while returning to page one', () => {
    const query = { ...DEFAULT_QUERY, q: 'Blondie', country: 'UK', genre: 'Rock', style: 'New Wave', year_min: '1970', year_max: '1979', page: 3 };
    expect(activeCatalogueFacets(query).map(facet => facet.value)).toEqual(['UK', 'Rock', 'New Wave', '1970–1979']);
    expect(withoutCatalogueFacet(query, 'country')).toEqual({ ...query, country: '', page: 1 });
    expect(withoutCatalogueFacet(query, 'years')).toEqual({ ...query, year_min: '', year_max: '', page: 1 });
    expect(activeCatalogueFacets({ ...DEFAULT_QUERY, year_max: '1989' })[0].value).toBe('Through 1989');
  });

  it('distinguishes an invalid year from a reversed valid range', () => {
    const form = new FormGroup({ year_min: new FormControl('never'), year_max: new FormControl('1984') }, { validators: yearRangeValidator });
    expect(form.errors).toEqual({ invalidYear: true });
    form.controls.year_min.setValue('2000');
    expect(form.errors).toEqual({ yearOrder: true });
    form.controls.year_min.setValue('');
    expect(form.errors).toBeNull();
  });
});
