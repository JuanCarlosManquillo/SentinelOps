import { computed, Injectable, signal } from '@angular/core';

/** Guarda la API key y la URL del backend (en el navegador) y expone su estado por signals. */
@Injectable({ providedIn: 'root' })
export class SessionService {
  private static readonly KEY = 'sentinelops.apiKey';
  private static readonly URL = 'sentinelops.baseUrl';

  readonly apiKey = signal<string>(localStorage.getItem(SessionService.KEY) ?? '');
  readonly baseUrl = signal<string>(
    localStorage.getItem(SessionService.URL) ?? 'http://127.0.0.1:8000',
  );
  readonly isAuthenticated = computed(() => this.apiKey().length > 0);

  save(apiKey: string, baseUrl: string): void {
    const cleanUrl = baseUrl.replace(/\/+$/, '');
    localStorage.setItem(SessionService.KEY, apiKey);
    localStorage.setItem(SessionService.URL, cleanUrl);
    this.apiKey.set(apiKey);
    this.baseUrl.set(cleanUrl);
  }

  clear(): void {
    localStorage.removeItem(SessionService.KEY);
    this.apiKey.set('');
  }
}
