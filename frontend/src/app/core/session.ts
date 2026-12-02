import { HttpContext, HttpContextToken, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { catchError, throwError } from 'rxjs';

/** Server-verified identity and role; no credentials belong in this object. */
export interface Account {
  /** Stable owner key used when checking comment controls. */
  id: string;
  /** Display name supplied by the API. */
  username: string;
  /** Current server role. */
  role: 'user' | 'admin';
  /** Account creation time in server date format. */
  created_at: string;
}

/** Origin- and tab-scoped storage key. */
const STORAGE_KEY = 'side-a.session';
/** Require explicit opt-in for Bearer attachment. */
const AUTHENTICATED = new HttpContextToken(() => false);
/** Mark an internal request as requiring the current session. */
export const requireSession = () => new HttpContext().set(AUTHENTICATED, true);

/** Keep tokens tab-scoped; identity and role come only from login or /me responses. */
@Injectable({ providedIn: 'root' })
export class Session {
  private readonly current = signal<Account | null>(null);
  /** Account currently verified in this tab. */
  readonly account = this.current.asReadonly();
  /** Derived from server account data, not from client input. */
  readonly isAdmin = computed(() => this.account()?.role === 'admin');
  private accessToken: string | null = this.readToken();

  /** Retrieve the token for first-party HTTP calls. */
  token(): string | null { return this.accessToken; }

  /** Store the token and publish the server-verified account together. */
  accept(token: string, account: Account): void {
    this.accessToken = token;
    this.current.set(account);
    try { sessionStorage.setItem(STORAGE_KEY, token); } catch { /* memory-only session */ }
  }

  /** Clear the session only if a newer login has not replaced this token. */
  clear(expected: string | null = this.accessToken): void {
    if (expected !== this.accessToken) return;
    this.accessToken = null;
    this.current.set(null);
    try { sessionStorage.removeItem(STORAGE_KEY); } catch { /* memory-only session */ }
  }

  private readToken(): string | null {
    try { return sessionStorage.getItem(STORAGE_KEY); } catch { return null; }
  }
}

/** Attach credentials only to opt-in, relative first-party requests. */
export const sessionInterceptor: HttpInterceptorFn = (request, next) => {
  if (!request.context.get(AUTHENTICATED) || !request.url.startsWith('/api/v1/')) return next(request);
  const session = inject(Session);
  const token = session.token();
  if (!token) return next(request);
  return next(request.clone({ setHeaders: { Authorization: `Bearer ${token}` } })).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && error.status === 401) session.clear(token);
      return throwError(() => error);
    }),
  );
};

/** Show moderation actions to the author or an administrator; server enforcement is independent. */
export function mayManageComment(account: Account | null, authorId: string | null): boolean {
  return account !== null && (account.role === 'admin' || account.id === authorId);
}
