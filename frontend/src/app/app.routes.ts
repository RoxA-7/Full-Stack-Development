import { inject } from '@angular/core';
import { RedirectFunction, Router, Routes } from '@angular/router';
import { AccountMode } from './core/account-prompt';
import { adminGuard } from './core/auth-api';

function promptOnCatalogue(mode: AccountMode): RedirectFunction {
  return ({ queryParams }) => inject(Router).createUrlTree(['/releases'], {
    queryParams: { account: mode, next: typeof queryParams['next'] === 'string' ? queryParams['next'] : null },
  });
}

/** Lazy-loaded feature routes; only catalogue editor routes require an administrator. */
export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'releases' },
  { path: 'releases', title: 'Catalogue | Side A', loadComponent: () => import('./features/catalogue/catalogue').then(m => m.Catalogue) },
  { path: 'releases/:releaseId', title: 'Release edition | Side A', loadComponent: () => import('./features/release/release-detail').then(m => m.ReleaseDetail) },
  { path: 'releases/:releaseId/tracks/:trackId', title: 'Track discussion | Side A', loadComponent: () => import('./features/discussion/discussion').then(m => m.Discussion) },
  { path: 'record-shops', title: 'Find record shops | Side A', loadComponent: () => import('./features/shops/shop-finder').then(m => m.ShopFinder) },
  { path: 'sign-in', pathMatch: 'full', redirectTo: promptOnCatalogue('login') },
  { path: 'register', pathMatch: 'full', redirectTo: promptOnCatalogue('register') },
  { path: 'access-denied', title: 'Access denied | Side A', loadComponent: () => import('./features/account/access-denied').then(m => m.AccessDenied) },
  { path: 'admin/releases/new', title: 'Add release | Side A', canActivate: [adminGuard], loadComponent: () => import('./features/admin/release-editor').then(m => m.ReleaseEditor) },
  { path: 'admin/releases/:releaseId/edit', title: 'Edit release | Side A', canActivate: [adminGuard], loadComponent: () => import('./features/admin/release-editor').then(m => m.ReleaseEditor) },
  { path: 'admin/releases/:releaseId/tracks/new', title: 'Add track | Side A', canActivate: [adminGuard], loadComponent: () => import('./features/admin/track-editor').then(m => m.TrackEditor) },
  { path: 'admin/releases/:releaseId/tracks/:trackId/edit', title: 'Edit track | Side A', canActivate: [adminGuard], loadComponent: () => import('./features/admin/track-editor').then(m => m.TrackEditor) },
  { path: '**', redirectTo: 'releases' },
];
