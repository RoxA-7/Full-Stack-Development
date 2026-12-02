import { CurrencyPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { map } from 'rxjs';
import { remoteRequest } from '../core/remote-state';
import { CURRENCIES, Currency, ShopToolsApi } from '../core/shop-tools-api';
import { ArchiveDialog } from './archive-dialog';

/** Small, optional exchange-rate converter. Shop discovery has its own page. */
@Component({
  selector: 'app-market-tools',
  imports: [CurrencyPipe, ArchiveDialog],
  templateUrl: './market-tools.html',
  styles: `:host { display: flex; } :host > button { width: 100%; min-height: 2rem; padding-inline: .22rem; font-size: .75rem; }`,
})
export class MarketTools {
  private readonly api = inject(ShopToolsApi);
  protected readonly conversion = remoteRequest((pair: { amount: number; from: Currency; to: Currency }) =>
    this.api.rate(pair.from, pair.to).pipe(map(rate => rate && { ...pair, ...rate })),
  );
  protected readonly currencies = CURRENCIES;

  protected convert(amount: number, base: string, quote: string): void {
    const from = this.currencies.find(value => value === base);
    const to = this.currencies.find(value => value === quote);
    if (!from || !to || !Number.isFinite(amount) || amount < 0 || amount > 1_000_000) return;
    this.conversion.run({ amount, from, to });
  }
}
