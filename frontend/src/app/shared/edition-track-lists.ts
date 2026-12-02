import { Component, computed, inject, input, linkedSignal, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { tap } from 'rxjs';
import { Track } from '../core/catalogue-api';
import { LibraryApi, TrackList } from '../core/library-api';
import { LibraryAction } from './library-action';

/** Manage private playlists or add a specific track without leaving its edition. */
@Component({
  selector: 'app-edition-track-lists',
  imports: [RouterLink],
  templateUrl: './edition-track-lists.html',
})
export class EditionTrackLists {
  readonly releaseId = input('');
  readonly pendingTrack = input<Track | null>(null);
  readonly finishAdding = output<void>();
  protected readonly api = inject(LibraryApi);
  protected readonly action = new LibraryAction();
  protected readonly mode = signal<'browse' | 'create' | 'rename' | 'delete'>('browse');
  protected readonly rows = computed(() => {
    const state = this.api.state();
    return state?.kind === 'ready' ? state.result.track_lists : [];
  });
  private readonly newListId = signal('');
  protected readonly selected = linkedSignal({
    source: () => ({ rows: this.rows(), created: this.newListId() }),
    computation: ({ rows, created }, previous): string =>
      rows.find(row => row.id === created && (previous?.source.created !== created || !previous?.source.rows.some(item => item.id === created)))?.id
      ?? rows.find(row => row.id === previous?.value)?.id ?? rows[0]?.id ?? '',
  });
  protected readonly list = computed(() => this.rows().find(row => row.id === this.selected()));


  protected changeMode(mode: 'browse' | 'create' | 'rename' | 'delete'): void {
    this.action.error.set('');
    this.mode.set(mode);
  }

  protected choose(id: string): void {
    this.selected.set(id);
  }

  protected saveName(value: string): void {
    const name = value.trim();
    if (!name || name.length > 80) {
      this.action.error.set('Enter a list name (1–80 characters).');
      return;
    }
    const list = this.list();
    if (this.mode() === 'rename' && list) {
      this.action.run(this.api.renameList(list.id, name), 'Track list renamed.', () => this.mode.set('browse'));
    } else if (this.mode() === 'create') {
      this.action.run(this.api.createList(name).pipe(tap(result => this.newListId.set(result.data.id))), 'Track list created.', () => this.mode.set('browse'));
    }
  }

  protected removeList(list: TrackList): void {
    this.action.run(this.api.deleteList(list.id), 'Track list deleted.', () => this.mode.set('browse'));
  }

  protected alreadyAdded(list: TrackList): boolean {
    const id = this.pendingTrack()?.id;
    return list.tracks.some(track => track.release_id === this.releaseId() && track.track_id === id);
  }

  protected add(list: TrackList, track: Track): void {
    if (this.alreadyAdded(list)) return;
    this.action.run(this.api.setTrack(list.id, this.releaseId(), track.id, true), `Track added to ${list.name}.`, () => this.finishAdding.emit());
  }
}
