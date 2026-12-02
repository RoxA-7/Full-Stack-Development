import { Component, input, output } from '@angular/core';
import { Pagination } from '../core/catalogue-api';

/** Shared keyboard-operable control for server-side paging. */
@Component({
  selector: 'app-pager',
  template: `
    @if (pagination(); as info) {
      @if (info.total_pages > 1 || info.page > 1) {
        <nav class="pager d-flex flex-wrap align-items-center justify-content-between gap-2" [attr.aria-label]="label()">
          <button class="btn btn-outline-secondary" type="button" [disabled]="info.page <= 1"
            (click)="pageChange.emit(info.page - 1)">Previous</button>
          <span>Page {{ info.page }} of {{ info.total_pages || 1 }}</span>
          <button class="btn btn-outline-secondary" type="button" [disabled]="!info.has_next"
            (click)="pageChange.emit(info.page + 1)">Next</button>
        </nav>
      }
    }
  `,
})
export class Pager {
  /** Server pagination information for the displayed collection. */
  readonly pagination = input.required<Pagination>();
  /** Accessible distinction between catalogue, track and discussion pagers. */
  readonly label = input('Pagination');
  /** One-based page requested by the user. */
  readonly pageChange = output<number>();
}
