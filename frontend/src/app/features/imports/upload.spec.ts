import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter, Router, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { LocalFilePreviewService } from '../../core/services/local-file-preview.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import { Login } from '../auth/login';
import { LocalPreview } from './local-preview';
import { Upload } from './upload';
import { routes as appRoutes } from '../../app.routes';

@Component({
  selector: 'upload-flow-test-host',
  standalone: true,
  template: '<router-outlet />',
  imports: [RouterOutlet],
})
class UploadFlowTestHost {}

@Component({ selector: 'upload-flow-result-page', standalone: true, template: '<p>Importação recebida</p>' })
class UploadResultPage {}

const user = { id: 5, nome_exibicao: 'Analista', permissoes: [] };

describe('Local import selection and preview routes', () => {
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
          { path: 'importacoes/previa', component: LocalPreview },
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
    return fixture.debugElement.query(By.directive(RouterOutlet)).injector.get(RouterOutlet).component as T;
  }

  async function openSelection(): Promise<Upload> {
    await router.navigateByUrl('/importacoes/nova');
    fixture.detectChanges();
    return activeComponent<Upload>();
  }

  async function createPreview(file = new File(['id_cliente;cidade\n10;Brasília'], 'clientes.csv')): Promise<void> {
    const preview = await TestBed.inject(LocalFilePreviewService).read(file, ';', '');
    pending.saveSelection({ file, delimiter: ';', sheetName: '' });
    pending.saveLocalPreview(preview);
  }

  it('keeps both import routes public', async () => {
    expect(appRoutes.find((route) => route.path === 'importacoes/nova')?.canActivate).toBeUndefined();
    expect(appRoutes.find((route) => route.path === 'importacoes/previa')?.canActivate).toBeUndefined();
    await openSelection();
    http.expectNone((request) => request.url.startsWith('/api/'));
  });

  it('navigates from selection to a local preview while preserving file/options and making no API calls', async () => {
    const upload = await openSelection();
    const file = new File(['id_cliente;cidade\n10;Brasília'], 'clientes.csv', { type: 'text/csv' });
    upload.selectedFile = file;
    upload.delimiter = ';';
    await upload.viewPreview();
    await fixture.whenStable();
    fixture.detectChanges();

    expect(router.url).toBe('/importacoes/previa');
    expect(pending.getSelection()?.file).toBe(file);
    expect(pending.getSelection()?.delimiter).toBe(';');
    expect(pending.getLocalPreview()?.recordCount).toBe(1);
    expect(fixture.nativeElement.textContent).toContain('prévia local');
    expect(fixture.nativeElement.querySelector('table')).not.toBeNull();
    http.expectNone((request) => request.url.startsWith('/api/'));
  });

  it('accepts a dropped file and stores its selection for the local preview', async () => {
    const upload = await openSelection();
    const file = new File(['conteudo'], 'clientes.csv', { type: 'text/csv' });
    const event = {
      preventDefault: vi.fn(),
      dataTransfer: { files: [file] },
    } as unknown as DragEvent;

    upload.onDragOver(event);
    expect(upload.isDragOver).toBe(true);
    upload.onDrop(event);

    expect(event.preventDefault).toHaveBeenCalled();
    expect(upload.isDragOver).toBe(false);
    expect(upload.selectedFile).toBe(file);
    expect(pending.getSelection()?.file).toBe(file);
    http.expectNone((request) => request.url.startsWith('/api/'));
  });

  it('removes the selected file and clears the saved local selection', async () => {
    const upload = await openSelection();
    const file = new File(['id_cliente\n1'], 'clientes.csv', { type: 'text/csv' });
    upload.selectedFile = file;
    pending.saveSelection({ file, delimiter: ';', sheetName: '' });
    const input = document.createElement('input');
    input.type = 'file';

    upload.removeSelectedFile(input);

    expect(upload.selectedFile).toBeNull();
    expect(pending.getSelection()).toBeNull();
    expect(input.value).toBe('');
  });

  it('does not replace a file while an official upload is pending', async () => {
    const upload = await openSelection();
    const original = new File(['original'], 'original.csv', { type: 'text/csv' });
    const replacement = new File(['replacement'], 'replacement.csv', { type: 'text/csv' });
    pending.save({ file: original, delimiter: ';', sheetName: '' });
    upload.isPendingUpload = true;
    const event = {
      preventDefault: vi.fn(),
      dataTransfer: { files: [replacement] },
    } as unknown as DragEvent;

    upload.onDrop(event);

    expect(upload.selectedFile).toBeNull();
    expect(pending.get()?.file).toBe(original);
    expect(pending.getSelection()?.file).toBe(original);
  });

  it('keeps selection controls short and returns to the same file/options to change them', async () => {
    const upload = await openSelection();
    const file = new File(['a,b\n1,2'], 'clientes.csv', { type: 'text/csv' });
    upload.selectedFile = file;
    upload.delimiter = ',';
    expect(fixture.nativeElement.querySelector('table')).toBeNull();
    await upload.viewPreview();
    fixture.detectChanges();
    expect(router.url).toBe('/importacoes/previa');
    expect(fixture.nativeElement.querySelector('table')).not.toBeNull();

    activeComponent<LocalPreview>().backToSelection();
    await fixture.whenStable();
    fixture.detectChanges();
    const restored = activeComponent<Upload>();
    expect(router.url).toBe('/importacoes/nova');
    expect(restored.selectedFile).toBe(file);
    expect(restored.delimiter).toBe(',');
    expect(fixture.nativeElement.querySelector('table')).toBeNull();
  });

  it('returns to selection with an explanatory message when preview state is missing', async () => {
    await router.navigateByUrl('/importacoes/previa');
    await fixture.whenStable();
    fixture.detectChanges();

    expect(router.url).toContain('/importacoes/nova');
    expect(fixture.nativeElement.textContent).toContain('A prévia não está mais disponível');
  });

  it('requires login only after official treatment is started and resumes the same file after login', async () => {
    const file = new File(['id_cliente;cidade\n10;Brasília'], 'clientes.csv', { type: 'text/csv' });
    await createPreview(file);
    await router.navigateByUrl('/importacoes/previa');
    fixture.detectChanges();
    activeComponent<LocalPreview>().startOfficialTreatment();
    await fixture.whenStable();

    expect(pending.get()?.file).toBe(file);
    const sessionRequest = http.expectOne('/api/v1/auth/me/');
    sessionRequest.flush({ detail: 'Sessão ausente.' }, { status: 403, statusText: 'Forbidden' });
    await fixture.whenStable();
    fixture.detectChanges();
    expect(router.url).toContain('/entrar');

    const login = activeComponent<Login>();
    login.username = 'analista';
    login.password = 'senha';
    login.onSubmit();
    http.expectOne('/api/v1/auth/csrf/').flush({ csrf_token: 'csrf-login' });
    http.expectOne('/api/v1/auth/login/').flush({ usuario: user, csrf_token: 'csrf-rotated' });
    await fixture.whenStable();
    fixture.detectChanges();

    const uploadRequest = http.expectOne('/api/v1/importacoes/upload/');
    const body = uploadRequest.request.body as FormData;
    expect((body.get('arquivo') as File).name).toBe('clientes.csv');
    uploadRequest.flush({
      id: 'import-id', nome_original: 'clientes.csv', formato: 'csv', tamanho_bytes: file.size,
      status_validacao: 'pendente', mensagem_validacao: null, colunas: ['id_cliente', 'cidade'],
      total_linhas: 1, abas: [], aba_selecionada: '',
    });
    await fixture.whenStable();
    expect(router.url).toBe('/importacoes/import-id');
    expect(pending.hasPendingUpload()).toBe(false);
    expect(pending.getSelection()?.file).toBe(file);
    expect(pending.getLocalPreview()?.recordCount).toBe(1);
    http.expectNone('/api/v1/importacoes/upload/');
  });

  it('starts the official upload for an authenticated user without duplicate requests', async () => {
    const auth = TestBed.inject(AuthService);
    auth.checkSession().subscribe();
    http.expectOne('/api/v1/auth/me/').flush({ usuario: user });
    const file = new File(['id_cliente\n1'], 'clients.csv');
    await createPreview(file);
    await router.navigateByUrl('/importacoes/previa');
    fixture.detectChanges();
    const preview = activeComponent<LocalPreview>();
    preview.startOfficialTreatment();
    preview.startOfficialTreatment();
    await fixture.whenStable();

    const uploadRequest = http.expectOne('/api/v1/importacoes/upload/');
    expect((uploadRequest.request.body as FormData).get('arquivo')).toBe(file);
    uploadRequest.flush({
      id: 'auth-import', nome_original: file.name, formato: 'csv', tamanho_bytes: file.size,
      status_validacao: 'pendente', mensagem_validacao: null, colunas: ['id_cliente'],
      total_linhas: 1, abas: [], aba_selecionada: '',
    });
    await fixture.whenStable();
    expect(router.url).toBe('/importacoes/auth-import');
    expect(pending.getSelection()?.file).toBe(file);
    expect(pending.getLocalPreview()?.recordCount).toBe(1);
    http.expectNone('/api/v1/importacoes/upload/');
  });
});
