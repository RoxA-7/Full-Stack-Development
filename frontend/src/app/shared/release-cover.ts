import { Component, ElementRef, effect, inject, input, signal } from '@angular/core';
import { Subscription } from 'rxjs';
import { DiscogsArtwork, DiscogsArtworkApi } from '../core/discogs-artwork-api';

/** A visible, exact-edition photo with a text-only (or projected) fallback. */
@Component({
  selector: 'app-release-cover',
  host: { '[attr.data-size]': 'size()' },
  template: `
    @if (artwork(); as picture) {
      <figure [hidden]="!loaded()">
        <img [src]="size() === 'detail' ? picture.image_url : picture.thumbnail_url" [alt]="'Discogs cover for ' + title()"
          decoding="async" referrerpolicy="no-referrer" (load)="loaded.set(true)" (error)="artwork.set(null)">
        <figcaption><a [href]="picture.source_url" target="_blank" rel="noopener noreferrer"
          [attr.aria-label]="'View original Discogs release: ' + title()">Discogs <span aria-hidden="true">↗</span></a></figcaption>
      </figure>
    }
    <div [hidden]="loaded() && artwork()"><ng-content /></div>
  `,
  styles: `
    :host { display: block; }
    :host([data-size='row']):not(:has(figure:not([hidden]))) { height: 0; width: 0; }
    :host([data-size='row']) figure { width: 3.1rem; }
    :host([data-size='featured']) { width: var(--featured-cover-size, clamp(3.65rem, 6vw, 5.25rem)); }
    figure { margin: 0; }
    img { display: block; width: 100%; aspect-ratio: 1; object-fit: contain; background: #ede2d0; border: 1px solid var(--line); }
    figcaption { font: 650 .65rem/1.4 var(--mono); margin-top: .2rem; }
    figcaption a { position: relative; z-index: 2; white-space: nowrap; }
  `,
})
export class ReleaseCover {
  readonly releaseId = input.required<string>();
  readonly sourceId = input<number | null>(null);
  readonly title = input('Untitled release');
  readonly size = input<'row' | 'featured' | 'detail'>('row');
  private readonly host = inject(ElementRef<HTMLElement>);
  private readonly api = inject(DiscogsArtworkApi);
  protected readonly artwork = signal<DiscogsArtwork | null>(null);
  protected readonly loaded = signal(false);

  constructor() {
    effect(cleanup => {
      const id = this.releaseId();
      const sourceId = this.sourceId();
      this.artwork.set(null);
      this.loaded.set(false);
      if (!sourceId || typeof IntersectionObserver === 'undefined') return;
      const target = this.host.nativeElement.closest('article, header') ?? this.host.nativeElement;
      const observer = new IntersectionObserver(entries => {
        if (!entries.some(entry => entry.isIntersecting)) {
          subscription?.unsubscribe();
          subscription = undefined;
          return;
        }
        subscription ??= this.api.lookup(id).subscribe(picture => {
          this.artwork.set(picture);
          observer.disconnect();
        });
      });
      let subscription: Subscription | undefined;
      observer.observe(target);
      cleanup(() => { observer.disconnect(); subscription?.unsubscribe(); });
    });
  }
}
