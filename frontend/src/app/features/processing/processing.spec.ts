import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { ImportService } from '../../core/services/import.service';
import { LoadService } from '../../core/services/load.service';
import { ProcessingService, ProcessingValidation } from '../../core/services/processing.service';
import { ReviewService } from '../../core/services/review.service';
import { Processing } from './processing';

const validation: ProcessingValidation = {
  id: 123,
  campo: 'bairro_informado',
  codigo_regra: 'BAIRRO_AUSENTE',
  resultado: 'invalido',
  severidade: 'alerta',
  mensagem: 'Bairro não informado.',
  detalhes: {},
};

describe('Processing review integration', () => {
  let component: Processing;
  let reviewService: { createProposal: ReturnType<typeof vi.fn> };
  let processingService: { getResults: ReturnType<typeof vi.fn>; getExecutions: ReturnType<typeof vi.fn>; reprocess: ReturnType<typeof vi.fn> };
  let router: { navigate: ReturnType<typeof vi.fn> };
  let loadService: { getSummary: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    reviewService = { createProposal: vi.fn().mockReturnValue(of({ id: 'pending-id' })) };
    const execution = {
      id: '22222222-2222-4222-8222-222222222222',
      arquivo_id: 'import-id',
      execucao_origem_id: null,
      tipo: 'tratamento',
      status: 'concluido_com_alertas',
      versao_regras: '2.0.1',
      iniciado_em: '2026-11-16T10:00:00-03:00',
      finalizado_em: '2026-11-16T10:01:00-03:00',
      total_linhas: 1,
      metricas: {},
      erro: null,
    };
    processingService = {
      getResults: vi.fn().mockReturnValue(of({ execucao: execution, results: [], count: 0, next: null, previous: null })),
      getExecutions: vi.fn(),
      reprocess: vi.fn().mockReturnValue(of(execution)),
    };
    router = { navigate: vi.fn().mockResolvedValue(true) };
    loadService = {
      getSummary: vi.fn().mockReturnValue(of({
        execucao_id: execution.id,
        status_execucao: 'concluido_com_alertas',
        dados_tratados: { total: 1 },
        alertas: { ocorrencias: 1, registros_afetados: 1, erros: { ocorrencias: 0, registros_afetados: 0 } },
        pendencias: { total: 1, abertas: 1, aprovadas: 0, rejeitadas: 0 },
      })),
    };
    TestBed.configureTestingModule({
      imports: [Processing],
      providers: [
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: { get: (key: string) => key === 'id' ? 'import-id' : key === 'executionId' ? execution.id : null } } },
        },
        {
          provide: ImportService,
          useValue: { getImportacao: vi.fn().mockReturnValue(of({ nome_original: 'clientes.csv' })) },
        },
        { provide: ProcessingService, useValue: processingService },
        { provide: ReviewService, useValue: reviewService },
        { provide: LoadService, useValue: loadService },
        { provide: Router, useValue: router },
      ],
    });
    component = TestBed.createComponent(Processing).componentInstance;
    component.execution = {
      id: '22222222-2222-4222-8222-222222222222',
      arquivo_id: 'import-id',
      execucao_origem_id: null,
      tipo: 'tratamento',
      status: 'concluido_com_alertas',
      versao_regras: '2.0.1',
      iniciado_em: '2026-11-16T10:00:00-03:00',
      finalizado_em: '2026-11-16T10:01:00-03:00',
      total_linhas: 1,
      metricas: {},
      erro: null,
    };
  });

  it('loads the Carga summary for the execution restored from the route', () => {
    expect(loadService.getSummary).toHaveBeenCalledTimes(1);
    expect(loadService.getSummary).toHaveBeenCalledWith(component.executionId);
    expect(component.loadSummary?.dados_tratados.total).toBe(1);
    expect(component.loadSummary?.pendencias.abertas).toBe(1);
  });

  it('filters the current results to records with human-review items', () => {
    component.records = [
      { line: 1, reviewItems: [], hasAttention: false } as never,
      { line: 2, reviewItems: [{ id: 'pending-1' }] as never[], hasAttention: true } as never,
    ];
    expect(component.visibleRecords).toHaveLength(2);
    expect(component.reviewRecordsCount).toBe(1);

    component.expandedRecordLine = 2;
    component.setActiveTab('revisao');
    expect(component.visibleRecords).toHaveLength(1);
    expect(component.visibleRecords[0].line).toBe(2);
    expect(component.expandedRecordLine).toBeNull();
  });

  it('expands and collapses one record at a time', () => {
    component.toggleRecord(12);
    expect(component.expandedRecordLine).toBe(12);
    component.toggleRecord(12);
    expect(component.expandedRecordLine).toBeNull();
    component.toggleRecord(12);
    component.toggleRecord(13);
    expect(component.expandedRecordLine).toBe(13);
  });

  it('restores the execution T from the route using a read-only results request', () => {
    expect(processingService.getResults).toHaveBeenCalledTimes(1);
    expect(processingService.getResults).toHaveBeenCalledWith(component.executionId, 1);
    expect(processingService.getExecutions).not.toHaveBeenCalled();
    expect(component.execution?.id).toBe(component.executionId);
  });

  it('offers reprocessing only as an explicit action for a failed execution recovered by T', () => {
    component.execution = { ...component.execution!, status: 'falhou', erro: { codigo: 'falha_tecnica', mensagem: 'Falhou.' } };
    expect(component.canReprocess).toBe(true);
    component.reprocess();
    expect(processingService.reprocess).toHaveBeenCalledTimes(1);
    expect(processingService.reprocess).toHaveBeenCalledWith('import-id', component.executionId);
  });

  it('only offers proposals for a real, matching missing-field validation', () => {
    expect(component.canProposeCorrection(validation, null)).toBe(true);
    expect(component.canProposeCorrection(validation, 'Existing neighborhood')).toBe(false);
    expect(component.canProposeCorrection({ ...validation, codigo_regra: 'CNPJ_INVALIDO' }, null)).toBe(false);
    expect(component.canProposeCorrection({ ...validation, campo: 'cidade' }, null)).toBe(false);

    component.execution = { ...component.execution!, status: 'falhou' };
    expect(component.canProposeCorrection(validation, null)).toBe(false);
  });

  it('offers existing-value correction only for a mapped error code and matching field', () => {
    const invalidCnpj: ProcessingValidation = {
      ...validation,
      campo: 'cnpj',
      codigo_regra: 'CNPJ_VERIFICADOR_INVALIDO',
      severidade: 'erro',
    };
    expect(component.canProposeCorrection(invalidCnpj, '12ABC34501DE36')).toBe(true);
    expect(component.canProposeCorrection(invalidCnpj, null)).toBe(false);
    expect(component.canProposeCorrection({ ...invalidCnpj, campo: 'email' }, 'bad')).toBe(false);
    expect(component.canProposeCorrection({ ...invalidCnpj, codigo_regra: 'CEP_ZERADO' }, '00000000')).toBe(false);
  });

  it('posts the validation integer and one missing field, then opens the returned pending', () => {
    component.execution = { ...component.execution!, status: 'concluido' };
    component.submitCorrection(validation, null, 'Águas Claras');

    expect(reviewService.createProposal).toHaveBeenCalledTimes(1);
    expect(reviewService.createProposal).toHaveBeenCalledWith(
      123,
      'BAIRRO_AUSENTE',
      'bairro_informado',
      'Águas Claras',
    );
    expect(router.navigate).toHaveBeenCalledWith(
      [
        '/importacoes',
        'import-id',
        'tratamento',
        'execucoes',
        component.execution?.id,
        'revisao',
      ],
      {
        queryParams: { resultadoPagina: component.currentPage },
        state: { focusPendingId: 'pending-id', feedback: 'Proposta registrada.' },
      },
    );
  });
});
