import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import { Upload } from './upload';

describe('Extração com envio direto para validação oficial', () => {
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

  it('envia o arquivo selecionado diretamente ao endpoint temporário', () => {
    const component = fixture.componentInstance;
    const file = new File(['id_cliente;email\\n1;'], 'clientes.csv', { type: 'text/csv' });
    component.selectedFile = file;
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

  it('não renderiza conferência local nem tabela de prévia na extração', () => {
    fixture.detectChanges();
    const text = fixture.nativeElement.textContent as string;
    expect(text).not.toContain('CONFERÊNCIA LOCAL');
    expect(text).not.toContain('Prévia dos registros');
    expect(fixture.nativeElement.querySelector('table')).toBeNull();
  });

  it('apresenta o botão de envio assim que um arquivo válido é selecionado', () => {
    const component = fixture.componentInstance;
    component.selectedFile = new File(['id_cliente;email\\n1;'], 'clientes.csv');
    fixture.detectChanges();

    const button = fixture.nativeElement.querySelector('button.button-primary') as HTMLButtonElement;
    expect(button.disabled).toBe(false);
    expect(button.textContent).toContain('Enviar para validação oficial');
  });

  it('limpa o arquivo selecionado ao removê-lo', () => {
    const component = fixture.componentInstance;
    component.selectedFile = new File(['id_cliente\\n10'], 'clientes.csv');
    const input = document.createElement('input');
    input.type = 'file';

    component.removeSelectedFile(input);

    expect(component.selectedFile).toBeNull();
    expect(pending.getSelection()).toBeNull();
  });
});
