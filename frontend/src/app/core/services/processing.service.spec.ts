import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ProcessingService } from './processing.service';

describe('ProcessingService execution recovery', () => {
  let service: ProcessingService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    service = TestBed.inject(ProcessingService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('finds the latest treatment for file A across the paginated execution list', () => {
    let foundId: string | null | undefined;
    service.findLatestTreatment('file-A').subscribe((execution) => { foundId = execution?.id ?? null; });

    http.expectOne('/api/v1/execucoes/?page=1').flush({
      count: 26,
      next: 'http://testserver/api/v1/execucoes/?page=2',
      previous: null,
      results: [{
        id: 'import-I',
        arquivo: { id: 'file-A', nome_original: 'clients.csv' },
        tipo: 'importacao',
        status: 'concluido',
        iniciado_em: '2026-11-26T10:00:00-03:00',
        finalizado_em: '2026-11-26T10:01:00-03:00',
        total_linhas: 1,
        versao_regras: '',
      }],
    });
    http.expectOne('/api/v1/execucoes/?page=2').flush({
      count: 26,
      next: null,
      previous: '?page=1',
      results: [{
        id: 'treatment-T',
        arquivo: { id: 'file-A', nome_original: 'clients.csv' },
        tipo: 'tratamento',
        status: 'concluido_com_alertas',
        iniciado_em: '2026-11-26T10:02:00-03:00',
        finalizado_em: '2026-11-26T10:03:00-03:00',
        total_linhas: 1,
        versao_regras: '2.0.1',
      }],
    });

    expect(foundId).toBe('treatment-T');
  });

  it('does not call a processing endpoint while recovering an execution', () => {
    service.findLatestTreatment('file-A').subscribe();
    http.expectOne('/api/v1/execucoes/?page=1').flush({ count: 0, next: null, previous: null, results: [] });
    http.expectNone((request) => request.method === 'POST');
  });
});
