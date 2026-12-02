import { provideHttpClient } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';

it('provides a keyboard skip link and a catalogue entry in the application shell', () => {
  TestBed.configureTestingModule({ imports: [App], providers: [provideRouter([]), provideHttpClient()] });
  const fixture = TestBed.createComponent(App);
  fixture.detectChanges();
  const host: HTMLElement = fixture.nativeElement;
  expect(host.querySelector('a.skip-link')?.getAttribute('href')).toBe('#main-content');
  expect(host.querySelector('main')?.id).toBe('main-content');
  expect(host.querySelector('nav a.nav-link')?.getAttribute('href')).toBe('/releases');
});
