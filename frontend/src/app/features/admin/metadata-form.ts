import { AbstractControl, NonNullableFormBuilder, ValidatorFn, Validators } from '@angular/forms';
import { ReleaseMetadata } from '../../core/admin-api';
import { Release } from '../../core/catalogue-api';
import { validYear } from '../../core/catalogue-query';

/** An artist credit from the read representation. */
type Artist = Release['artists'][number];
/** A format description from the read representation. */
type Format = Release['formats'][number];
/** A record label from the read representation. */
type Label = Release['labels'][number];
/** Normalize a textarea containing one entry per line. */
const labelRows = (value: string) => value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
/** Represent blank optional text as null in the write payload. */
const optional = (value: string) => value.trim() || null;

/** Validate trimmed text against the API's length and blank-field rules. */
export function cleanText(max: number, required = false): ValidatorFn {
  return control => {
    const raw = String(control.value ?? '');
    return (required && !raw.trim()) || raw.includes('\0') || Array.from(raw.trim()).length > max ? { invalidText: true } : null;
  };
}

/** Constrain the number, uniqueness and size of text-list entries. */
function stringList(max: number): ValidatorFn {
  return control => {
    const rows = labelRows(control.value);
    const clean = new Set(rows.map(row => row.toLowerCase()));
    return rows.length > max || rows.length !== clean.size || rows.some(row => Array.from(row).length > 120 || row.includes('\0'))
      ? { invalidList: true } : null;
  };
}

/** Validate the Discogs convention for partial dates, including zero for unknown month/day. */
export function releaseDateRules(control: AbstractControl) {
  const year = String(control.get('year')?.value ?? '').trim();
  const date = String(control.get('released')?.value ?? '').trim();
  if (!validYear(year)) return { invalidYear: true };
  if (!date) return null;
  if (!/^\d{4}(?:-\d{2}(?:-\d{2})?)?$/.test(date)) return { invalidDate: true };
  const [y, m = 0, d = 0] = date.split('-').map(Number);
  if (y < 1800 || y > 2100 || m > 12 || d > (m ? new Date(Date.UTC(y, m, 0)).getUTCDate() : 0)) return { invalidDate: true };
  return year && +year !== y ? { yearMismatch: true } : null;
}

/** Create an editable credit while retaining the optional source identifier. */
export function artistRow(fb: NonNullableFormBuilder, artist?: Artist) {
  return fb.group({ name: [artist?.name ?? '', cleanText(200, true)], sourceId: [artist?.discogs_artist_id ?? null] });
}

/** Create one vinyl format group with optional descriptive fields. */
export function formatRow(fb: NonNullableFormBuilder, format?: Format) {
  return fb.group({
    quantity: [format?.quantity == null ? '' : String(format.quantity), [Validators.pattern(/^(?:[1-9][0-9]?|100)$/)]],
    descriptions: [(format?.descriptions ?? []).join('\n'), stringList(20)],
    text: [format?.text ?? '', cleanText(200)],
  });
}

/** Create a label group with an optional catalogue reference. */
export function labelRow(fb: NonNullableFormBuilder, label?: Label) {
  return fb.group({ name: [label?.name ?? '', cleanText(200, true)], number: [label?.catalogue_number ?? '', cleanText(200)] });
}

/** Build the full release editor form with independent arrays and cross-field validation. */
export function metadataForm(fb: NonNullableFormBuilder) {
  return fb.group({
    title: ['', cleanText(500, true)], year: '', released: '', country: ['', cleanText(120)],
    genres: ['', stringList(50)], styles: ['', stringList(50)],
    artists: fb.array([artistRow(fb)], [Validators.required, Validators.maxLength(20)]),
    formats: fb.array([formatRow(fb)], [Validators.required, Validators.maxLength(10)]),
    labels: fb.array<ReturnType<typeof labelRow>>([], Validators.maxLength(50)),
  }, { validators: releaseDateRules });
}

/** Inferred type shared by editor hydration and serialization. */
export type MetadataForm = ReturnType<typeof metadataForm>;

/** Populate editable rows without losing Discogs artist IDs or optional format fields. */
export function populateMetadata(form: MetadataForm, fb: NonNullableFormBuilder, release: Release | null): void {
  const artistRows = release?.artists?.length ? release.artists : [undefined];
  const formatRows = release?.formats?.length ? release.formats : [undefined];
  form.setControl('artists', fb.array(artistRows.map(item => artistRow(fb, item)), [Validators.required, Validators.maxLength(20)]));
  form.setControl('formats', fb.array(formatRows.map(item => formatRow(fb, item)), [Validators.required, Validators.maxLength(10)]));
  form.setControl('labels', fb.array((release?.labels ?? []).map(item => labelRow(fb, item)), Validators.maxLength(50)));
  form.patchValue({ title: release?.title ?? '', year: String(release?.year ?? ''), released: release?.released ?? '', country: release?.country ?? '',
    genres: (release?.genres ?? []).join('\n'), styles: (release?.styles ?? []).join('\n') });
  form.markAsPristine();
  form.markAsUntouched();
}

/** Construct all nine writable fields without copying immutable resource data. */
export function serializeMetadata(form: MetadataForm): ReleaseMetadata {
  const raw = form.getRawValue();
  return {
    title: raw.title.trim(), year: raw.year.trim() ? Number(raw.year) : null,
    released: optional(raw.released), country: optional(raw.country),
    genres: labelRows(raw.genres), styles: labelRows(raw.styles),
    artists: raw.artists.map(row => ({ name: row.name.trim(), ...(row.sourceId !== null ? { discogs_artist_id: row.sourceId } : {}) })),
    formats: raw.formats.map(row => ({ name: 'Vinyl', quantity: row.quantity ? Number(row.quantity) : null, descriptions: labelRows(row.descriptions), text: optional(row.text) })),
    labels: raw.labels.map(row => ({ name: row.name.trim(), catalogue_number: optional(row.number) })),
  };
}
