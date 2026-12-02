import { Component, computed, input, signal } from '@angular/core';

/** A flag is supplementary; omit it when the CDN is unavailable. */
@Component({
  selector: 'app-country-flag',
  template: `
    @if (url(); as src) {
      @if (failed() !== src) {
        <img [src]="src" [alt]="code() === 'cn' ? 'Flag of the People’s Republic of China' : 'Flag of ' + label()"
          width="28" height="19" loading="lazy" referrerpolicy="no-referrer" (error)="failed.set(src)">
      }
    }
  `,
  styles: `
    :host { display: inline-flex; flex: none; align-items: center; }
    img { display: block; object-fit: contain; object-position: center; }
  `,
})
export class CountryFlag {
  readonly code = input.required<string>();
  readonly label = input.required<string>();
  protected readonly failed = signal<string | null>(null);
  protected readonly url = computed(() => /^[a-z]{2}$/.test(this.code()) ? `https://flagcdn.com/${this.code()}.svg` : null);
}
