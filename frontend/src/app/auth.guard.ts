import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';

export const authGuard: CanActivateFn = () => {
  const authService = inject(AuthService);
  const router = inject(Router);

  // By the time this runs, the APP_INITIALIZER's silent refresh attempt
  // (see app.config.ts) has already resolved, so this check is reliable
  // even right after a page reload.
  if (authService.isLoggedIn()) {
    return true;
  }

  router.navigate(['/login']);
  return false;
};
