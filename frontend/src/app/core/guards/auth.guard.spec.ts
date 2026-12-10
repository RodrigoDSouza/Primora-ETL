import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, RouterOutlet } from '@angular/router';
import { authGuard } from './auth.guard';

@Component({ selector: 'guard-test-host', standalone: true, template: '<router-outlet />', imports: [RouterOutlet] })
class GuardTestHost {}

@Component({ selector: 'guard-protected-page', standalone: true, template: '<p>Conteúdo protegido</p>' })
class ProtectedPage {}

@Component({ selector: 'guard-login-page', standalone: true, template: '<p>Entrar</p>' })
class LoginPage {}

describe('authGuard', () => {
  let http: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [GuardTestHost],
      providers: [
        provideRouter([
          { path: '', component: GuardTestHost },
          { path: 'privado', component: ProtectedPage, canActivate: [authGuard] },
          { path: 'entrar', component: LoginPage },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
  });

  afterEach(() => http.verify());

  it('redirects an anonymous user to login and preserves the internal URL', async () => {
    const fixture = TestBed.createComponent(GuardTestHost);
    fixture.detectChanges();
    const navigation = router.navigateByUrl('/privado?aba=pendentes');
    await new Promise((resolve) => setTimeout(resolve, 0));
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Sessão ausente.' },
      { status: 403, statusText: 'Forbidden' },
    );
    await navigation;

    expect(router.url).toContain('/entrar');
    expect(router.parseUrl(router.url).queryParams['returnUrl']).toBe('/privado?aba=pendentes');
  });

  it('does not redirect an operational failure as if it were logout', async () => {
    const fixture = TestBed.createComponent(GuardTestHost);
    fixture.detectChanges();
    const navigation = router.navigateByUrl('/privado');
    await new Promise((resolve) => setTimeout(resolve, 0));
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Indisponível.' },
      { status: 503, statusText: 'Service Unavailable' },
    );
    await navigation;

    expect(router.url).toBe('/');
  });
});
