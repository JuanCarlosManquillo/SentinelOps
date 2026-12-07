import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { interval, switchMap } from 'rxjs';

import { ApiService } from '../../core/api';

type Phase = 'form' | 'monitoring' | 'timeout' | 'error';

@Component({
  selector: 'app-monitor',
  imports: [FormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="back faint" routerLink="/incidents">← Volver a incidentes</a>

    <div class="card panel">
      <h1>Monitorear una URL</h1>
      <p class="muted">
        SentinelOps sondea la URL desde el servidor (codigo HTTP y latencia). Si falla o se
        pone lenta, crea un incidente. Si el sitio esta sano, no habra nada que detectar.
      </p>

      @if (phase() === 'form' || phase() === 'error') {
        <label for="url">URL (http/https publico)</label>
        <input
          id="url"
          [(ngModel)]="url"
          placeholder="https://httpstat.us/503"
          (keyup.enter)="monitor()"
        />

        <label for="samples">Muestras (cada 1 s)</label>
        <input id="samples" type="number" [(ngModel)]="samples" min="10" max="300" />

        @if (phase() === 'error') {
          <p class="err">{{ errorMsg() }}</p>
        }
        <button class="btn-primary go" type="button" [disabled]="!url.trim()" (click)="monitor()">
          Monitorear
        </button>
        <p class="faint hint">Tarda ~1-2 min: hace falta una ventana de tiempo completa.</p>
      } @else if (phase() === 'monitoring') {
        <div class="working">
          <span class="spinner" aria-hidden="true"></span>
          <div>
            <strong>Monitoreando {{ service() }}…</strong>
            <p class="muted">Sondeando y analizando. Te llevamos al incidente en cuanto aparezca.</p>
          </div>
        </div>
      } @else {
        <div class="working">
          <div>
            <strong>El monitoreo sigue en curso.</strong>
            <p class="muted">
              Puede que el sitio respondiera bien (sin incidente) o que aun se este procesando.
            </p>
            <a class="btn-primary go inline" routerLink="/incidents">Ver incidentes</a>
          </div>
        </div>
      }
    </div>
  `,
  styles: [
    `
      .back { display: inline-block; margin-bottom: 1rem; font-size: 0.85rem; }
      .back:hover { color: var(--accent); }
      .panel { max-width: 560px; margin: 1rem auto; padding: 1.8rem; }
      .panel h1 { font-size: 1.4rem; }
      .panel > p { margin: 0.4rem 0 1rem; }
      label { display: block; font-size: 0.8rem; color: var(--text-dim); margin: 1rem 0 0.4rem; }
      .go { width: 100%; margin-top: 1.3rem; padding: 0.7rem; }
      .go.inline { display: inline-block; width: auto; text-align: center; margin-top: 0.9rem; }
      .hint { font-size: 0.78rem; margin: 0.8rem 0 0; text-align: center; }
      .err { color: var(--danger); font-size: 0.85rem; margin: 0.9rem 0 0; }

      .working { display: flex; gap: 1rem; align-items: center; padding: 1rem 0; }
      .working p { margin: 0.3rem 0 0; }
      .spinner {
        width: 28px;
        height: 28px;
        flex: none;
        border: 3px solid var(--border);
        border-top-color: var(--accent);
        border-radius: 50%;
        animation: spin 0.8s linear infinite;
      }
      @keyframes spin { to { transform: rotate(360deg); } }
    `,
  ],
})
export class MonitorPage {
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly phase = signal<Phase>('form');
  protected readonly service = signal('');
  protected readonly errorMsg = signal('');
  protected url = '';
  protected samples = 75;

  monitor(): void {
    const target = this.url.trim();
    if (!target) {
      return;
    }
    this.phase.set('monitoring');
    this.api
      .probeUrl(target, this.samples)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => {
          this.service.set(res.service);
          this.poll(res.service);
        },
        error: (err: HttpErrorResponse) => {
          this.errorMsg.set(
            err.status === 422
              ? 'URL no permitida: usa una direccion http/https publica.'
              : 'No se pudo iniciar el monitoreo. Revisa la conexion y la API key.',
          );
          this.phase.set('error');
        },
      });
  }

  private poll(service: string): void {
    let ticks = 0;
    // Cada 4 s revisamos si ya aparecio un incidente de ese servicio; al verlo, navegamos.
    interval(4000)
      .pipe(
        switchMap(() => this.api.listIncidents()),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe({
        next: (list) => {
          ticks += 1;
          const hit = list.items.find((inc) => inc.services.includes(service));
          if (hit) {
            this.router.navigate(['/incidents', hit.id]);
          } else if (ticks >= 40) {
            this.phase.set('timeout');
          }
        },
      });
  }
}
