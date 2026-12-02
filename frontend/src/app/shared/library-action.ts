import { inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Observable, finalize } from 'rxjs';
import { requestMessage } from '../core/catalogue-api';
import { Session } from '../core/session';

/** Keep errors and confirmation local to the control that wrote the change. */
export class LibraryAction {
  private readonly session = inject(Session);
  private readonly untilDestroyed = takeUntilDestroyed();
  readonly busy = signal(false);
  readonly error = signal('');
  readonly notice = signal('');

  run(operation: Observable<unknown>, message: string, after?: () => void): void {
    const token = this.session.token();
    if (!token || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    operation.pipe(this.untilDestroyed, finalize(() => this.busy.set(false))).subscribe({
      next: () => {
        if (token !== this.session.token()) return;
        after?.();
        this.notice.set(message);
      },
      error: error => this.error.set(requestMessage(error)),
    });
  }
}
