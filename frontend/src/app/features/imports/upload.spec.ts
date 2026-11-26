import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter, Router, RouterOutlet } from '@angular/router';
import type { NgForm } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import { Login } from '../auth/login';
import { routes as appRoutes } from '../../app.routes';
import { Upload } from './upload';

@Component({
  selector: 'upload-flow-test-host',
  standalone: true,
  template: '<router-outlet />',
  imports: [RouterOutlet],
})
class UploadFlowTestHost {}

@Component({
  selector: 'upload-flow-result-page',
  standalone: true,
  template: '<p>Importação recebida</p>',
})
class UploadResultPage {}

const user = { id: 5, nome_exibicao: 'Analista', permissoes: [] };

describe('Upload authentication flow', () => {
  let fixture: ComponentFixture<UploadFlowTestHost>;
  let router: Router;
  let http: HttpTestingController;
  let pending: PendingUploadService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [UploadFlowTestHost],
      providers: [
        provideRouter([
          { path: 'importacoes/nova', component: Upload },
          { path: 'entrar', component: Login },
          { path: 'importacoes/:id', component: UploadResultPage },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
    router = TestBed.inject(Router);
    http = TestBed.inject(HttpTestingController);
    pending = TestBed.inject(PendingUploadService);
    fixture = TestBed.createComponent(UploadFlowTestHost);
    fixture.detectChanges();
  });

  afterEach(() => {
    http.verify();
    pending.clear();
  });

  function activeComponent<T>(): T {
    return fixture.debugElement.query(By.directive(RouterOutlet))
      .injector.get(RouterOutlet).component as T;
  }

  async function openUpload(): Promise<Upload> {
    await router.navigateByUrl('/importacoes/nova');
    fixture.detectChanges();
    return activeComponent<Upload>();
  }

  it('keeps the new import route public', async () => {
    expect(appRoutes.find((route) => route.path === 'importacoes/nova')?.canActivate)
      .toBeUndefined();
    await openUpload();
    http.expectNone('/api/v1/auth/me/');
  });

  it('preserves file/options through login and resumes one upload automatically', async () => {
    const upload = await openUpload();
    const file = new File(['id_cliente;razao_social'], 'clientes.csv', { type: 'text/csv' });
    upload.selectedFile = file;
    upload.delimiter = ',';
    upload.sheetName = 'Clientes';

    upload.onSubmit({ invalid: false } as NgForm);
    upload.onSubmit({ invalid: false } as NgForm);
    const sessionRequest = http.expectOne('/api/v1/auth/me/');
    expect(sessionRequest.request.method).toBe('GET');
    sessionRequest.flush({ detail: 'Sessão ausente.' }, { status: 403, statusText: 'Forbidden' });
    await fixture.whenStable();
    fixture.detectChanges();

    expect(router.url).toContain('/entrar');
    expect(pending.get()).toEqual({ file, delimiter: ',', sheetName: 'Clientes' });
    const login = activeComponent<Login>();
    login.username = 'analista';
    login.password = 'senha';
    login.onSubmit();
    http.expectOne('/api/v1/auth/csrf/').flush({ csrf_token: 'csrf-login' });
    const loginRequest = http.expectOne('/api/v1/auth/login/');
    expect(loginRequest.request.headers.get('X-CSRFToken')).toBe('csrf-login');
    loginRequest.flush({ usuario: user, csrf_token: 'csrf-rotated' });
    await fixture.whenStable();
    fixture.detectChanges();

    const uploads = http.match('/api/v1/importacoes/upload/');
    expect(uploads).toHaveLength(1);
    const formData = uploads[0].request.body as FormData;
    expect((formData.get('arquivo') as File).name).toBe('clientes.csv');
    expect(formData.get('delimitador')).toBe(',');
    expect(formData.get('aba')).toBe('Clientes');
    uploads[0].flush({
      id: 'import-id',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: file.size,
      status_validacao: 'pendente',
      mensagem_validacao: null,
      colunas: ['id_cliente', 'razao_social'],
      total_linhas: 1,
      abas: [],
      aba_selecionada: '',
    });
    await fixture.whenStable();

    expect(router.url).toBe('/importacoes/import-id');
    expect(pending.hasPendingUpload()).toBe(false);
    http.expectNone('/api/v1/importacoes/upload/');
  });

  it('keeps the draft and asks for login only when the session check confirms expiration', async () => {
    const auth = TestBed.inject(AuthService);
    auth.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });

    const upload = await openUpload();
    upload.selectedFile = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    upload.onSubmit({ invalid: false } as NgForm);
    const request = http.expectOne('/api/v1/importacoes/upload/');
    request.flush({ detail: 'Sessão expirada.' }, { status: 403, statusText: 'Forbidden' });
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Sessão ausente.' },
      { status: 403, statusText: 'Forbidden' },
    );
    await fixture.whenStable();

    expect(router.url).toContain('/entrar');
    expect(pending.hasPendingUpload()).toBe(true);
  });

  it('does not redirect a CSRF or permission 403 when me still confirms the session', async () => {
    const auth = TestBed.inject(AuthService);
    auth.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });

    const upload = await openUpload();
    upload.selectedFile = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    upload.onSubmit({ invalid: false } as NgForm);
    http.expectOne('/api/v1/importacoes/upload/').flush(
      { detail: 'Verificação CSRF recusada.' },
      { status: 403, statusText: 'Forbidden' },
    );
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });
    await fixture.whenStable();

    expect(router.url).toBe('/importacoes/nova');
    expect(upload.apiError).toContain('CSRF');
    expect(pending.hasPendingUpload()).toBe(true);
  });

  it('keeps validation errors on the import page without checking or prompting login', async () => {
    const auth = TestBed.inject(AuthService);
    auth.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });

    const upload = await openUpload();
    upload.selectedFile = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    upload.onSubmit({ invalid: false } as NgForm);
    http.expectOne('/api/v1/importacoes/upload/').flush(
      { detail: 'O arquivo não contém as colunas exigidas.' },
      { status: 400, statusText: 'Bad Request' },
    );
    http.expectNone('/api/v1/auth/me/');

    expect(router.url).toBe('/importacoes/nova');
    expect(upload.apiError).toContain('colunas exigidas');
    expect(pending.hasPendingUpload()).toBe(true);
  });

  it('clears a pending upload when the user explicitly cancels from login', async () => {
    const upload = await openUpload();
    upload.selectedFile = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    upload.onSubmit({ invalid: false } as NgForm);
    http.expectOne('/api/v1/auth/me/').flush(
      { detail: 'Sessão ausente.' },
      { status: 403, statusText: 'Forbidden' },
    );
    await fixture.whenStable();
    fixture.detectChanges();

    expect(pending.hasPendingUpload()).toBe(true);
    activeComponent<Login>().cancelPendingUpload();
    await fixture.whenStable();
    fixture.detectChanges();

    expect(router.url).toBe('/importacoes/nova');
    expect(pending.hasPendingUpload()).toBe(false);
    http.expectNone('/api/v1/importacoes/upload/');
  });
});
