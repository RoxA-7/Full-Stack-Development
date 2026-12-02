import { Injectable, signal, untracked } from '@angular/core';
import { Release } from './catalogue-api';

interface RecentEdition { id: string; title: string; year: number | null; country: string | null; }
const STORAGE_KEY = 'side-a.recent-editions';
const LIMIT = 12;

function isRecent(value: unknown): value is RecentEdition {
  if (!value || typeof value !== 'object') return false;
  const row = value as Partial<RecentEdition>;
  return typeof row.id === 'string' && /^[a-f0-9]{24}$/.test(row.id) && typeof row.title === 'string' && row.title.length <= 300
    && (row.year === null || typeof row.year === 'number') && (row.country === null || typeof row.country === 'string');
}

/** Public edition history stays in this tab's session; it is not sent to the API. */
@Injectable({ providedIn: 'root' })
export class RecentEditions {
  private readonly rows = signal(this.read());
  readonly entries = this.rows.asReadonly();

  record(edition: Release): void {
    const row = { id: edition.id, title: edition.title?.trim().slice(0, 300) || 'Untitled release', year: edition.year ?? null, country: edition.country?.trim().slice(0, 120) || null };
    if (!isRecent(row)) return;
    const updated = [row, ...untracked(this.rows).filter(previous => previous.id !== row.id)].slice(0, LIMIT);
    this.rows.set(updated);
    try { sessionStorage.setItem(STORAGE_KEY, JSON.stringify(updated)); } catch { /* Keep the in-memory list if storage is unavailable. */ }
  }

  private read(): RecentEdition[] {
    try {
      const raw: unknown = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? '[]');
      return Array.isArray(raw) ? raw.filter(isRecent).slice(0, LIMIT) : [];
    } catch { return []; }
  }
}
