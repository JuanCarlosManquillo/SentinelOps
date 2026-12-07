import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../core/api';
import { IncidentSummary } from '../../core/models';

@Component({
  selector: 'app-incidents',
  imports: [RouterLink, DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="head">
      <div>
        <h1>Incidentes</h1>
        <p class="muted">Lo que SentinelOps detecto y agrupo, del mas reciente al mas antiguo.</p>
      </div>
      <div class="head-right">
        <a class="btn-primary monitor-link" routerLink="/monitor">+ Monitorear URL</a>
        <div class="filters">
          @for (opt of filters; track opt.value) {
            <button
              type="button"
              [class.active]="status() === opt.value"
              (click)="setStatus(opt.value)"
            >
              {{ opt.label }}
            </button>
          }
        </div>
      </div>
    </div>

    @if (loading()) {
      <p class="state-msg">Cargando incidentes…</p>
    } @else if (error()) {
      <p class="state-msg error">{{ error() }}</p>
    } @else if (incidents().length === 0) {
      <div class="card empty">
        <h3>Sin incidentes</h3>
        <p class="muted">No hay nada que mostrar. Si todo funciona bien, es buena senal. 🟢</p>
      </div>
    } @else {
      <div class="grid">
        @for (inc of incidents(); track inc.id) {
          <a class="card incident" [routerLink]="['/incidents', inc.id]">
            <div class="row">
              <span class="badge" [class]="inc.status">{{ inc.status }}</span>
              <span class="faint mono id">{{ inc.id.slice(0, 8) }}</span>
            </div>
            <div class="services">{{ inc.services.join(', ') || 'servicio desconocido' }}</div>
            <div class="when faint">
              Inicio: {{ inc.started_at | date: 'medium' }}
              @if (inc.ended_at) {
                · Fin: {{ inc.ended_at | date: 'shortTime' }}
              }
            </div>
          </a>
        }
      </div>
    }
  `,
  styles: [
    `
      .head {
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        gap: 1rem;
        flex-wrap: wrap;
        margin-bottom: 1.6rem;
      }
      .head h1 { font-size: 1.6rem; }
      .head p { margin: 0.3rem 0 0; }
      .head-right { display: flex; flex-direction: column; align-items: flex-end; gap: 0.6rem; }
      .monitor-link { text-decoration: none; }
      .filters { display: flex; gap: 0.4rem; }
      .filters button { padding: 0.4rem 0.8rem; font-size: 0.82rem; }
      .filters button.active { border-color: var(--accent); color: var(--accent); background: var(--accent-glow); }

      .grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
        gap: 1rem;
      }
      .incident {
        display: block;
        padding: 1.1rem 1.2rem;
        transition: border-color 0.15s, transform 0.1s, box-shadow 0.15s;
      }
      .incident:hover {
        border-color: var(--accent);
        transform: translateY(-2px);
        box-shadow: 0 14px 34px rgba(0, 0, 0, 0.45), 0 0 0 1px var(--accent-glow);
      }
      .row { display: flex; justify-content: space-between; align-items: center; }
      .id { font-size: 0.8rem; }
      .services { font-size: 1.15rem; font-weight: 650; margin: 0.7rem 0 0.35rem; }
      .when { font-size: 0.8rem; }
      .empty { padding: 2.5rem; text-align: center; }
    `,
  ],
})
export class IncidentsPage {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly incidents = signal<IncidentSummary[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly status = signal<string>('');

  protected readonly filters = [
    { value: '', label: 'Todos' },
    { value: 'open', label: 'Abiertos' },
    { value: 'investigating', label: 'Investigando' },
    { value: 'resolved', label: 'Resueltos' },
  ];

  constructor() {
    this.load();
  }

  setStatus(value: string): void {
    this.status.set(value);
    this.load();
  }

  private load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api
      .listIncidents(this.status() || undefined)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (list) => {
          this.incidents.set(list.items);
          this.loading.set(false);
        },
        error: () => {
          this.error.set('No se pudo cargar. Revisa la URL, la API key y que el backend este arriba.');
          this.loading.set(false);
        },
      });
  }
}
