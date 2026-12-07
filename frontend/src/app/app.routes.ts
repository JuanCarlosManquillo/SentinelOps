import { Routes } from '@angular/router';

import { authGuard } from './core/auth-guard';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'incidents' },
  {
    path: 'login',
    loadComponent: () => import('./pages/login/login').then((m) => m.LoginPage),
  },
  {
    path: 'incidents',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/incidents/incidents').then((m) => m.IncidentsPage),
  },
  {
    path: 'monitor',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/monitor/monitor').then((m) => m.MonitorPage),
  },
  {
    path: 'incidents/:id',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./pages/incident-detail/incident-detail').then((m) => m.IncidentDetailPage),
  },
  { path: '**', redirectTo: 'incidents' },
];
