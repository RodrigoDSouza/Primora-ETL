import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';

import { ProcessingService } from '../../core/services/processing.service';
import { CargaService } from './services/carga.service';
import { Carga } from './carga';

const execution = {
  id: '22222222-2222-4222-8222-222222222222',
  arquivo: { id: 'import-id', nome_original: 'clientes.csv' },
  tipo: 'tratamento',
  status: 'concluido_com_alertas',
  iniciado_em: '2026-11-30T10:00:00-03:00',
  finalizado_em: '2026-11-30T10:01:00-03:00',
  total_linhas: 2,
  versao_regras: '2.0.1',
};

const page = {
  count: 2,
  next: 'https://api.example.test/next',
  previous: null,
  execucao_id: execution.id,
  situacao_selecionada: 'todos' as const,
  contadores: { todos: 2, pendentes: 1, resolvidos: 1 },
  results: [
    {
      id: 1,
      cliente_id: 101,
      execucao_id: execution.id,
      numero_linha: 1,
      dados_originais: { razao_social: 'Empresa Original' },
      valores_tratados: { razao_social: 'Empresa Tratada', cnpj: '123' },
      valores_efetivos: { razao_social: 'Empresa Tratada', cnpj: '123' },
      situacao: 'pendente' as const,
      revisao_direta_id: null,
      avaliacao_direta_id: null,
      ocorrencias: [{
        campo: 'cnpj',
        codigo: 'CNPJ_INVALIDO',
        severidade: 'erro',
        mensagem: 'CNPJ inválido.',
        bloqueante: true,
        origem: 'tratamento',
      }],
    },
  ],
};

describe('Carga', () => {
  let component: Carga;
  let cargaService: {
    getExecution: ReturnType<typeof vi.fn>;
    getRecords: ReturnType<typeof vi.fn>;
    getRecordDetail: ReturnType<typeof vi.fn>;
  };
  let processingService: { findLatestTreatment: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    cargaService = {
      getExecution: vi.fn().mockReturnValue(of(execution)),
      getRecords: vi.fn().mockImplementation((_executionId: string, situation = 'todos') =>
        of({ ...page, situacao_selecionada: situation }),
      ),
      getRecordDetail: vi.fn().mockReturnValue(of({
        ...page.results[0], historico: [], ultima_avaliacao: null,
      })),
    };
    processingService = {
      findLatestTreatment: vi.fn().mockReturnValue(of(null)),
    };

    TestBed.configureTestingModule({
      imports: [Carga],
      providers: [
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: {
              paramMap: {
                get: (key: string) => key === 'id'
                  ? 'import-id'
                  : key === 'executionId'
                    ? execution.id
                    : null,
              },
            },
          },
        },
        { provide: CargaService, useValue: cargaService },
        { provide: ProcessingService, useValue: processingService },
        { provide: Router, useValue: { navigate: vi.fn().mockResolvedValue(true) } },
      ],
    });

    component = TestBed.createComponent(Carga).componentInstance;
  });

  it('loads the execution and the first page from the direct Carga API', () => {
    expect(cargaService.getExecution).toHaveBeenCalledWith(execution.id);
    expect(cargaService.getRecords).toHaveBeenCalledWith(execution.id, 'todos', 1);
    expect(component.execution?.arquivo.nome_original).toBe('clientes.csv');
    expect(component.counts).toEqual({ todos: 2, pendentes: 1, resolvidos: 1 });
    expect(component.records).toHaveLength(1);
  });

  it('requests the selected situation from the backend instead of filtering locally', () => {
    component.setSituation('pendente');

    expect(cargaService.getRecords).toHaveBeenLastCalledWith(
      execution.id,
      'pendente',
      1,
    );
    expect(component.selectedSituation).toBe('pendente');
    expect(component.apiError).toBe('');
  });

  it('uses backend pagination metadata to navigate between pages', () => {
    expect(component.canLoadNextPage).toBe(true);
    component.nextPage();

    expect(cargaService.getRecords).toHaveBeenLastCalledWith(
      execution.id,
      'todos',
      2,
    );
    expect(component.currentPage).toBe(2);
  });

  it('does not request direct Carga records for an unfinished execution', () => {
    cargaService.getExecution.mockReturnValue(of({ ...execution, status: 'executando' }));

    const unfinished = TestBed.createComponent(Carga).componentInstance;

    expect(unfinished.isExecutionCompleted).toBe(false);
    expect(cargaService.getRecords).toHaveBeenCalledTimes(1);
  });

  it('toggles the expanded record without navigating to another page', () => {
    const record = page.results[0];
    component.toggleRecord(record);
    expect(component.expandedRecordId).toBe(record.cliente_id);
    component.toggleRecord(record);
    expect(component.expandedRecordId).toBeNull();
  });

  it('collapses a record when revalidation removes it from the active filter', () => {
    component.expandedRecordId = 101;
    cargaService.getRecords.mockReturnValue(of({
      ...page,
      count: 0,
      results: [],
      situacao_selecionada: 'pendente',
      contadores: { todos: 2, pendentes: 0, resolvidos: 2 },
    }));
    component.selectedSituation = 'pendente';

    component.handleRecordUpdated();

    expect(component.records).toHaveLength(0);
    expect(component.expandedRecordId).toBeNull();
    expect(component.counts.resolvidos).toBe(2);
  });
  it('shows the record identity using effective values', () => {
    const record = page.results[0];
    expect(component.recordTitle(record)).toBe('Empresa Tratada');
    expect(component.recordIdentifier(record)).toBe('CNPJ: 123');
  });
});
