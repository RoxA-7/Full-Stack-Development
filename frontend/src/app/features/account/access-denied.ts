import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

/** Explain denied editor access without blocking public catalogue navigation. */
@Component({ imports: [RouterLink], template: `
  <div class="container app-container detail-layout">
    <section class="panel narrow-panel mx-auto">
      <p class="eyebrow">Catalogue management</p>
      <h1>Administrator access required</h1>
      <p>Your account can browse the catalogue and participate in track discussions, but can't administer records.</p>
      <a routerLink="/releases" class="btn btn-primary">Browse the catalogue</a>
    </section>
  </div>
` })
export class AccessDenied {}
