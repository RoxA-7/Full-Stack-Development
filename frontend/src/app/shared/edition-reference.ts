import { AsyncPipe } from '@angular/common';
import { Component, computed, inject, input, signal } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { of, switchMap } from 'rxjs';
import { RouterLink } from '@angular/router';
import { CatalogueApi, Release } from '../core/catalogue-api';
import { ExternalMusicApi } from '../core/external-music-api';
import { remote } from '../core/remote-state';
import { ArchiveDialog } from './archive-dialog';
import { WikipediaSearch } from './wikipedia-search';

/** Parse recorded vinyl diameters without guessing from format, speed or release type. */
export function pressingSizes(formats: Release['formats']): string | undefined {
  const sizes = new Set<string>();
  for (const format of formats) {
    if (format.name?.trim().toLowerCase() !== 'vinyl') continue;
    for (const description of format.descriptions ?? []) {
      const size = /^(\d+(?:\.\d+)?)\s*(?:["″”]|inch(?:es)?)$/i.exec(description.trim());
      if (size) sizes.add(`${size[1]}″`);
    }
  }
  return sizes.size ? [...sizes].join(' / ') : undefined;
}

export function pressingFormat(formats: Release['formats']): string | undefined {
  return pressingSizes(formats) || formats.find(format => format.name?.trim())?.name.trim();
}

/** Preserve listed speeds, normalize spacing and show a value only when the source lists it. */
export function pressingSpeeds(formats: Release['formats']): string | undefined {
  const speeds = new Set<string>();
  for (const format of formats) {
    if (format.name?.trim().toLowerCase() !== 'vinyl') continue;
    for (const description of format.descriptions ?? []) {
      const speed = /^(33(?:\s*(?:⅓|1\/3))?|45|78)\s*rpm$/i.exec(description.trim());
      if (speed) speeds.add(`${speed[1].replace(/\s*1\/3|\s*⅓/, ' ⅓')} RPM`);
    }
  }
  return speeds.size ? [...speeds].join(' / ') : undefined;
}

function pressingFields(edition: Release): (string | number | undefined | null)[] {
  return [edition.country, edition.year, pressingSizes(edition.formats), pressingSpeeds(edition.formats),
    edition.labels.map(label => label.name).filter(Boolean).join(' / '),
    edition.labels.map(label => label.catalogue_number).filter(Boolean).join(' / ')];
}

/** On-demand external reference links. Providers load and fail independently. */
@Component({
  selector: 'app-edition-reference',
  imports: [AsyncPipe, RouterLink, ArchiveDialog, WikipediaSearch],
  templateUrl: './edition-reference.html',
  styleUrl: './edition-reference.css',
})
export class EditionReference {
  /** Only editions carrying a public Discogs reference are looked up. */
  readonly edition = input.required<Release>();
  /** Show the edition comparison on detail/discussion, but not in the homepage crate. */
  readonly withPressings = input(false);
  readonly navigationState = input<Record<string, unknown>>({});
  protected readonly format = pressingFormat;
  protected readonly compared = signal<Release | null>(null);
  protected readonly comparison = computed(() => {
    const other = this.compared();
    if (!other) return [];
    const base = pressingFields(this.edition());
    const candidate = pressingFields(other);
    return ['Release market', 'Year', 'Disc size', 'Speed', 'Label', 'Catalogue no.'].map((label, i) => ({
      label, current: base[i] || 'Not listed', other: candidate[i] || 'Not listed',
      differs: !!base[i] && !!candidate[i] && base[i] !== candidate[i],
    }));
  });

  private readonly api = inject(ExternalMusicApi);
  private readonly catalogue = inject(CatalogueApi);
  private readonly edition$ = toObservable(this.edition);
  protected readonly pressings$ = this.edition$.pipe(switchMap(edition => remote(this.catalogue.otherPressings(edition))));

  protected pressingLabel(edition: Release): string {
    const label = edition.labels[0];
    return [label?.name, label?.catalogue_number].filter(Boolean).join(' · ')
      || (edition.discogs_release_id ? `Discogs #${edition.discogs_release_id}` : edition.title || 'Catalogue edition');
  }
  protected readonly album$ = this.edition$.pipe(switchMap(edition => {
    const artist = edition.artists[0]?.name;
    return edition.discogs_release_id && artist && edition.title
      ? remote(this.api.appleAlbum(artist, edition.title)) : of(null);
  }));
  protected readonly artistPage$ = this.edition$.pipe(switchMap(edition => {
    const artist = edition.artists[0]?.name;
    return edition.discogs_release_id && artist ? remote(this.api.wikipediaArtist(artist)) : of(null);
  }));
}
