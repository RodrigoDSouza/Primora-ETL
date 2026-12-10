import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { ImportService } from '../../core/services/import.service';
import { AuthService } from '../../core/services/auth.service';
import { ProcessingService } from '../../core/services/processing.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import { ImportDetail } from './detail';

const validImport = {
  id: 'file-id',
  nome_original: 'clientes.csv',
  formato: 'csv',
  status_validacao: 'valido',
  enviado_em: '2026-11-26T10:00:00-03:00',
  responsavel: null,
  total_linhas: 1,
  abas: [],
  aba_selecionada: '',
  mensagem_validacao: null,
};

const imported = { ...validImport, status_validacao: 'importado' };

describe('Import summary ETL start', () => {
  let component: ImportDetail;
  let importService: {
    getImportacao: ReturnType<typeof vi.fn>;
    getPrevia: ReturnType<typeof vi.fn>;
    getPreviaTemporaria: ReturnType<typeof vi.fn>;
    prevalidarTemporaria: ReturnType<typeof vi.fn>;
    confirmar: ReturnType<typeof vi.fn>;
    prevalidar: ReturnType<typeof vi.fn>;
    vincularTemporaria: ReturnType<typeof vi.fn>;
  };
  let processingService: { process: ReturnType<typeof vi.fn>; findLatestTreatment: ReturnType<typeof vi.fn> };
  let router: {
    navigate: ReturnType<typeof vi.fn>;
    createUrlTree: ReturnType<typeof vi.fn>;
  };
  let pendingUpload: PendingUploadService;
  let authService: { checkSession: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    let detailCall = 0;
    importService = {
      getImportacao: vi.fn(() => of(detailCall++ === 0 ? validImport : imported)),
      getPrevia: vi.fn().mockReturnValue(of({ colunas: [], registros: [] })),
      getPreviaTemporaria: vi.fn().mockReturnValue(of({ colunas: [], registros: [], validacao: null })),
      prevalidarTemporaria: vi.fn(),
      confirmar: vi.fn().mockReturnValue(of({
        arquivo_id: 'file-id',
        execucao_id: 'import-execution-id',
        status: 'concluido',
        total_linhas: 1,
      })),
      prevalidar: vi.fn(),
      vincularTemporaria: vi.fn().mockReturnValue(of({ vinculada: true })),
    };
    processingService = {
      findLatestTreatment: vi.fn().mockReturnValue(of(null)),
      process: vi.fn().mockReturnValue(of({
        id: 'treatment-id',
        arquivo_id: 'file-id',
        execucao_origem_id: 'import-execution-id',
        tipo: 'tratamento',
        status: 'executando',
        versao_regras: '2.0.1',
        iniciado_em: '2026-11-26T10:01:00-03:00',
        finalizado_em: null,
        total_linhas: 1,
        metricas: {},
        erro: null,
      })),
    };
    router = {
      navigate: vi.fn().mockResolvedValue(true),
      createUrlTree: vi.fn().mockReturnValue('/importacoes/file-id?continuarCarga=1'),
    };
    authService = { checkSession: vi.fn().mockReturnValue(of(false)) };
    TestBed.configureTestingModule({
      imports: [ImportDetail],
      providers: [
        { provide: ActivatedRoute, useValue: { snapshot: { paramMap: { get: () => 'file-id' }, queryParamMap: { get: () => null } } } },
        { provide: Router, useValue: router },
        { provide: ImportService, useValue: importService },
        { provide: ProcessingService, useValue: processingService },
        { provide: AuthService, useValue: authService },
      ],
    });
    pendingUpload = TestBed.inject(PendingUploadService);
    component = TestBed.createComponent(ImportDetail).componentInstance;
  });

  it('redirects an authenticated visit to the legacy import detail route to a new upload', () => {
    authService.checkSession.mockReturnValue(of(true));
    TestBed.createComponent(ImportDetail);

    expect(router.navigate).toHaveBeenCalledWith(
      ['/importacoes/nova'],
      { queryParams: { aviso: 'importacao-ja-enviada' } },
    );
    expect(importService.getImportacao).toHaveBeenCalledTimes(1);
  });

  it('requires login and preserves the temporary import route before linking', () => {
    pendingUpload.saveTemporaryImport({
      id: 'file-id',
      accessToken: 'temporary-secret',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: 100,
      status_validacao: 'valido',
      mensagem_validacao: null,
      colunas: ['id_cliente'],
      total_linhas: 1,
      abas: [],
      aba_selecionada: '',
    });

    // Ignora a verificação feita na construção do componente pelo cenário-base;
    // aqui queremos contar somente a verificação disparada pela ação do usuário.
    authService.checkSession.mockClear();
    component.continueToLoad();

    expect(authService.checkSession).toHaveBeenCalledTimes(1);
    expect(router.navigate).toHaveBeenCalledWith(
      ['/entrar'],
      { queryParams: { returnUrl: '/importacoes/file-id?continuarCarga=1' } },
    );
    expect(importService.vincularTemporaria).not.toHaveBeenCalled();
  });

  it('links the temporary import when authenticated and continues to the existing treatment flow', () => {
    authService.checkSession.mockReturnValue(of(true));
    pendingUpload.saveTemporaryImport({
      id: 'file-id',
      accessToken: 'temporary-secret',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: 100,
      status_validacao: 'valido',
      mensagem_validacao: null,
      colunas: ['id_cliente'],
      total_linhas: 1,
      abas: [],
      aba_selecionada: '',
    });

    component.continueToLoad();

    expect(importService.vincularTemporaria).toHaveBeenCalledWith('file-id', 'temporary-secret');
    expect(importService.confirmar).toHaveBeenCalledTimes(1);
    expect(importService.getImportacao).toHaveBeenCalledTimes(1);
    expect(component.isRedirectingToLoad).toBe(true);
    expect(pendingUpload.getTemporaryImport('file-id')).toBeNull();
    expect(processingService.process).toHaveBeenCalledWith('file-id');
    expect(router.navigate).toHaveBeenCalledWith([
      '/importacoes', 'file-id', 'tratamento', 'execucoes', 'treatment-id',
    ]);
  });

  it('carrega o relatório temporário e filtra somente as linhas com alertas', () => {
    pendingUpload.saveTemporaryImport({
      id: 'file-id',
      accessToken: 'temporary-secret',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: 100,
      status_validacao: 'valido',
      mensagem_validacao: null,
      colunas: ['id_cliente', 'email'],
      total_linhas: 2,
      abas: [],
      aba_selecionada: '',
    });
    importService.getPreviaTemporaria.mockReturnValue(of({
      arquivo_id: 'file-id',
      status_validacao: 'valido',
      total_linhas: 2,
      limite_previa: 10,
      colunas: ['id_cliente', 'email'],
      registros: [
        { id_cliente: '1', email: 'ok@example.com' },
        { id_cliente: '2', email: '   ' },
      ],
      validacao: {
        total_registros: 2,
        registros_com_alertas: 1,
        registros_sem_alertas: 1,
        total_alertas: 1,
        limite_detalhes: 10,
        detalhes_limitados: false,
        alertas_por_linha: [{
          numero_linha: 2,
          status: 'com_alerta',
          alertas: [{
            codigo: 'campo_obrigatorio_vazio',
            tipo: 'alerta',
            campo: 'email',
            mensagem: 'O campo obrigatório email está vazio.',
          }],
        }],
      },
    }));

    component.loadData();

    expect(component.isTemporaryImport).toBe(true);
    expect(importService.getPreviaTemporaria).toHaveBeenCalledWith('file-id', 'temporary-secret');
    expect(component.visibleTemporaryRecords).toHaveLength(2);

    component.alertFilter = 'alerts';
    expect(component.visibleTemporaryRecords).toHaveLength(1);
    expect(component.visibleTemporaryRecords[0].numeroLinha).toBe(2);
    expect(component.visibleTemporaryRecords[0].alertas[0].campo).toBe('email');
  });

  it('paginates all temporary records and resets pagination when the alert filter changes', () => {
    pendingUpload.saveTemporaryImport({
      id: 'file-id',
      accessToken: 'temporary-secret',
      nome_original: 'clientes.csv',
      formato: 'csv',
      tamanho_bytes: 100,
      status_validacao: 'valido',
      mensagem_validacao: null,
      colunas: ['id_cliente', 'razao_social', 'email'],
      total_linhas: 7,
      abas: [],
      aba_selecionada: '',
    });
    importService.getPreviaTemporaria.mockReturnValue(of({
      arquivo_id: 'file-id',
      status_validacao: 'valido',
      total_linhas: 7,
      limite_previa: 10,
      colunas: ['id_cliente', 'razao_social', 'email'],
      registros: Array.from({ length: 7 }, (_, index) => ({
        id_cliente: String(index + 1),
        razao_social: `Cliente ${index + 1}`,
        email: index === 5 ? '' : `cliente${index + 1}@example.com`,
      })),
      validacao: {
        total_registros: 7,
        registros_com_alertas: 1,
        registros_sem_alertas: 6,
        total_alertas: 1,
        limite_detalhes: 10,
        detalhes_limitados: false,
        alertas_por_linha: [{
          numero_linha: 6,
          status: 'com_alerta',
          alertas: [{
            codigo: 'campo_obrigatorio_vazio',
            tipo: 'alerta',
            campo: 'email',
            mensagem: 'O campo obrigatório email está vazio.',
          }],
        }],
      },
    }));

    component.loadData();

    expect(component.paginatedTemporaryRecords).toHaveLength(5);
    expect(component.temporaryTotalPages).toBe(2);
    expect(component.temporaryPageStart).toBe(1);
    expect(component.temporaryPageEnd).toBe(5);

    component.changeTemporaryPage(2);
    expect(component.paginatedTemporaryRecords).toHaveLength(2);
    expect(component.temporaryPageStart).toBe(6);
    expect(component.temporaryPageEnd).toBe(7);

    component.setTemporaryAlertFilter('alerts');
    expect(component.temporaryPage).toBe(1);
    expect(component.paginatedTemporaryRecords).toHaveLength(1);
    expect(component.paginatedTemporaryRecords[0].numeroLinha).toBe(6);
    expect(component.hasTemporaryAlert(component.paginatedTemporaryRecords[0], 'email')).toBe(true);
  });

  it('confirms once, starts treatment automatically, and navigates with T', () => {
    component.confirmImportAndStartTreatment();
    component.confirmImportAndStartTreatment();
    expect(importService.confirmar).toHaveBeenCalledTimes(1);
    expect(component.isImported).toBe(true);
    expect(component.importExecutionId).toBe('import-execution-id');
    expect(processingService.process).toHaveBeenCalledTimes(1);
    expect(router.navigate).toHaveBeenCalledWith([
      '/importacoes', 'file-id', 'tratamento', 'execucoes', 'treatment-id',
    ]);
  });

  it('checks existing treatments before starting ETL from an already confirmed import', () => {
    component.importacao = imported;
    component.startTreatment();
    component.startTreatment();

    expect(processingService.process).toHaveBeenCalledTimes(1);
    expect(processingService.process).toHaveBeenCalledWith('file-id');
    expect(router.navigate).toHaveBeenCalledWith([
      '/importacoes', 'file-id', 'tratamento', 'execucoes', 'treatment-id',
    ]);
  });

  it('recovers an existing treatment execution without posting another processing request', () => {
    processingService.findLatestTreatment.mockReturnValue(of({ id: 'existing-T' }));
    component.importacao = imported;
    component.startTreatment();

    expect(processingService.findLatestTreatment).toHaveBeenCalledWith('file-id');
    expect(processingService.process).not.toHaveBeenCalled();
    expect(router.navigate).toHaveBeenCalledWith([
      '/importacoes', 'file-id', 'tratamento', 'execucoes', 'existing-T',
    ]);
  });

  it('checks again after an uncertain processing error and never repeats confirmation', () => {
    processingService.process.mockReturnValue(throwError(() => new Error('network failure')));
    processingService.findLatestTreatment
      .mockReturnValueOnce(of(null))
      .mockReturnValueOnce(of(null));

    component.importacao = imported;
    component.startTreatment();

    expect(processingService.findLatestTreatment).toHaveBeenCalledTimes(2);
    expect(processingService.process).toHaveBeenCalledTimes(1);
    expect(importService.confirmar).not.toHaveBeenCalled();
    expect(component.treatmentStartFailed).toBe(true);
    expect(component.isImported).toBe(true);
  });

  it('recovers a treatment created despite a failed HTTP response', () => {
    processingService.process.mockReturnValue(throwError(() => new Error('response lost')));
    processingService.findLatestTreatment
      .mockReturnValueOnce(of(null))
      .mockReturnValueOnce(of({ id: 'recovered-T' }));

    component.importacao = imported;
    component.startTreatment();

    expect(processingService.process).toHaveBeenCalledTimes(1);
    expect(router.navigate).toHaveBeenCalledWith([
      '/importacoes', 'file-id', 'tratamento', 'execucoes', 'recovered-T',
    ]);
  });

  it('verifies the import state after an uncertain confirmation and does not confirm twice', () => {
    importService.confirmar.mockReturnValue(throwError(() => new Error('response lost')));
    component.confirmImportAndStartTreatment();

    expect(importService.confirmar).toHaveBeenCalledTimes(1);
    expect(importService.getImportacao).toHaveBeenCalledTimes(2);
    expect(component.isImported).toBe(true);
    expect(processingService.process).toHaveBeenCalledTimes(1);
    expect(importService.confirmar).toHaveBeenCalledTimes(1);
  });

  it('keeps confirmation uncertain when state lookup fails and sends no second POST', () => {
    importService.confirmar.mockReturnValue(throwError(() => new Error('response lost')));
    importService.getImportacao
      .mockReturnValueOnce(throwError(() => new Error('lookup offline')));

    component.confirmImportAndStartTreatment();

    expect(importService.confirmar).toHaveBeenCalledTimes(1);
    expect(component.confirmationUncertain).toBe(true);
    expect(processingService.process).not.toHaveBeenCalled();
  });
});
