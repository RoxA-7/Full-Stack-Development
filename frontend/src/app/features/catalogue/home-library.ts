import { Component, computed, ElementRef, inject, input, linkedSignal, signal, viewChild } from '@angular/core';
import { Params, RouterLink } from '@angular/router';
import { AccountPrompt } from '../../core/account-prompt';
import { RecentEditions } from '../../core/recent-editions';
import { Session } from '../../core/session';
import { LibraryApi } from '../../core/library-api';
import { ArchiveDialog } from '../../shared/archive-dialog';
import { EditionTrackLists } from '../../shared/edition-track-lists';
import { LibraryAction } from '../../shared/library-action';

/** Private library preview and management, without leaving the catalogue. */
@Component({
  selector: 'app-home-library',
  imports: [ArchiveDialog, EditionTrackLists, RouterLink],
  templateUrl: './home-library.html',
  styleUrl: './home-library.css',
})
export class HomeLibrary {
  readonly catalogueQuery = input<Params>({});
  protected readonly api = inject(LibraryApi);
  protected readonly action = new LibraryAction();
  protected readonly account = inject(Session).account;
  protected readonly prompt = inject(AccountPrompt);
  protected readonly recent = inject(RecentEditions).entries;
  protected readonly tab = signal<'favorites' | 'playlists' | 'recent'>('favorites');
  protected readonly managerTab = signal<'favorites' | 'playlists'>('favorites');
  protected readonly expanded = signal(false);
  protected readonly query = signal('');
  protected readonly data = computed(() => {
    const state = this.api.state();
    return state?.kind === 'ready' ? state.result : null;
  });
  protected readonly playlists = computed(() => this.data()?.track_lists ?? []);
  protected readonly selected = linkedSignal({ source: this.playlists, computation: (lists, prior): string =>
    lists.find(list => list.id === prior?.value)?.id ?? lists[0]?.id ?? '' });
  protected readonly tracks = computed(() => this.playlists().find(list => list.id === this.selected())?.tracks ?? []);
  protected readonly filtered = computed(() => {
    const text = this.query().trim().toLocaleLowerCase();
    return (this.data()?.favorites ?? []).filter(row => [row.title, ...row.artists.map(artist => artist.name)]
      .some(value => value?.toLocaleLowerCase().includes(text)) || !text);
  });

  private readonly previewScroll = viewChild<ElementRef<HTMLElement>>('previewScroll');

  protected resetPreviewScroll(): void { this.previewScroll()?.nativeElement.scrollTo(0, 0); }

  protected switchTab(tab: 'favorites' | 'playlists' | 'recent'): void {
    if (tab !== this.tab()) this.resetPreviewScroll();
    this.tab.set(tab);
  }

  protected showManager(dialog: ArchiveDialog, trigger: HTMLElement): void {
    this.query.set('');
    this.managerTab.set(this.tab() === 'playlists' ? 'playlists' : 'favorites');
    dialog.open(trigger);
  }
}
