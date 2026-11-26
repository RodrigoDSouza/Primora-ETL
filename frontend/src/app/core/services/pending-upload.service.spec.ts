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
