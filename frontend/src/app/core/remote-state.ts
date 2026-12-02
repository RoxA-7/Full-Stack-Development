import { toSignal } from '@angular/core/rxjs-interop';
import { catchError, defer, map, Observable, of, startWith, Subject, switchMap } from 'rxjs';
import { requestMessage } from './catalogue-api';

/** Distinguish in-flight, successful and failed responses in templates. */
export type RemoteState<T> = { kind: 'loading' } | { kind: 'ready'; result: T } | { kind: 'error'; message: string };

/** Catch failures inside each request so later navigation and retries still work. */
export function remote<T>(source: Observable<T>): Observable<RemoteState<T>> {
  return source.pipe(
    map((result): RemoteState<T> => ({ kind: 'ready', result })),
    catchError((error: unknown) => of<RemoteState<T>>({ kind: 'error', message: requestMessage(error) })),
    startWith({ kind: 'loading' } as const),
  );
}

/** For user-triggered reads. Call in an injection context so destruction cancels the active read. */
export function remoteRequest<P, R>(load: (value: P) => Observable<R>) {
  const requests = new Subject<P | null>();
  const state = toSignal(requests.pipe(
    switchMap(value => value === null ? of(null) : remote(defer(() => load(value)))),
  ), { initialValue: null });
  return { state, run: (value: P) => requests.next(value), clear: () => requests.next(null) };
}
