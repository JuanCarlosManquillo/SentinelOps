import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { ApiService } from '../../core/api';
import { Explanation, Hypothesis, Incident, Timeline } from '../../core/models';

const NEXT: Record<string, string[]> = {
  open: ['investigating', 'resolved'],
  investigating: ['resolved'],
  resolved: ['open'],
};

@Component({
  selector: 'app-incident-detail',
  imports: [RouterLink, DatePipe, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="back faint" routerLink="/incidents">← Volver a incidentes</a>

    @if (loading()) {
      <p class="state-msg">Cargando incidente…</p>
    } @else if (error()) {
      <p class="state-msg error">{{ error() }}</p>
    } @else if (incident(); as inc) {
      <header class="detail-head card">
        <div>
          <div class="row">
            <span class="badge" [class]="inc.status">{{ inc.status }}</span>
            <span class="faint mono">{{ inc.id }}</span>
          </div>
          <h1>{{ inc.services.join(', ') || 'servicio desconocido' }}</h1>
          <p class="faint">Inicio: {{ inc.started_at | date: 'medium' }}</p>
        </div>
        <div class="actions">
          <span class="faint small">Cambiar estado:</span>
          @for (next of nextStatuses(inc.status); track next) {
            <button type="button" (click)="changeStatus(inc.id, next)">{{ next }}</button>
          }
        </div>
      </header>

      <div class="columns">
        <section class="col">
          <h2 class="sec">Hipotesis</h2>
          @if (inc.hypotheses.length === 0) {
            <div class="card pad muted">Sin hipotesis: ninguna regla tuvo evidencias suficientes.</div>
          } @else {
            <div class="author-row">
              <label for="author" class="faint small">Tu nombre:</label>
              <input id="author" [(ngModel)]="author" />
            </div>
            @for (h of inc.hypotheses; track h.id) {
              <article class="card hyp">
                <div class="hyp-top">
                  <strong>{{ h.cause }}</strong>
                  <span class="conf mono">{{ (h.confidence * 100).toFixed(0) }}%</span>
                </div>
                <div class="bar"><span [style.width.%]="h.confidence * 100"></span></div>
                <div class="rule faint mono">regla: {{ h.rule }}</div>
                @if (h.recommendation) {
                  <p class="reco">💡 {{ h.recommendation }}</p>
                }
                <div class="feedback">
                  @if (feedback()[h.id]; as fb) {
                    <span class="fb-done" [class.bad]="fb === 'incorrect'">
                      {{ fb === 'correct' ? '✓ marcada como acertada' : '✕ marcada como incorrecta' }}
                    </span>
                  } @else {
                    <button type="button" (click)="rate(inc.id, h, 'correct')">👍 Acertada</button>
                    <button type="button" (click)="rate(inc.id, h, 'incorrect')">👎 No</button>
                  }
                </div>
              </article>
            }
          }

          <h2 class="sec">Explicacion</h2>
          <div class="card pad explanation">
            @if (explanation(); as ex) {
              <p class="exp-text">{{ ex.text }}</p>
              <span class="faint small mono">generado por: {{ ex.generated_by }}</span>
            } @else {
              <span class="muted">Cargando…</span>
            }
          </div>
        </section>

        <section class="col">
          <h2 class="sec">Linea de tiempo</h2>
          <div class="card pad">
            @if (timeline(); as tl) {
              @if (tl.entries.length === 0) {
                <span class="muted">Sin entradas.</span>
              } @else {
                <ol class="timeline">
                  @for (e of tl.entries; track $index) {
                    <li class="tl-item">
                      <span class="dot" [class]="e.kind"></span>
                      <div class="tl-body">
                        <div class="tl-summary">{{ e.summary }}</div>
                        <div class="faint small">
                          <span class="tl-kind mono">{{ e.kind }}</span>
                          · {{ e.at | date: 'medium' }}
                        </div>
                      </div>
                    </li>
                  }
                </ol>
              }
            } @else {
              <span class="muted">Cargando…</span>
            }
          </div>
        </section>
      </div>
    }
  `,
  styles: [
    `
      .back { display: inline-block; margin-bottom: 1rem; font-size: 0.85rem; }
      .back:hover { color: var(--accent); }

      .detail-head {
        display: flex;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
        padding: 1.3rem 1.4rem;
        margin-bottom: 1.6rem;
      }
      .detail-head h1 { font-size: 1.5rem; margin: 0.6rem 0 0.3rem; }
      .row { display: flex; align-items: center; gap: 0.7rem; }
      .actions { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; }
      .actions button { text-transform: capitalize; }
      .small { font-size: 0.78rem; }

      .columns { display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 1.5rem; }
      @media (max-width: 820px) { .columns { grid-template-columns: 1fr; } }
      .sec {
        font-size: 0.8rem;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        color: var(--text-faint);
        margin: 0.5rem 0 0.8rem;
      }
      .col .sec:not(:first-child) { margin-top: 1.8rem; }
      .pad { padding: 1.1rem 1.2rem; }

      .author-row { display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.8rem; }
      .author-row input { max-width: 200px; padding: 0.4rem 0.6rem; }

      .hyp { padding: 1rem 1.1rem; margin-bottom: 0.8rem; }
      .hyp-top { display: flex; justify-content: space-between; gap: 0.6rem; align-items: baseline; }
      .conf { color: var(--accent); font-weight: 650; }
      .bar { height: 6px; border-radius: 4px; background: var(--bg); margin: 0.6rem 0; overflow: hidden; }
      .bar span { display: block; height: 100%; background: linear-gradient(90deg, var(--accent-strong), var(--accent)); }
      .rule { font-size: 0.78rem; margin-top: 0.2rem; }
      .reco { font-size: 0.9rem; color: var(--text-dim); margin: 0.6rem 0 0.4rem; }
      .feedback { display: flex; gap: 0.4rem; margin-top: 0.6rem; }
      .feedback button { padding: 0.35rem 0.7rem; font-size: 0.82rem; }
      .fb-done { font-size: 0.82rem; color: var(--ok); }
      .fb-done.bad { color: var(--danger); }

      .exp-text { white-space: pre-line; line-height: 1.55; margin: 0 0 0.6rem; }

      .timeline { list-style: none; margin: 0; padding: 0; position: relative; }
      .timeline::before {
        content: "";
        position: absolute;
        left: 5px;
        top: 4px;
        bottom: 4px;
        width: 2px;
        background: var(--border);
      }
      .tl-item { position: relative; display: flex; gap: 0.9rem; padding: 0.5rem 0 0.9rem; }
      .dot {
        width: 12px;
        height: 12px;
        border-radius: 50%;
        margin-top: 2px;
        flex: none;
        z-index: 1;
        border: 2px solid var(--bg-elev);
      }
      .dot.event { background: var(--text-faint); }
      .dot.anomaly { background: var(--open); }
      .dot.deployment { background: var(--accent); }
      .dot.status_change { background: var(--investigating); }
      .tl-summary { font-size: 0.92rem; }
      .tl-kind { text-transform: uppercase; letter-spacing: 0.05em; }
    `,
  ],
})
export class IncidentDetailPage {
  private readonly api = inject(ApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly incident = signal<Incident | null>(null);
  protected readonly timeline = signal<Timeline | null>(null);
  protected readonly explanation = signal<Explanation | null>(null);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly feedback = signal<Record<string, string>>({});
  protected author = 'operador';

  private readonly id = this.route.snapshot.paramMap.get('id') ?? '';

  constructor() {
    this.load();
  }

  nextStatuses(current: string): string[] {
    return NEXT[current] ?? [];
  }

  changeStatus(id: string, status: string): void {
    this.api
      .setStatus(id, status)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (updated) => {
          this.incident.set(updated);
          this.reloadTimeline(id);
        },
        error: () => this.error.set('No se pudo cambiar el estado (transicion no permitida?).'),
      });
  }

  rate(id: string, hypothesis: Hypothesis, verdict: 'correct' | 'incorrect'): void {
    this.api
      .sendFeedback(id, hypothesis.id, verdict, this.author.trim() || 'operador')
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: () => this.feedback.update((f) => ({ ...f, [hypothesis.id]: verdict })),
        error: () => this.feedback.update((f) => ({ ...f, [hypothesis.id]: verdict })),
      });
  }

  private load(): void {
    if (!this.id) {
      this.error.set('Incidente no valido.');
      this.loading.set(false);
      return;
    }
    this.api
      .getIncident(this.id)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (inc) => {
          this.incident.set(inc);
          this.loading.set(false);
        },
        error: () => {
          this.error.set('No se pudo cargar el incidente.');
          this.loading.set(false);
        },
      });
    this.reloadTimeline(this.id);
    this.api
      .getExplanation(this.id)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({ next: (ex) => this.explanation.set(ex) });
  }

  private reloadTimeline(id: string): void {
    this.api
      .getTimeline(id)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({ next: (tl) => this.timeline.set(tl) });
  }
}
