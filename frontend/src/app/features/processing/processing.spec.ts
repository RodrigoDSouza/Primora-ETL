import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { ImportService } from '../../core/services/import.service';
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
  let router: { navigate: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    reviewService = { createProposal: vi.fn().mockReturnValue(of({ id: 'pending-id' })) };
    router = { navigate: vi.fn().mockResolvedValue(true) };
    TestBed.configureTestingModule({
      imports: [Processing],
      providers: [
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: { get: (key: string) => key === 'id' ? 'import-id' : null } } },
        },
        {
          provide: ImportService,
          useValue: { getImportacao: vi.fn().mockReturnValue(of({ nome_original: 'clientes.csv' })) },
        },
        { provide: ProcessingService, useValue: {} },
        { provide: ReviewService, useValue: reviewService },
        { provide: Router, useValue: router },
      ],
    });
    component = TestBed.createComponent(Processing).componentInstance;
    component.execution = {
      id: '22222222-2222-4222-8222-222222222222',
      arquivo_id: 'file-id',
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

  it('only offers proposals for a real, matching missing-field validation', () => {
    expect(component.canProposeCorrection(validation, null)).toBe(true);
    expect(component.canProposeCorrection(validation, 'Existing neighborhood')).toBe(false);
    expect(component.canProposeCorrection({ ...validation, codigo_regra: 'CNPJ_INVALIDO' }, null)).toBe(false);
    expect(component.canProposeCorrection({ ...validation, campo: 'cidade' }, null)).toBe(false);

    component.execution = { ...component.execution!, status: 'falhou' };
    expect(component.canProposeCorrection(validation, null)).toBe(false);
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
      { state: { focusPendingId: 'pending-id', feedback: 'Proposta registrada.' } },
    );
  });
});
