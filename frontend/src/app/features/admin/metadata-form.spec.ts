import { FormBuilder } from '@angular/forms';
import { Release } from '../../core/catalogue-api';
import { artistRow, labelRow, metadataForm, populateMetadata, serializeMetadata } from './metadata-form';

const fb = new FormBuilder().nonNullable;

describe('release metadata editor', () => {
  it('serializes exactly the nine writable fields and explicitly represents blank metadata', () => {
    const form = metadataForm(fb);
    form.controls.title.setValue('  Record  ');
    form.controls.artists.at(0).controls.name.setValue('  Artist  ');
    form.controls.artists.push(artistRow(fb, { name: 'Guest', discogs_artist_id: 42 }));
    form.controls.labels.push(labelRow(fb, { name: 'Label', catalogue_number: 'A-001' }));
    form.controls.genres.setValue('Rock\n  Jazz  \n');
    expect(form.valid).toBe(true);
    expect(serializeMetadata(form)).toEqual({ title: 'Record', year: null, released: null, country: null, genres: ['Rock', 'Jazz'], styles: [],
      artists: [{ name: 'Artist' }, { name: 'Guest', discogs_artist_id: 42 }], formats: [{ name: 'Vinyl', quantity: null, descriptions: [], text: null }],
      labels: [{ name: 'Label', catalogue_number: 'A-001' }] });
  });

  it('rejects non-leap dates, year mismatch and case-insensitive duplicate list entries', () => {
    const form = metadataForm(fb);
    form.patchValue({ year: '2023', released: '2023-02-29' });
    expect(form.errors).toEqual({ invalidDate: true });
    form.controls.released.setValue('2024-02-29');
    expect(form.errors).toEqual({ yearMismatch: true });
    form.patchValue({ year: '2024', released: '2024-00-00', genres: 'Rock\nrock' });
    expect(form.errors).toBeNull();
    expect(form.controls.genres.errors).toEqual({ invalidList: true });
  });

  it('hydrates arrays without adding identifiers or child fields to the replacement', () => {
    const release: Release = { id: 'r1', discogs_release_id: 12, title: 'Release', artists: [{ name: 'Artist', discogs_artist_id: 43 }], year: 1984, released: '1984', country: 'UK', formats: [{ name: 'Vinyl', quantity: 2, descriptions: ['LP'], text: 'Blue' }], genres: [], styles: [], labels: [], track_count: 4 };
    const form = metadataForm(fb);
    populateMetadata(form, fb, release);
    form.controls.title.setValue('Retitled');
    const body = serializeMetadata(form);
    expect(body).not.toHaveProperty('id');
    expect(body).not.toHaveProperty('discogs_release_id');
    expect(body).not.toHaveProperty('track_count');
    expect(body.artists).toEqual(release.artists);
    expect(body.formats).toEqual(release.formats);
  });
});
