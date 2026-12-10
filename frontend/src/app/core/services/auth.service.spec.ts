import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AuthenticatedUser, AuthService } from './auth.service';

const user: AuthenticatedUser = {
  id: 12,
  nome_exibicao: 'Pessoa Autenticada',
  permissoes: [],
};

describe('AuthService', () => {
  let service: AuthService;
  let http: HttpTestingController;
  let currentUser: AuthenticatedUser | null = null;
  let state = '';
  let sessionError = '';

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
    service.currentUser$.subscribe((value) => (currentUser = value));
    service.sessionState$.subscribe((value) => (state = value));
    service.sessionError$.subscribe((value) => (sessionError = value));
  });

  afterEach(() => http.verify());

  it('restores a session with one request shared by concurrent checks', () => {
    let first = false;
    let second = false;
    service.restoreSession().subscribe((result) => (first = result));
    service.checkSession().subscribe((result) => (second = result));

    const request = http.expectOne('/api/v1/auth/me/');
    expect(request.request.method).toBe('GET');
    request.flush({ usuario: user });

    expect(first).toBe(true);
    expect(second).toBe(true);
    expect(currentUser).toEqual(user);
  });

  it('sets anonymous state only when the session endpoint rejects the session', () => {
    let authenticated: boolean | undefined;
    service.checkSession().subscribe((result) => (authenticated = result));
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Sessão ausente.' },
      { status: 403, statusText: 'Forbidden' },
    );

    expect(authenticated).toBe(false);
    expect(state).toBe('anonymous');
  });

  it('keeps a network error unavailable instead of treating it as anonymous', () => {
    service.checkSession().subscribe({ error: () => undefined });
    http.expectOne('/api/v1/auth/me/').error(new ProgressEvent('network error'));

    expect(state).toBe('unavailable');
    expect(sessionError).toContain('conectar ao Django');
  });

  it('keeps service failure distinct from logout and allows a later retry', () => {
    let failure: unknown;
    service.checkSession().subscribe({ error: (error) => (failure = error) });
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Indisponível.' },
      { status: 503, statusText: 'Service Unavailable' },
    );

    expect(failure).toBeTruthy();
    expect(state).toBe('unavailable');
    expect(sessionError).toContain('temporariamente indisponível');

    service.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });
    expect(state).toBe('authenticated');
    expect(sessionError).toBe('');
  });

  it('logs in with the CSRF endpoint and trusts the documented login user', () => {
    let completed = false;
    service.login('analista', 'senha de teste').subscribe(() => (completed = true));
    const csrf = http.expectOne('/api/v1/auth/csrf/');
    csrf.flush({ csrf_token: 'masked-csrf' });
    const login = http.expectOne('/api/v1/auth/login/');
    expect(login.request.method).toBe('POST');
    expect(login.request.body).toEqual({ username: 'analista', password: 'senha de teste' });
    expect(login.request.headers.get('X-CSRFToken')).toBe('masked-csrf');
    login.flush({ usuario: user, csrf_token: 'rotated-csrf' });

    expect(completed).toBe(true);
    expect(currentUser).toEqual(user);
    http.expectNone('/api/v1/auth/me/');
  });

  it('fetches a current CSRF token before logout and clears state after 204', () => {
    service.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });

    let completed = false;
    service.logout().subscribe(() => (completed = true));
    http.expectOne('/api/v1/auth/csrf/').flush({ csrf_token: 'current-csrf' });
    const request = http.expectOne('/api/v1/auth/logout/');
    expect(request.request.method).toBe('POST');
    expect(request.request.headers.get('X-CSRFToken')).toBe('current-csrf');
    request.flush(null, { status: 204, statusText: 'No Content' });

    expect(completed).toBe(true);
    expect(currentUser).toBeNull();
    expect(state).toBe('anonymous');
  });
});
