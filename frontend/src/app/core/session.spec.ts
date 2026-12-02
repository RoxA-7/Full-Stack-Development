import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AuthApi, resumeUrl } from './auth-api';
import { Account, Session, mayManageComment, requireSession, sessionInterceptor } from './session';

const member: Account = { id: 'member-id', username: 'listener', role: 'user', created_at: '' };
const admin: Account = { ...member, id: 'admin-id', role: 'admin' };

describe('Side A session', () => {
  beforeEach(() => {
    sessionStorage.removeItem('side-a.session');
    TestBed.configureTestingModule({ providers: [provideHttpClient(withInterceptors([sessionInterceptor])), provideHttpClientTesting()] });
  });
  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
    sessionStorage.removeItem('side-a.session');
  });

  it('shows moderation only for a verified admin or the same author ID', () => {
    expect(mayManageComment(null, member.id)).toBe(false);
    expect(mayManageComment(member, admin.id)).toBe(false);
    expect(mayManageComment(member, member.id)).toBe(true);
    expect(mayManageComment(admin, member.id)).toBe(true);
  });

  it('attaches the token to marked first-party requests, not public or external requests', () => {
    const session = TestBed.inject(Session);
    const client = TestBed.inject(HttpClient);
    const http = TestBed.inject(HttpTestingController);
    session.accept('token', member);
    client.get('/api/v1/releases').subscribe();
    client.get('https://example.com/api/v1/releases', { context: requireSession() }).subscribe();
    client.get('/api/v1/auth/me', { context: requireSession() }).subscribe();
    const publicRequest = http.expectOne('/api/v1/releases');
    const external = http.expectOne('https://example.com/api/v1/releases');
    const protectedRequest = http.expectOne('/api/v1/auth/me');
    expect(publicRequest.request.headers.has('Authorization')).toBe(false);
    expect(external.request.headers.has('Authorization')).toBe(false);
    expect(protectedRequest.request.headers.get('Authorization')).toBe('Bearer token');
    [publicRequest, external, protectedRequest].forEach(req => req.flush({ data: {} }));
  });

  it('does not clear a newer login when an older request later receives 401', () => {
    const session = TestBed.inject(Session);
    const client = TestBed.inject(HttpClient);
    const http = TestBed.inject(HttpTestingController);
    session.accept('old', member);
    client.get('/api/v1/auth/me', { context: requireSession() }).subscribe({ error: () => undefined });
    const late = http.expectOne('/api/v1/auth/me');
    session.accept('new', admin);
    late.flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(session.account()).toBe(admin);
    client.get('/api/v1/auth/me', { context: requireSession() }).subscribe({ error: () => undefined });
    http.expectOne('/api/v1/auth/me').flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(session.account()).toBeNull();
    expect(sessionStorage.getItem('side-a.session')).toBeNull();
  });

  it('coalesces session restoration and only enables admin after /me', () => {
    sessionStorage.setItem('side-a.session', 'saved');
    const auth = TestBed.inject(AuthApi);
    const session = TestBed.inject(Session);
    const http = TestBed.inject(HttpTestingController);
    const observations: (Account | null)[] = [];
    auth.restore().subscribe(account => observations.push(account));
    auth.restore().subscribe(account => observations.push(account));
    expect(session.isAdmin()).toBe(false);
    http.expectOne('/api/v1/auth/me').flush({ data: { user: admin } });
    expect(observations).toEqual([admin, admin]);
    expect(session.isAdmin()).toBe(true);
  });

  it('resumes catalogue paths but rejects external and unrelated destinations', () => {
    expect(resumeUrl('/releases/id/tracks/track')).toBe('/releases/id/tracks/track');
    expect(resumeUrl('/admin/releases/new')).toBe('/admin/releases/new');
    expect(resumeUrl('/library')).toBe('/releases');
    for (const path of ['//example.com', 'https://example.com', '/sign-in', '/releases\\example.com']) {
      expect(resumeUrl(path)).toBe('/releases');
    }
  });
});
