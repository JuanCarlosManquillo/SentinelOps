import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import {
  Explanation,
  FeedbackOut,
  Incident,
  IncidentList,
  ProbeOut,
  Timeline,
} from './models';
import { SessionService } from './session';

/** Unico punto que habla con la API de SentinelOps. Los componentes delegan aqui. */
@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly session = inject(SessionService);

  private base(): string {
    return `${this.session.baseUrl()}/api/v1`;
  }

  listIncidents(status?: string, cursor?: string): Observable<IncidentList> {
    let params = new HttpParams();
    if (status) {
      params = params.set('status', status);
    }
    if (cursor) {
      params = params.set('cursor', cursor);
    }
    return this.http.get<IncidentList>(`${this.base()}/incidents`, { params });
  }

  getIncident(id: string): Observable<Incident> {
    return this.http.get<Incident>(`${this.base()}/incidents/${id}`);
  }

  getTimeline(id: string): Observable<Timeline> {
    return this.http.get<Timeline>(`${this.base()}/incidents/${id}/timeline`);
  }

  getExplanation(id: string): Observable<Explanation> {
    return this.http.get<Explanation>(`${this.base()}/incidents/${id}/explanation`);
  }

  setStatus(id: string, status: string): Observable<Incident> {
    return this.http.patch<Incident>(`${this.base()}/incidents/${id}`, { status });
  }

  sendFeedback(
    id: string,
    hypothesisId: string,
    verdict: string,
    author: string,
  ): Observable<FeedbackOut> {
    const url = `${this.base()}/incidents/${id}/hypotheses/${hypothesisId}/feedback`;
    return this.http.post<FeedbackOut>(url, { verdict, author });
  }

  probeUrl(url: string, samples: number): Observable<ProbeOut> {
    return this.http.post<ProbeOut>(`${this.base()}/probe`, { url, samples });
  }
}
