import { Component, computed, inject, input, signal } from '@angular/core';
import { ExternalMusicApi, wikipediaSearchTerm } from '../core/external-music-api';
import { remoteRequest } from '../core/remote-state';
import { ArchiveDialog } from './archive-dialog';

/** Public article lookup, separate from the catalogue and exact pressing comparisons. */
@Component({
  selector: 'app-wikipedia-search',
  imports: [ArchiveDialog],
  template: `
    <button #launch class="btn btn-sm btn-outline-secondary launch" type="button" aria-haspopup="dialog" (click)="open(wiki, launch)">Search Wikipedia</button>
    <app-archive-dialog #wiki heading="Search Wikipedia" data-inset [focusContent]="true" (dismissed)="edit('')">
      <p class="small my-2">Find background on an album or artist. These results are Wikipedia articles, not records for a specific pressing.</p>
      <form (submit)="$event.preventDefault(); search()">
        <label class="form-label" for="wiki-search-term">Release title or artist</label>
        <div class="input-group input-group-sm">
          <input #query id="wiki-search-term" class="form-control" type="search" maxlength="160" autocomplete="off" autofocus
            [value]="term()" (input)="edit(query.value)">
          <button type="submit" class="btn btn-primary" [disabled]="!canSearch() || state()?.kind === 'loading'">Search articles</button>
        </div>
      </form>
      <div class="mt-3" aria-live="polite">
        @if (state(); as result) {
          @switch (result.kind) {
            @case ('loading') { <p class="small mb-0">Searching Wikipedia…</p> }
            @case ('error') { <p class="small mb-0">Wikipedia search is temporarily unavailable. Try again.</p> }
            @case ('ready') {
              @if (result.result.length) {
                <ul class="wiki-results list-unstyled mb-0" aria-label="Wikipedia articles">
                  @for (article of result.result; track article.url) {
                    <li><a [href]="article.url" target="_blank" rel="noopener noreferrer"><span>{{ article.title }}</span><span aria-hidden="true">↗</span></a></li>
                  }
                </ul>
              } @else { <p class="small mb-0">No Wikipedia articles found. Try a different title or artist.</p> }
            }
          }
        }
      </div>
    </app-archive-dialog>
  `,
  styles: `
    .launch { font-size: .69rem; padding: .15rem .32rem; }
    app-archive-dialog { --archive-dialog-width: 34rem; --archive-dialog-inset: clamp(.8rem, 4vw, 1.5rem); }
    .wiki-results a { display: flex; justify-content: space-between; gap: .6rem; padding: .42rem 0; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
  `,
})
export class WikipediaSearch {
  readonly initialTerm = input('');
  private readonly api = inject(ExternalMusicApi);
  private readonly requests = remoteRequest((term: string) => this.api.searchWikipedia(term));
  protected readonly term = signal('');
  protected readonly canSearch = computed(() => !!wikipediaSearchTerm(this.term()));
  protected readonly state = this.requests.state;

  protected open(dialog: ArchiveDialog, trigger: HTMLButtonElement): void {
    this.edit(wikipediaSearchTerm(this.initialTerm()));
    dialog.open(trigger);
  }

  protected edit(value: string): void {
    this.term.set(value);
    this.requests.clear();
  }

  protected search(): void {
    const term = wikipediaSearchTerm(this.term());
    if (term && this.state()?.kind !== 'loading') this.requests.run(term);
  }

}
