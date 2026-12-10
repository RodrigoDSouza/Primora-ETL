import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';
import { AuthService } from '../services/auth.service';

export const authGuard: CanActivateFn = (_route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.checkSession().pipe(
    map((authenticated) =>
      authenticated
        ? true
        : router.createUrlTree(['/entrar'], {
            queryParams: { returnUrl: state.url },
          }),
    ),
    // An unavailable API is not evidence that the user logged out.
    catchError(() => of(false)),
  );
};
