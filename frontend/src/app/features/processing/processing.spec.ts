import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { ImportService } from '../../core/services/import.service';
import { LoadService } from '../../core/services/load.service';
import { ProcessingService } from '../../core/services/processing.service';
import { Processing } from './processing';

describe('Processing integration', () => {
  let component: Processing;
  let processingService: { getResults: ReturnType<typeof vi.fn>; getExecutions: ReturnType<typeof vi.fn>; reprocess: ReturnType<typeof vi.fn> };
  let router: { navigate: ReturnType<typeof vi.fn> };
  let loadService: { getSummary: ReturnType<typeof vi.fn> };

  beforeEach(() => {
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

});
