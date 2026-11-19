
import { Injectable, inject } from '@angular/core';
import {
  HttpClient,
  HttpErrorResponse,
} from '@angular/common/http';
import {
  Observable,
  catchError,
  map,
  of,
  switchMap,
  throwError,
} from 'rxjs';

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private readonly http = inject(HttpClient);

  login(username: string, password: string): Observable<void> {
    const form = new URLSearchParams();
    form.set('username', username);
    form.set('password', password);

    return this.http
      .get('/conta/entrar/', { responseType: 'text' })
      .pipe(
        switchMap(() =>
          this.http.post('/conta/entrar/', form.toString(), {
            headers: {
              'Content-Type': 'application/x-www-form-urlencoded',
            },
            responseType: 'text',
          }),
        ),
        switchMap(() =>
          this.http.get<unknown>('/api/v1/importacoes/'),
        ),
        map(() => void 0),
        catchError((error: HttpErrorResponse) => {
          let message = 'Não foi possível realizar o login.';

          if (error.status === 403) {
            message =
              'Usuário ou senha inválidos, ou a sessão foi recusada. Confira suas credenciais e tente novamente.';
          } else if (error.status === 0) {
            message =
              'Não foi possível conectar ao servidor Django.';
          }

          return throwError(() => new Error(message));
        }),
      );
  }

  checkSession(): Observable<boolean> {
    return this.http.get<unknown>('/api/v1/importacoes/').pipe(
      map(() => true),
      catchError((error: HttpErrorResponse) => {
        if (error.status === 401 || error.status === 403) {
          return of(false);
        }

        return throwError(() => error);
      }),
    );
  }

  logout(): Observable<void> {
    return this.http
      .post('/conta/sair/', '', { responseType: 'text' })
      .pipe(map(() => void 0));
  }
}
