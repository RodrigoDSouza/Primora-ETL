import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { ProcessingService } from '../../core/services/processing.service';
import { ReviewPending, ReviewService } from '../../core/services/review.service';
import { ReviewHub } from './review-hub';

const treatment = {
  id: 'treatment-T', arquivo_id: 'file-A', execucao_origem_id: 'source-S', tipo: 'tratamento',
  status: 'concluido_com_alertas', versao_regras: '2.0.1', iniciado_em: '2026-11-16T10:00:00Z',
  finalizado_em: '2026-11-16T10:01:00Z', total_linhas: 1, metricas: {}, erro: null,
};
const invalidValidation = {
  id: 81, campo: 'cnpj', codigo_regra: 'CNPJ_VERIFICADOR_INVALIDO', resultado: 'CNPJ_VERIFICADOR_INVALIDO',
  severidade: 'erro', mensagem: 'Dígitos verificadores incompatíveis.', detalhes: {},
};
const result = {
  id: 41, execucao_id: treatment.id, numero_linha: 4, status_leitura: 'valido',
  dados_originais: { id_cliente: 'C-1' },
  tratado: { id: 9, id_cliente: 'C-1', cnpj: '12ABC34501DE36', alteracoes: [], validacoes: [invalidValidation], status_qualidade: 'invalido' },
};
const pending: ReviewPending = {
  id: 'pending-P', execucao_id: treatment.id, cliente_id: 9, registro_bruto_id: 41,
  validacao_origem: { id: 81, campo: 'cnpj', codigo_regra: 'CNPJ_VERIFICADOR_INVALIDO', severidade: 'erro', mensagem: 'Dígitos verificadores incompatíveis.' },
  consulta_cep_id: null, origem: 'usuario', campos: ['cnpj'], valores_anteriores: { cnpj: '12ABC34501DE36' },
  valores_propostos: { cnpj: '12ABC34501DE35' }, proposta_por: { id: 7, nome_exibicao: 'Pessoa' },
  situacao: 'aberta', versao_contrato: '5a.1', criado_em: '2026-11-16T10:00:00Z', decisao: null,
};

describe('ReviewHub', () => {
  let component: ReviewHub;
  let processing: { getExecutions: ReturnType<typeof vi.fn>; getResults: ReturnType<typeof vi.fn> };
  let review: { getAllPendings: ReturnType<typeof vi.fn>; getPending: ReturnType<typeof vi.fn>; createProposal: ReturnType<typeof vi.fn>; createDecision: ReturnType<typeof vi.fn> };
  let router: { navigate: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    processing = {
      getExecutions: vi.fn().mockReturnValue(of({ count: 2, next: null, previous: null, results: [
        { id: 'source-S', arquivo: { id: 'file-A', nome_original: 'file.csv' }, tipo: 'importacao', status: 'concluido', iniciado_em: '', finalizado_em: '', total_linhas: 1, versao_regras: '' },
        { id: treatment.id, arquivo: { id: 'file-A', nome_original: 'file.csv' }, tipo: 'tratamento', status: treatment.status, iniciado_em: '', finalizado_em: '', total_linhas: 1, versao_regras: '2.0.1' },
      ] })),
      getResults: vi.fn().mockReturnValue(of({ ...treatment, execucao: treatment, count: 1, next: null, previous: null, results: [result] })),
    };
    review = {
      getAllPendings: vi.fn().mockReturnValue(of([])),
      getPending: vi.fn().mockReturnValue(of(pending)),
      createProposal: vi.fn().mockReturnValue(of(pending)),
      createDecision: vi.fn(),
    };
    router = { navigate: vi.fn().mockResolvedValue(true) };
    TestBed.configureTestingModule({
      imports: [ReviewHub],
      providers: [
        { provide: ActivatedRoute, useValue: { snapshot: { queryParamMap: { get: () => null } } } },
        { provide: Router, useValue: router },
        { provide: ProcessingService, useValue: processing },
        { provide: ReviewService, useValue: review },
      ],
    });
    component = TestBed.createComponent(ReviewHub).componentInstance;
  });

  it('shows only treatment executions and loads the selected T results and queue', () => {
    expect(component.executions.map((execution) => execution.id)).toEqual([treatment.id]);
    component.selectExecution(component.executions[0]);
    expect(processing.getResults).toHaveBeenCalledWith(treatment.id, 1);
    expect(review.getAllPendings).toHaveBeenCalledWith(treatment.id);
    expect(component.correctionRows[0].validation.id).toBe(81);
    expect(component.canPropose(component.correctionRows[0])).toBe(true);
  });

  it('submits the integer validation ID once and updates the pending state', () => {
    component.selectExecution(treatment.id);
    component.setProposalValue(81, '12ABC34501DE35');
    component.submitProposal(component.correctionRows[0]);
    expect(review.createProposal).toHaveBeenCalledTimes(1);
    expect(review.createProposal).toHaveBeenCalledWith(81, 'CNPJ_VERIFICADOR_INVALIDO', 'cnpj', '12ABC34501DE35');
    expect(component.proposalFeedback[81]).toContain('decisão humana');
  });

  it('refreshes after a 409 without repeating a decision', () => {
    component.selectExecution(treatment.id);
    component.selectedPending = pending;
    component.decisionResult = 'aprovada';
    component.justification = 'Valor conferido.';
    review.createDecision.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 409, error: { detail: 'Contexto alterado.' } })));
    component.submitDecision();
    expect(review.createDecision).toHaveBeenCalledTimes(1);
    expect(review.getPending).toHaveBeenCalledWith(pending.id);
    expect(review.getAllPendings).toHaveBeenCalledTimes(2);
    expect(component.decisionError).toContain('Contexto alterado');
  });
});
