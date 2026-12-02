import { Component, computed, inject, input } from '@angular/core';
import { AccountPrompt } from '../core/account-prompt';
import { LibraryApi } from '../core/library-api';
import { Session } from '../core/session';
import { LibraryAction } from './library-action';

/** Shared favorite toggle for catalogue rows and edition actions. */
@Component({
  selector: 'app-favorite-edition',
  host: { '[class.favorite-tile]': 'tile()' },
  styles: `
    :host(.favorite-tile) { display: grid; grid-template-rows: minmax(0, 1fr); min-width: 0; }
    :host(.favorite-tile) .btn { display: flex; align-items: center; justify-content: center; gap: .27rem; font-size: .75rem; padding-inline: .22rem; min-height: 2rem; }
  `,
  template: `
    @if (account()) {
      @let read = api.state();
      @if (read?.kind === 'error') {
        <button type="button" class="btn btn-sm btn-outline-secondary" [attr.aria-label]="'Retry loading library'" (click)="api.reload()">{{ compact() ? '↻' : 'Retry loading library' }}</button>
      } @else {
        <button class="btn btn-sm favorite-button" [class.btn-primary]="saved()" [class.btn-outline-secondary]="!saved()"
          type="button" [attr.aria-pressed]="saved()" [attr.aria-label]="compact() ? 'Favorite: ' + title() : null"
          [attr.title]="compact() ? (saved() ? 'Remove favorite' : 'Save to library') : null"
          [disabled]="read?.kind !== 'ready' || action.busy()" (click)="toggle()">
          <span aria-hidden="true">{{ saved() ? '♥' : '♡' }}</span>@if (!compact()) { {{ saved() ? 'Saved to library' : 'Save to library' }} }
        </button>
      }
      @if (action.error()) { <p class="small text-danger mb-0 mt-1" [class.visually-hidden]="compact()" role="alert">{{ action.error() }}</p> }
      @if (action.notice()) { <span class="visually-hidden" role="status">{{ action.notice() }}</span> }
    } @else {
      <button #signIn type="button" class="btn btn-sm btn-outline-secondary" aria-haspopup="dialog" (click)="prompt.open(signIn)">Sign in to save</button>
    }
  `,
})
export class FavoriteEditionButton {
  readonly releaseId = input.required<string>();
  readonly title = input('');
  readonly compact = input(false);
  readonly tile = input(false);
  protected readonly api = inject(LibraryApi);
  protected readonly prompt = inject(AccountPrompt);
  protected readonly account = inject(Session).account;
  protected readonly action = new LibraryAction();
  protected readonly saved = computed(() => {
    const state = this.api.state();
    return state?.kind === 'ready' && state.result.favorites.some(edition => edition.release_id === this.releaseId());
  });

  protected toggle(): void {
    const next = !this.saved();
    this.action.run(this.api.setFavorite(this.releaseId(), next), next ? 'Edition saved.' : 'Edition removed from favorites.');
  }
}
