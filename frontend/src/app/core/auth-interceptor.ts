import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';

import { SessionService } from './session';

/** Anade la cabecera X-API-Key a cada peticion si hay una clave guardada. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const key = inject(SessionService).apiKey();
  if (!key) {
    return next(req);
  }
  return next(req.clone({ setHeaders: { 'X-API-Key': key } }));
};
