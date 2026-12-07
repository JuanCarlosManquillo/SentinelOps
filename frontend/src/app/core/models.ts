// Contratos que devuelve la API de SentinelOps (ver /docs del backend).

export type IncidentStatus = 'open' | 'investigating' | 'resolved';

export interface IncidentSummary {
  id: string;
  status: IncidentStatus;
  services: string[];
  started_at: string;
  ended_at: string | null;
}

export interface IncidentList {
  items: IncidentSummary[];
  next_cursor: string | null;
}

export interface Hypothesis {
  id: string;
  cause: string;
  confidence: number;
  rule: string;
  recommendation: string;
  evidence: string[];
}

export interface Incident {
  id: string;
  status: IncidentStatus;
  services: string[];
  started_at: string;
  ended_at: string | null;
  hypotheses: Hypothesis[];
}

export type TimelineKind = 'event' | 'anomaly' | 'deployment' | 'status_change';

export interface TimelineEntry {
  at: string;
  kind: TimelineKind;
  summary: string;
  detail: Record<string, string | number | boolean | null>;
}

export interface Timeline {
  incident_id: string;
  entries: TimelineEntry[];
}

export interface Explanation {
  incident_id: string;
  text: string;
  generated_by: string;
}

export interface FeedbackOut {
  id: string;
  hypothesis_id: string;
  verdict: string;
  author: string;
  created_at: string;
}

export interface ProbeOut {
  accepted: boolean;
  service: string;
  samples: number;
}
