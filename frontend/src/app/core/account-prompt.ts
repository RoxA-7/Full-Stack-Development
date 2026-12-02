import { Injectable, signal } from '@angular/core';

export type AccountMode = 'login' | 'register';
interface AccountRequest { mode: AccountMode; trigger?: HTMLElement; fromUrl?: boolean; next?: string; }

/** Open the shell's account dialog without routing away from the current screen. */
@Injectable({ providedIn: 'root' })
export class AccountPrompt {
  private readonly active = signal<AccountRequest | null>(null);
  readonly request = this.active.asReadonly();

  open(trigger: HTMLElement): void { this.active.set({ mode: 'login', trigger }); }
  fromUrl(mode: AccountMode, next?: string): void { this.active.set({ mode, fromUrl: true, next }); }
  changeMode(mode: AccountMode): void { this.active.update(active => active && { ...active, mode }); }
  clear(): void { this.active.set(null); }
}
