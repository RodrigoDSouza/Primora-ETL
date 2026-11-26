import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import {
  BehaviorSubject,
  Observable,
  catchError,
  finalize,
  map,
  of,
  shareReplay,
  switchMap,
  tap,
  throwError,
} from 'rxjs';

export interface AuthenticatedUser {
  id: number;
  nome_exibicao: string;
  permissoes: string[];
}

export type SessionState = 'loading' | 'authenticated' | 'anonymous' | 'unavailable';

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

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly currentUserSubject = new BehaviorSubject<AuthenticatedUser | null>(null);
  private readonly sessionStateSubject = new BehaviorSubject<SessionState>('loading');
  private sessionCheck$: Observable<boolean> | null = null;

  readonly currentUser$ = this.currentUserSubject.asObservable();
  readonly sessionState$ = this.sessionStateSubject.asObservable();

  login(username: string, password: string): Observable<void> {
    return this.getCsrfToken().pipe(
      switchMap((csrfToken) =>
        this.http.post<LoginResponse>(
          '/api/v1/auth/login/',
          { username, password },
          { headers: { 'X-CSRFToken': csrfToken } },
        ),
      ),
      tap((response) => this.setAuthenticated(response.usuario)),
      map(() => void 0),
      catchError((error: unknown) =>
        throwError(() => new Error(this.getErrorMessage(error))),
      ),
    );
  }

  me(): Observable<AuthenticatedUser> {
    return this.http.get<MeResponse>('/api/v1/auth/me/').pipe(
      map((response) => response.usuario),
      tap((user) => this.setAuthenticated(user)),
    );
  }

  /** Shared by app startup and route guards so concurrent checks make one request. */
  checkSession(): Observable<boolean> {
    const state = this.sessionStateSubject.value;
    if (state === 'authenticated') return of(true);
    if (state === 'anonymous') return of(false);
    return this.requestSessionCheck();
  }

  /** Rechecks Django after an API reports an authentication failure. */
  refreshSession(): Observable<boolean> {
    return this.requestSessionCheck();
  }

  private requestSessionCheck(): Observable<boolean> {
    if (this.sessionCheck$) return this.sessionCheck$;

    this.sessionStateSubject.next('loading');
    const request$ = this.me().pipe(
      map(() => true),
      catchError((error: HttpErrorResponse) => {
        if (error.status === 401 || error.status === 403) {
          this.setAnonymous();
          return of(false);
        }

        this.sessionStateSubject.next('unavailable');
        return throwError(() => error);
      }),
      finalize(() => (this.sessionCheck$ = null)),
      shareReplay({ bufferSize: 1, refCount: false }),
    );
    this.sessionCheck$ = request$;
    return request$;
  }

  restoreSession(): Observable<boolean> {
    return this.checkSession();
  }

  logout(): Observable<void> {
    return this.getCsrfToken().pipe(
      switchMap((csrfToken) =>
        this.http.post<void>('/api/v1/auth/logout/', null, {
          headers: { 'X-CSRFToken': csrfToken },
        }),
      ),
      tap(() => this.setAnonymous()),
      map(() => void 0),
      catchError((error: unknown) =>
        throwError(() => new Error(this.getErrorMessage(error))),
      ),
    );
  }

  private setAuthenticated(user: AuthenticatedUser): void {
    this.currentUserSubject.next(user);
    this.sessionStateSubject.next('authenticated');
  }

  private setAnonymous(): void {
    this.currentUserSubject.next(null);
    this.sessionStateSubject.next('anonymous');
  }

  private getCsrfToken(): Observable<string> {
    return this.http
      .get<CsrfResponse>('/api/v1/auth/csrf/')
      .pipe(map((response) => response.csrf_token));
  }

  private getErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const body = error.error as { detail?: unknown } | null;

      if (error.status === 0) return 'Não foi possível conectar ao servidor Django.';
      if (error.status === 400) return 'Usuário ou senha inválidos. Confira suas credenciais.';
      if (error.status === 403) return 'A verificação de segurança ou a sessão foi recusada. Atualize a página e tente novamente.';
      if (error.status === 429) return 'Limite de tentativas de login atingido. Aguarde antes de tentar novamente.';
      if (typeof body?.detail === 'string') return body.detail;
      if (error.status === 503) return 'O serviço de autenticação está temporariamente indisponível.';
    }

    return 'Ocorreu um erro durante a autenticação.';
  }
}
