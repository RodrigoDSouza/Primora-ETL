import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';

import { CargaService } from './carga.service';

describe('CargaService', () => {
  let service: CargaService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(CargaService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads an execution by its identifier', () => {
    service.getExecution('execution-id').subscribe();

    const request = http.expectOne('/api/v1/execucoes/execution-id/');
    expect(request.request.method).toBe('GET');
    request.flush({});
  });

  it('loads direct Carga records with server-side situation and pagination', () => {
    service.getRecords('execution-id', 'pendente', 3).subscribe();

    const request = http.expectOne(
      (item) => item.url === '/api/v1/execucoes/execution-id/carga/registros/',
    );
    expect(request.request.method).toBe('GET');
    expect(request.request.params.get('situacao')).toBe('pendente');
    expect(request.request.params.get('page')).toBe('3');
    request.flush({});
  });

  it('loads the current Gold projection for export eligibility', () => {
    service.getGoldSummary('execution-id').subscribe();

    const request = http.expectOne('/api/v1/execucoes/execution-id/gold/');
    expect(request.request.method).toBe('GET');
    request.flush({});
  });

  it('requests a complete CSV export pinned to the Gold hash', () => {
    service.exportCsv('execution-id', 'a'.repeat(64)).subscribe();

    const request = http.expectOne('/api/v1/execucoes/execution-id/exportacoes/');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      formato: 'csv',
      sha256_gold: 'a'.repeat(64),
      somente_elegiveis: false,
    });
    expect(request.request.responseType).toBe('blob');
    request.flush(new Blob(['csv']), {
      headers: { 'Content-Disposition': 'attachment; filename="dados.csv"' },
    });
  });

  it('loads the detail of a treated client', () => {
    service.getRecordDetail('execution-id', 42).subscribe();

    const request = http.expectOne(
      '/api/v1/execucoes/execution-id/carga/registros/42/',
    );
    expect(request.request.method).toBe('GET');
    request.flush({});
  });

  it('sends a versioned direct correction', () => {
    const body = { valores: { razao_social: 'Nome corrigido' } };
    service.correctRecord('execution-id', 42, body).subscribe();

    const request = http.expectOne(
      '/api/v1/execucoes/execution-id/carga/registros/42/correcoes/',
    );
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual(body);
    request.flush({});
  });

  it('requests batch revalidation for a specific revision', () => {
    const body = { revisao_id: 'revision-id' };
    service.revalidate('execution-id', body).subscribe();

    const request = http.expectOne(
      '/api/v1/execucoes/execution-id/carga/revalidar/',
    );
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual(body);
    request.flush({});
  });
});
