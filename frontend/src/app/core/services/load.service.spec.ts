import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { LoadService, LoadSummary } from './load.service';

const summary: LoadSummary = {
  execucao_id: '22222222-2222-4222-8222-222222222222',
  status_execucao: 'concluido_com_alertas',
  dados_tratados: { total: 120 },
  alertas: {
    ocorrencias: 18,
    registros_afetados: 12,
    erros: {
      ocorrencias: 4,
      registros_afetados: 3,
    },
  },
  pendencias: {
    total: 7,
    abertas: 4,
    aprovadas: 2,
    rejeitadas: 1,
  },
};

describe('LoadService', () => {
  let service: LoadService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(LoadService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads the authenticated load summary for the selected execution', () => {
    let received: LoadSummary | undefined;
    service.getSummary(summary.execucao_id).subscribe((value) => {
      received = value;
    });

    const request = http.expectOne(
      `/api/v1/execucoes/${summary.execucao_id}/carga/resumo/`,
    );
    expect(request.request.method).toBe('GET');
    request.flush(summary);

    expect(received).toEqual(summary);
  });

  it('encodes the execution identifier in the request path', () => {
    service.getSummary('execution/id').subscribe();

    const request = http.expectOne(
      '/api/v1/execucoes/execution%2Fid/carga/resumo/',
    );
    expect(request.request.method).toBe('GET');
    request.flush(summary);
  });
});
