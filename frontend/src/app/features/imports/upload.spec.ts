import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { LocalFilePreviewService } from '../../core/services/local-file-preview.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import { Upload } from './upload';
import { routes as appRoutes } from '../../app.routes';

describe('Extração com prévia local integrada', () => {
  let fixture: ComponentFixture<Upload>;
  let router: Router;
  let http: HttpTestingController;
  let pending: PendingUploadService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Upload],
      providers: [
        provideRouter([{ path: 'importacoes/nova', component: Upload }]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();

    router = TestBed.inject(Router);
    http = TestBed.inject(HttpTestingController);
    pending = TestBed.inject(PendingUploadService);
    fixture = TestBed.createComponent(Upload);
    fixture.detectChanges();
  });

  afterEach(() => {
    http.verify();
    pending.clear();
  });

  it('envia o arquivo ao endpoint temporário e mantém a credencial somente no serviço em memória', () => {
    const component = fixture.componentInstance;
    const file = new File(['id_cliente;email\\n1;'], 'clientes.csv', { type: 'text/csv' });
    component.selectedFile = file;
    component.localPreview = {
      columns: ['id_cliente', 'email'],
      rows: [[1, null]],
      recordCount: 1,
      sampleRows: [[1, null]],
      sheetNames: [],
      selectedSheet: '',
      missingRequiredColumns: [],
      emptyFieldCount: 1,
    };

    vi.spyOn(router, 'navigate').mockResolvedValue(true);
    component.startOfficialUpload();

    const request = http.expectOne('/api/v1/importacoes/upload-temporario/');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toBeInstanceOf(FormData);
    expect(request.request.body.get('arquivo')).toBe(file);
    request.flush({
      id: 'temporary-id',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: file.size,
      status_validacao: 'valido',
      mensagem_validacao: null,
      colunas: ['id_cliente', 'email'],
      total_linhas: 1,
      abas: [],
      aba_selecionada: '',
      access_token: 'one-time-secret',
    });

    expect(pending.getTemporaryImport('temporary-id')?.accessToken).toBe('one-time-secret');
    expect(router.navigate).toHaveBeenCalledWith(
      ['/importacoes', 'temporary-id'],
      expect.objectContaining({ state: expect.any(Object) }),
    );
  });

  it('não registra mais uma rota independente para a prévia local', () => {
    expect(appRoutes.find((route) => route.path === 'importacoes/previa')).toBeUndefined();
  });

  it('exibe a prévia local dentro da Extração sem navegar para outra tela ou chamar a API', async () => {
    const file = new File(
      ['id_cliente;razao_social\n10;Padaria Exemplo'],
      'clientes.csv',
      { type: 'text/csv' },
    );
    const component = fixture.componentInstance;
    component.selectedFile = file;
    component.delimiter = ';';

    await component.viewPreview();
    fixture.detectChanges();

    expect(component.localPreview?.recordCount).toBe(1);
    expect(pending.getLocalPreview()?.recordCount).toBe(1);
    expect(router.url).not.toBe('/importacoes/previa');
    expect(fixture.nativeElement.textContent).toContain('Prévia dos registros');
    expect(fixture.nativeElement.querySelector('table')).not.toBeNull();
    http.expectNone((request) => request.url.startsWith('/api/'));
  });

  it('mantém o arquivo e as opções selecionadas ao gerar a prévia local', async () => {
    const file = new File(['id_cliente,cidade\n10,Brasília'], 'clientes.csv');
    const component = fixture.componentInstance;
    component.selectedFile = file;
    component.delimiter = ',';

    await component.viewPreview();

    expect(pending.getSelection()?.file).toBe(file);
    expect(pending.getSelection()?.delimiter).toBe(',');
    expect(component.localPreview?.columns).toEqual(['id_cliente', 'cidade']);
  });

  it('limpa a prévia quando o usuário remove o arquivo', async () => {
    const file = new File(['id_cliente\n10'], 'clientes.csv');
    const component = fixture.componentInstance;
    component.selectedFile = file;
    await component.viewPreview();
    expect(component.localPreview).not.toBeNull();

    const input = document.createElement('input');
    input.type = 'file';
    component.removeSelectedFile(input);

    expect(component.selectedFile).toBeNull();
    expect(component.localPreview).toBeNull();
    expect(pending.getSelection()).toBeNull();
  });

  it('não confunde a prévia local com validação oficial', async () => {
    const file = new File(['id_cliente;cidade\n10;Brasília'], 'clientes.csv');
    const component = fixture.componentInstance;
    component.selectedFile = file;
    await component.viewPreview();
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('A validação oficial será realizada pelo Django');
    http.expectNone((request) => request.url.startsWith('/api/'));
  });
});
