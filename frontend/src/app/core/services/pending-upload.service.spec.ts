import { TestBed } from '@angular/core/testing';
import { PendingUploadService } from './pending-upload.service';

describe('PendingUploadService', () => {
  let service: PendingUploadService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(PendingUploadService);
  });

  it('keeps the file and options in memory until explicit clear', () => {
    const file = new File(['rows'], 'clients.csv', { type: 'text/csv' });
    expect(service.save({ file, delimiter: ',', sheetName: 'Clientes' })).toBe(true);
    expect(service.get()).toEqual({ file, delimiter: ',', sheetName: 'Clientes' });
    expect(service.hasPendingUpload()).toBe(true);

    service.clear();
    expect(service.get()).toBeNull();
    expect(service.hasPendingUpload()).toBe(false);
    expect(service.getSelection()).toBeNull();
    expect(service.getLocalPreview()).toBeNull();
  });

  it('clears the upload ticket while preserving the selected file and local preview for the next stage', () => {
    const file = new File(['id_cliente\\n10'], 'clients.csv', { type: 'text/csv' });
    const preview = {
      columns: ['id_cliente'],
      rows: [['10']],
      recordCount: 1,
      sampleRows: [['10']],
      sheetNames: [],
      selectedSheet: '',
      missingRequiredColumns: [],
      emptyFieldCount: 0,
    };
    const selection = { file, delimiter: ';', sheetName: '' };

    expect(service.save(selection)).toBe(true);
    service.saveLocalPreview(preview);
    expect(service.beginUpload()).toBe(true);

    service.complete();

    expect(service.get()).toBeNull();
    expect(service.hasPendingUpload()).toBe(false);
    expect(service.getSelection()?.file).toBe(file);
    expect(service.getLocalPreview()).toBe(preview);
    expect(service.beginUpload()).toBe(true);
  });

  it('prevents duplicate upload claims and refuses to silently replace a pending file', () => {
    const first = new File(['first'], 'first.csv', { type: 'text/csv' });
    const second = new File(['second'], 'second.csv', { type: 'text/csv' });
    expect(service.save({ file: first, delimiter: ';', sheetName: '' })).toBe(true);
    expect(service.save({ file: second, delimiter: ',', sheetName: 'Other' })).toBe(false);

    expect(service.beginUpload()).toBe(true);
    expect(service.beginUpload()).toBe(false);
    expect(service.cancel()).toBe(false);
    service.finishUpload();
    expect(service.beginUpload()).toBe(true);
  });
});
