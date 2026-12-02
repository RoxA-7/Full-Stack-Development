import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { Observable, catchError, defer, finalize, map, of, shareReplay, tap } from 'rxjs';
import { Envelope } from './catalogue-api';
import { Account, requireSession, Session } from './session';

/** Password form payload; never cached by the client. */
export interface Credentials {
  /** User-entered login name. */
  username: string;
  /** User-entered password. */
  password: string;
}
/** Credentials returned by the login endpoint. */
interface LoginResponse {
  /** Bearer token from the server. */
  access_token: string;
  /** Verified account displayed by the application. */
  user: Account;
}

/** Coordinate the API session lifecycle separately from the page forms. */
@Injectable({ providedIn: 'root' })
export class AuthApi {
  private readonly http = inject(HttpClient);
  private readonly session = inject(Session);
  private restoreRequest?: Observable<Account | null>;
  private readonly base = '/api/v1/auth';

  /** Register an ordinary listener; no role field is accepted. */
  register(credentials: Credentials): Observable<Envelope<{ user: Account }>> {
    return this.http.post<Envelope<{ user: Account }>>(`${this.base}/register`, credentials);
  }

  /** Start a session with the token and verified account returned by the API. */
  signIn(credentials: Credentials): Observable<Account> {
    return this.http.post<Envelope<LoginResponse>>(`${this.base}/login`, credentials).pipe(
      map(({ data }) => { this.session.accept(data.access_token, data.user); return data.user; }),
    );
  }

  /** Shared in-flight verification prevents the toolbar and route guard racing on reload. */
  restore(): Observable<Account | null> {
    if (this.session.account()) return of(this.session.account());
    const token = this.session.token();
    if (!token) return of(null);
    if (!this.restoreRequest) {
      this.restoreRequest = defer(() => this.http.get<Envelope<{ user: Account }>>(`${this.base}/me`, { context: requireSession() })).pipe(
        map(({ data }) => {
          if (this.session.token() === token) this.session.accept(token, data.user);
          return this.session.account();
        }),
        catchError(() => of(this.session.account())),
        finalize(() => { this.restoreRequest = undefined; }),
        shareReplay({ bufferSize: 1, refCount: false }),
      );
    }
    return this.restoreRequest;
  }

  /** Revoke the active token before clearing the corresponding tab session. */
  signOut(): Observable<void> {
    const token = this.session.token();
    if (!token) return of(undefined);
    return this.http.post(`${this.base}/logout`, null, { context: requireSession() }).pipe(
      tap(() => this.session.clear(token)), map(() => undefined),
    );
  }
}

/** Redirect guests to sign-in and ordinary accounts away from catalogue editors. */
export const adminGuard: CanActivateFn = (_route, state) => {
  const auth = inject(AuthApi);
  const router = inject(Router);
  return auth.restore().pipe(map(account => {
    if (account?.role === 'admin') return true;
    return account ? router.createUrlTree(['/access-denied']) : router.createUrlTree(['/sign-in'], { queryParams: { next: state.url } });
  }));
};

/** Only known first-party routes may be resumed after authenticating. */
export function resumeUrl(value: string | null): string {
  if (!value || /[\\\x00-\x1f]/.test(value)) return '/releases';
  return /^\/(?:releases|admin\/releases)(?:\/|\?|#|$)/.test(value) ? value : '/releases';
}
