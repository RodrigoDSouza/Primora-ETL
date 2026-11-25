
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import {
  BehaviorSubject,
  Observable,
  catchError,
  map,
  of,
  switchMap,
  tap,
  throwError,
} from 'rxjs';

export interface AuthenticatedUser {
  id: number;
  nome_exibicao: string;
  permissoes: string[];
}

interface CsrfResponse {
  csrf_token: string;
}

interface LoginResponse {
  usuario: AuthenticatedUser;
  csrf_token: string;
}

interface MeResponse {
  usuario: AuthenticatedUser;
}

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private readonly http = inject(HttpClient);

  private readonly currentUserSubject =
    new BehaviorSubject<AuthenticatedUser | null>(null);

  readonly currentUser$ = this.currentUserSubject.asObservable();

  login(username: string, password: string): Observable<void> {
    return this.getCsrfToken().pipe(
      switchMap((csrfToken) =>
        this.http.post<LoginResponse>(
          '/api/v1/auth/login/',
          { username, password },
          {
            headers: { 'X-CSRFToken': csrfToken },
          },
        ),
      ),
      tap((response) => {
        this.currentUserSubject.next(response.usuario);
      }),
      switchMap(() => this.me()),
      map(() => void 0),
      catchError((error: unknown) =>
        throwError(() => new Error(this.getErrorMessage(error))),
      ),
    );
  }

  me(): Observable<AuthenticatedUser> {
    return this.http.get<MeResponse>('/api/v1/auth/me/').pipe(
      map((response) => response.usuario),
      tap((user) => this.currentUserSubject.next(user)),
    );
  }

  checkSession(): Observable<boolean> {
    return this.me().pipe(
      map(() => true),
      catchError((error: HttpErrorResponse) => {
        if (error.status === 401 || error.status === 403) {
          this.currentUserSubject.next(null);
          return of(false);
        }

        return throwError(() => error);
      }),
    );
  }

  logout(): Observable<void> {
    return this.getCsrfToken().pipe(
      switchMap((csrfToken) =>
        this.http.post<void>(
          '/api/v1/auth/logout/',
          null,
          {
            headers: { 'X-CSRFToken': csrfToken },
          },
        ),
      ),
      tap(() => this.currentUserSubject.next(null)),
      map(() => void 0),
      catchError((error: unknown) =>
        throwError(() => new Error(this.getErrorMessage(error))),
      ),
    );
  }

  private getCsrfToken(): Observable<string> {
    return this.http
      .get<CsrfResponse>('/api/v1/auth/csrf/')
      .pipe(map((response) => response.csrf_token));
  }

  private getErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const body = error.error as { detail?: unknown } | null;

      if (error.status === 0) {
        return 'Não foi possível conectar ao servidor Django.';
      }

      if (error.status === 400) {
        return 'Usuário ou senha inválidos. Confira suas credenciais.';
      }

      if (error.status === 403) {
        return 'A verificação de segurança ou a sessão foi recusada. Atualize a página e tente novamente.';
      }

      if (error.status === 429) {
        return 'Limite de tentativas de login atingido. Aguarde antes de tentar novamente.';
      }

      if (typeof body?.detail === 'string') {
        return body.detail;
      }

      if (error.status === 503) {
        return 'O serviço de autenticação está temporariamente indisponível.';
      }
    }

    return 'Ocorreu um erro durante a autenticação.';
  }
}
