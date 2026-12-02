import { afterNextRender, Component, DestroyRef, ElementRef, Injector, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AbstractControl, FormBuilder, ReactiveFormsModule, ValidationErrors, Validators } from '@angular/forms';
import { finalize, switchMap } from 'rxjs';
import { AccountMode } from '../../core/account-prompt';
import { AuthApi } from '../../core/auth-api';
import { requestMessage } from '../../core/catalogue-api';

/** Match the backend's byte limit rather than counting UTF-16 units. */
function passwordSize(control: AbstractControl<string>): ValidationErrors | null {
  const value = control.value;
  return value && (!value.trim() || value.includes('\0') || new TextEncoder().encode(value).length > 72)
    ? { passwordSize: true } : null;
}

/** Register and sign in without ever persisting credentials in the view or browser storage. */
@Component({
  selector: 'app-account-form', imports: [ReactiveFormsModule], templateUrl: './account-page.html',
  styles: `.account-switch { --bs-btn-color: var(--accent); --bs-btn-hover-color: var(--accent-dark); font-size: inherit; }`,
})
export class AccountPage {
  private readonly auth = inject(AuthApi);
  private readonly destroy = inject(DestroyRef);
  private readonly injector = inject(Injector);
  private readonly username = viewChild<ElementRef<HTMLInputElement>>('username');
  readonly mode = input.required<AccountMode>();
  readonly modeChange = output<AccountMode>();
  readonly authenticated = output<void>();
  protected readonly registering = computed(() => this.mode() === 'register');
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly form = inject(FormBuilder).nonNullable.group({
    username: ['', [Validators.required, Validators.pattern(/^[A-Za-z][A-Za-z0-9_]{2,31}$/)]],
    password: ['', [Validators.required, passwordSize]],
  });

  constructor() { afterNextRender(() => this.focusUsername()); }

  protected changeMode(): void {
    this.form.controls.password.reset();
    this.error.set('');
    this.modeChange.emit(this.registering() ? 'login' : 'register');
    afterNextRender(() => this.focusUsername(), { injector: this.injector });
  }

  private focusUsername(): void { this.username()?.nativeElement.focus({ preventScroll: true }); }

  protected submit(): void {
    if (this.busy()) return;
    this.form.markAllAsTouched();
    this.error.set('');
    if (this.form.invalid) return;
    const credentials = this.form.getRawValue();
    if (this.registering() && Array.from(credentials.password).length < 8) {
      this.error.set('New passwords must be at least 8 characters.');
      return;
    }
    let registered = false;
    const login$ = this.registering()
      ? this.auth.register(credentials).pipe(switchMap(() => { registered = true; return this.auth.signIn(credentials); }))
      : this.auth.signIn(credentials);
    this.busy.set(true);
    login$.pipe(takeUntilDestroyed(this.destroy), finalize(() => this.busy.set(false))).subscribe({
      next: () => { this.form.reset(); this.authenticated.emit(); },
      error: error => {
        this.form.controls.password.reset();
        this.error.set(registered ? 'Your account was created. Use Sign in to continue.' : requestMessage(error));
      },
    });
  }
}
