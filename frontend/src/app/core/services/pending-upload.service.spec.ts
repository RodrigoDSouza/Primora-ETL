import { TestBed } from '@angular/core/testing';
import { PendingUploadService } from './pending-upload.service';

describe('PendingUploadService', () => {
  let service: PendingUploadService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(PendingUploadService);
  });

  it('keeps the selected file and options in memory until cleared', () => {
    const file = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    const selection = { file, delimiter: ',', sheetName: '' };

    service.saveSelection(selection);

    expect(service.getSelection()).toEqual(selection);
    service.clearSelection();
    expect(service.getSelection()).toBeNull();
  });

  it('completes the temporary upload while preserving the selection for the validation stage', () => {
    const file = new File(['10'], 'clients.csv', { type: 'text/csv' });
    const selection = { file, delimiter: ';', sheetName: '' };
    service.save(selection);

    expect(service.get()).toEqual(selection);
    expect(service.beginUpload()).toBe(true);

    service.saveTemporaryImport({
      id: 'temporary-id',
      accessToken: 'one-time-secret',
      nome_original: 'clients.csv',
      formato: 'csv',
      tamanho_bytes: file.size,
      status_validacao: 'pendente',
      mensagem_validacao: null,
      colunas: ['id_cliente'],
      total_linhas: 1,
      abas: [],
      aba_selecionada: '',
    });
    service.complete();

    expect(service.get()).toBeNull();
    expect(service.hasPendingUpload()).toBe(false);
    expect(service.getSelection()?.file).toBe(file);
    expect(service.getTemporaryImport('temporary-id')?.accessToken).toBe('one-time-secret');
    expect(service.beginUpload()).toBe(true);
  });

  it('prevents duplicate upload claims and refuses to silently replace a pending file', () => {
    const first = new File(['first'], 'first.csv', { type: 'text/csv' });
    const second = new File(['second'], 'second.csv', { type: 'text/csv' });
    expect(service.save({ file: first, delimiter: ';', sheetName: '' })).toBe(true);
    expect(service.save({ file: second, delimiter: ',', sheetName: '' })).toBe(false);

    expect(service.beginUpload()).toBe(true);
    expect(service.beginUpload()).toBe(false);
    expect(service.cancel()).toBe(false);
    service.finishUpload();
    expect(service.beginUpload()).toBe(true);
  });
});
