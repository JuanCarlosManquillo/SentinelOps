import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';

import { SessionService } from '../../core/session';

@Component({
  selector: 'app-login',
  imports: [FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="login-wrap">
      <div class="card login">
        <h1>Conectar a SentinelOps</h1>
        <p class="muted">Pega una API key con permiso <span class="mono">incidents:read</span> y la URL del backend.</p>

        <label for="url">URL del backend</label>
        <input id="url" [(ngModel)]="baseUrl" placeholder="http://127.0.0.1:8000" />

        <label for="key">API key</label>
        <input id="key" [(ngModel)]="apiKey" type="password" placeholder="so_..." (keyup.enter)="connect()" />

        <button class="btn-primary connect" type="button" [disabled]="!apiKey().trim()" (click)="connect()">
          Entrar
        </button>
        <p class="faint hint">La clave se guarda solo en este navegador.</p>
      </div>
    </section>
  `,
  styles: [
    `
      .login-wrap { display: flex; justify-content: center; padding-top: 3rem; }
      .login { width: 100%; max-width: 420px; padding: 2rem; }
      .login h1 { font-size: 1.4rem; margin-bottom: 0.4rem; }
      label { display: block; font-size: 0.8rem; color: var(--text-dim); margin: 1rem 0 0.4rem; }
      .connect { width: 100%; margin-top: 1.4rem; padding: 0.7rem; }
      .hint { font-size: 0.78rem; margin: 0.8rem 0 0; text-align: center; }
    `,
  ],
})
export class LoginPage {
  private readonly session = inject(SessionService);
  private readonly router = inject(Router);

  protected readonly apiKey = signal('');
  protected readonly baseUrl = signal(this.session.baseUrl());

  connect(): void {
    const key = this.apiKey().trim();
    if (!key) {
      return;
    }
    this.session.save(key, this.baseUrl().trim() || 'http://127.0.0.1:8000');
    this.router.navigate(['/incidents']);
  }
}
