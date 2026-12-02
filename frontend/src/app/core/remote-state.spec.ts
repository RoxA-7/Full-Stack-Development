import { createEnvironmentInjector, EnvironmentInjector, runInInjectionContext } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { of, Subject, throwError } from 'rxjs';
import { remoteRequest } from './remote-state';

describe('user-triggered remote request', () => {
  it('starts only on demand, replaces a pending read and clears the latest result', () => {
    const first = new Subject<string>();
    const second = new Subject<string>();
    const loads: string[] = [];
    const request = TestBed.runInInjectionContext(() => remoteRequest((term: string) => {
      loads.push(term);
      return term === 'first' ? first : second;
    }));
    expect(request.state()).toBeNull();
    expect(loads).toEqual([]);
    request.run('first');
    expect(request.state()).toEqual({ kind: 'loading' });
    request.run('second');
    expect(first.observed).toBe(false);
    first.next('stale');
    expect(request.state()).toEqual({ kind: 'loading' });
    second.next('latest');
    expect(request.state()).toEqual({ kind: 'ready', result: 'latest' });
    request.clear();
    expect(second.observed).toBe(false);
    expect(request.state()).toBeNull();
  });

  it('can retry the same input after a failure and distinguishes an empty result from no request', () => {
    let attempts = 0;
    const request = TestBed.runInInjectionContext(() => remoteRequest((_term: string) =>
      ++attempts === 1 ? throwError(() => new Error('Unavailable')) : of(null),
    ));
    request.run('same input');
    expect(request.state()?.kind).toBe('error');
    request.run('same input');
    expect(request.state()).toEqual({ kind: 'ready', result: null });
  });

  it('cancels an active read when its injection context is destroyed', () => {
    const scope = createEnvironmentInjector([], TestBed.inject(EnvironmentInjector));
    const pending = new Subject<string>();
    const request = runInInjectionContext(scope, () => remoteRequest((_term: string) => pending));
    request.run('query');
    expect(pending.observed).toBe(true);
    scope.destroy();
    expect(pending.observed).toBe(false);
  });
});
