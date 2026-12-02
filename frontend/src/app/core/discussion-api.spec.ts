import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { DiscussionApi } from './discussion-api';

it('uses the nested track path, excludes demos by default, and makes a text-only PATCH', () => {
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  const api = TestBed.inject(DiscussionApi);
  const http = TestBed.inject(HttpTestingController);
  const url = '/api/v1/releases/release/tracks/track/comments';
  api.list('release', 'track', 2, false).subscribe();
  const get = http.expectOne(r => r.method === 'GET' && r.url === url);
  expect(get.request.params.get('page')).toBe('2');
  expect(get.request.params.get('is_demo')).toBe('false');
  get.flush({ data: [] });
  api.update('release', 'track', 'comment', 'New text').subscribe();
  const patch = http.expectOne({ url: url + '/comment', method: 'PATCH' });
  expect(patch.request.body).toEqual({ text: 'New text' });
  patch.flush({ data: {} });
  http.verify();
});
