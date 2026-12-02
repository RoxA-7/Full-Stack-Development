import { Component, ElementRef, inject, input, output, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router } from '@angular/router';

/** A native modal that restores the originating control when closed. */
@Component({
  selector: 'app-archive-dialog',
  template: `
    <dialog #dialog [attr.aria-label]="heading()" (keydown.escape)="onEscape($event)" (close)="closed()">
      <header>
        <div>@if (eyebrow()) { <p class="eyebrow">{{ eyebrow() }}</p> }<h2>{{ heading() }}</h2></div>
        <button [attr.autofocus]="focusContent() ? null : ''" class="btn btn-sm btn-outline-secondary" type="button" (click)="close()">Close</button>
      </header>
      <div class="dialog-content"><ng-content /></div>
    </dialog>
  `,
  styles: `
    dialog { width: min(53rem, calc(100% - 1.25rem)); max-height: calc(100dvh - 1.25rem); padding: 0; border: 1px solid var(--line); border-top: 3px solid var(--accent); background: var(--panel); color: var(--ink); }
    :host([data-compact]) dialog { width: min(29rem, calc(100% - 1.25rem)); }
    dialog::backdrop { background: #231b14ad; }
    header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; justify-content: space-between; gap: .75rem; padding: .85rem clamp(.85rem, 3vw, 1.5rem); border-bottom: 1px solid var(--line); background: var(--panel); }
    h2 { font: 700 clamp(1.55rem, 4vw, 2.1rem)/1.1 var(--serif); margin: 0; }
    .dialog-content { padding: clamp(.85rem, 3vw, 1.5rem); }
    :host([data-inset]) dialog { width: min(var(--archive-dialog-width, 36rem), calc(100% - 1rem)); max-height: calc(100dvh - 1rem); padding: var(--archive-dialog-inset, clamp(.65rem, 3vw, 1.45rem)); }
    :host([data-inset]) header { position: static; align-items: start; padding: 0; border: 0; }
    :host([data-inset]) h2 { font: 700 clamp(1.35rem, 4vw, 2rem)/1.12 var(--serif); }
    :host([data-inset]) .dialog-content { padding: 0; }
    @media (max-width: 575px) { :host([data-full-mobile]) dialog { width: 100%; max-width: none; height: 100dvh; max-height: none; } }
  `,
})
export class ArchiveDialog {
  readonly heading = input.required<string>();
  readonly eyebrow = input<string>();
  /** Let the projected form's native autofocus take precedence over Close. */
  readonly focusContent = input(false);
  readonly opened = signal(false);
  readonly dismissed = output<void>();
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private trigger: HTMLElement | null = null;

  constructor() {
    inject(Router).events.pipe(takeUntilDestroyed()).subscribe(event => {
      if (event instanceof NavigationEnd && this.opened()) {
        this.trigger = null;
        this.close();
      }
    });
  }

  open(trigger?: HTMLElement | null): void {
    const dialog = this.dialog().nativeElement;
    if (dialog.open) return;
    this.trigger = trigger ?? (dialog.ownerDocument.activeElement as HTMLElement | null);
    this.opened.set(true);
    dialog.showModal();
    dialog.scrollTop = 0;
  }

  close(): void { this.dialog().nativeElement.close(); }

  protected onEscape(event: Event): void {
    // Native search inputs otherwise clear the query instead of dismissing the dialog.
    if (!(event.target instanceof HTMLInputElement) || event.target.type !== 'search') return;
    event.stopPropagation();
    event.preventDefault();
    this.close();
  }

  protected closed(): void {
    if (this.dialog().nativeElement.open) return;
    this.opened.set(false);
    this.trigger?.focus({ preventScroll: true });
    this.trigger = null;
    this.dismissed.emit();
  }
}
