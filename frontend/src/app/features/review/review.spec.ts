import { HttpErrorResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { of, throwError } from 'rxjs';
import { ReviewDecision, ReviewPending, ReviewService } from '../../core/services/review.service';
import { Review } from './review';

const pending: ReviewPending = {
  id: '11111111-1111-4111-8111-111111111111',
  execucao_id: '22222222-2222-4222-8222-222222222222',
  cliente_id: 50,
  registro_bruto_id: 40,
  validacao_origem: {
    id: 123,
    campo: 'bairro_informado',
    codigo_regra: 'BAIRRO_AUSENTE',
    severidade: 'alerta',
    mensagem: 'Bairro não informado.',
  },
  consulta_cep_id: null,
  origem: 'usuario',
  campos: ['bairro_informado'],
  valores_anteriores: { bairro_informado: null },
  valores_propostos: { bairro_informado: 'Novo Bairro' },
  proposta_por: { id: 7, nome_exibicao: 'Pessoa de Teste' },
  situacao: 'aberta',
  versao_contrato: '5a.1',
  criado_em: '2026-11-16T10:00:00-03:00',
  decisao: null,
};

const decision: ReviewDecision = {
  id: '33333333-3333-4333-8333-333333333333',
  pendencia_id: pending.id,
  usuario: { id: 7, nome_exibicao: 'Pessoa de Teste' },
  resultado: 'aprovada',
  justificativa: 'Cadastro confirmado.',
  decidido_em: '2026-11-16T10:05:00-03:00',
  valores_anteriores: { bairro_informado: null },
  valores_aprovados: { bairro_informado: 'Novo Bairro' },
  validacao_aprovacao: {},
  versao_regras: '2.0.1',
  evento_id: '44444444-4444-4444-8444-444444444444',
};

describe('Review', () => {
  let fixture: ComponentFixture<Review>;
  let component: Review;
  let reviewService: {
    getPendings: ReturnType<typeof vi.fn>;
    getPending: ReturnType<typeof vi.fn>;
    createProposal: ReturnType<typeof vi.fn>;
    createDecision: ReturnType<typeof vi.fn>;
  };

  beforeEach(async () => {
    reviewService = {
      getPendings: vi.fn().mockReturnValue(of({ count: 1, next: null, previous: null, results: [pending] })),
      getPending: vi.fn().mockReturnValue(of(pending)),
      createProposal: vi.fn(),
      createDecision: vi.fn(),
    };
    await TestBed.configureTestingModule({
      imports: [Review],
      providers: [
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: {
              paramMap: convertToParamMap({
                id: 'file-id',
                executionId: pending.execucao_id,
              }),
            queryParamMap: convertToParamMap({ resultadoPagina: '3' }),
            },
          },
        },
        { provide: ReviewService, useValue: reviewService },
        {
          provide: Router,
          useValue: { getCurrentNavigation: () => null, navigate: vi.fn() },
        },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(Review);
    component = fixture.componentInstance;
  });

  it('loads every status for the treatment execution from the route', () => {
    expect(reviewService.getPendings).toHaveBeenCalledWith(pending.execucao_id, {
      page: 1,
    });
    expect(component.pendings).toEqual([pending]);
    expect(component.count).toBe(1);
    expect(component.filters.situacao).toBe('');
    expect(component.resultPage).toBe(3);
  });

  it('applies status only when the user selects a filter and requests the next page', () => {
    reviewService.getPendings
      .mockReturnValueOnce(of({ count: 26, next: '?page=2', previous: null, results: [pending] }))
      .mockReturnValueOnce(of({ count: 26, next: null, previous: '?page=1', results: [] }));
    component.filters.situacao = 'aberta';
    component.applyFilters();
    expect(reviewService.getPendings).toHaveBeenLastCalledWith(pending.execucao_id, {
      situacao: 'aberta', page: 1,
    });

    component.nextPage();
    expect(reviewService.getPendings).toHaveBeenLastCalledWith(pending.execucao_id, {
      situacao: 'aberta', page: 2,
    });
  });

  it('refreshes the pending after HTTP 409 and does not repeat the decision', () => {
    const refreshed: ReviewPending = {
      ...pending,
      situacao: 'rejeitada',
      decisao: { ...decision, resultado: 'rejeitada' },
    };
    reviewService.createDecision.mockReturnValue(
      throwError(() => new HttpErrorResponse({
        status: 409,
        error: { detail: 'A pendência já possui uma decisão diferente.', code: 'conflito_revisao' },
      })),
    );
    reviewService.getPending.mockReturnValueOnce(of(refreshed));

    component.selectedPending = pending;
    component.decisionResult = 'aprovada';
    component.justification = 'Cadastro confirmado.';
    component.submitDecision();

    expect(reviewService.createDecision).toHaveBeenCalledTimes(1);
    expect(reviewService.createDecision).toHaveBeenCalledWith(
      pending.id,
      'aprovada',
      'Cadastro confirmado.',
    );
    expect(reviewService.getPending).toHaveBeenCalledTimes(1);
    expect(component.selectedPending).toEqual(refreshed);
    expect(component.conflictMessage).toContain('decisão diferente');
  });

  it('submits once then reloads both detail and list after success', () => {
    reviewService.createDecision.mockReturnValue(of(decision));
    component.selectedPending = pending;
    component.decisionResult = 'aprovada';
    component.justification = '  Cadastro confirmado.  ';

    component.submitDecision();

    expect(reviewService.createDecision).toHaveBeenCalledTimes(1);
    expect(reviewService.createDecision).toHaveBeenCalledWith(
      pending.id,
      'aprovada',
      'Cadastro confirmado.',
    );
    expect(reviewService.getPending).toHaveBeenCalledTimes(1);
    expect(reviewService.getPendings).toHaveBeenCalledTimes(2);
    expect(component.selectedPending).toEqual(pending);
    expect(component.feedback).toContain('aprovada');
  });

  it('moves to the previous list page when a decision empties the last filtered page', () => {
    reviewService.createDecision.mockReturnValue(of(decision));
    reviewService.getPendings
      .mockReturnValueOnce(throwError(() => new HttpErrorResponse({ status: 404 })))
      .mockReturnValueOnce(of({ count: 25, next: null, previous: null, results: [pending] }));
    component.currentPage = 2;
    component.selectedPending = pending;
    component.decisionResult = 'aprovada';
    component.justification = 'Cadastro conferido.';

    component.submitDecision();

    expect(reviewService.createDecision).toHaveBeenCalledTimes(1);
    expect(reviewService.getPendings).toHaveBeenLastCalledWith(pending.execucao_id, {
      page: 1,
    });
    expect(component.currentPage).toBe(1);
    expect(component.pendings).toEqual([pending]);
  });

  it('shows useful messages for the documented HTTP errors', () => {
    const cases: { status: number; body: unknown; expectedMessage: string }[] = [
      {
        status: 400,
        body: { non_field_errors: ['A proposta contém valor tecnicamente inválido.'] },
        expectedMessage: 'A proposta contém valor tecnicamente inválido.',
      },
      { status: 403, body: { detail: 'CSRF inválido.' }, expectedMessage: 'A sessão expirou' },
      { status: 404, body: { detail: 'Não encontrado.' }, expectedMessage: 'não está disponível' },
      { status: 503, body: { detail: 'Banco indisponível.' }, expectedMessage: 'temporariamente indisponível' },
    ];

    for (const { status, body, expectedMessage } of cases) {
      reviewService.getPendings.mockReturnValueOnce(
        throwError(() => new HttpErrorResponse({ status, error: body })),
      );
      component.applyFilters();
      expect(component.errorMessage.toLowerCase()).toContain(expectedMessage.toLowerCase());
    }
  });
});
