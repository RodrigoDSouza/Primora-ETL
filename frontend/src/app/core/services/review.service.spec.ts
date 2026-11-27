import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { isReviewCorrectionEligible, ReviewPending, ReviewService } from './review.service';

const pending = {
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
} satisfies ReviewPending;

describe('ReviewService', () => {
  let service: ReviewService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ReviewService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('uses code, field, severity and the special overlength CNPJ state for eligibility', () => {
    expect(isReviewCorrectionEligible({ id: 1, campo: 'cnpj', codigo_regra: 'CNPJ_VERIFICADOR_INVALIDO', severidade: 'erro' }, 'bad')).toBe(true);
    expect(isReviewCorrectionEligible({ id: 1, campo: 'telefone', codigo_regra: 'CNPJ_VERIFICADOR_INVALIDO', severidade: 'erro' }, 'bad')).toBe(false);
    expect(isReviewCorrectionEligible({ id: 1, campo: 'cep', codigo_regra: 'CEP_ZERADO', severidade: 'erro' }, '00000000')).toBe(false);
    expect(isReviewCorrectionEligible({ id: 1, campo: 'cnpj', codigo_regra: 'CNPJ_EXCEDE_LIMITE', severidade: 'erro' }, null)).toBe(true);
  });

  it('loads pendings with the execution UUID, supported filters and page', () => {
    service.getPendings(pending.execucao_id, {
      situacao: 'aberta',
      origem: 'postal',
      campo: 'bairro_informado',
      page: 2,
    }).subscribe((response) => {
      expect(response.count).toBe(1);
      expect(response.results).toEqual([pending]);
    });

    const request = http.expectOne((req) => req.url === `/api/v1/execucoes/${pending.execucao_id}/pendencias/`);
    expect(request.request.method).toBe('GET');
    expect(request.request.params.keys().sort()).toEqual(['campo', 'origem', 'page', 'situacao']);
    expect(request.request.params.get('page')).toBe('2');
    request.flush({ count: 1, next: null, previous: null, results: [pending] });
  });

  it('loads a pending detail by UUID', () => {
    service.getPending(pending.id).subscribe((response) => expect(response).toEqual(pending));
    const request = http.expectOne(`/api/v1/pendencias/${pending.id}/`);
    expect(request.request.method).toBe('GET');
    request.flush(pending);
  });

  it('posts one allowed field using the integer validation ID', () => {
    service.createProposal(123, 'BAIRRO_AUSENTE', 'bairro_informado', 'Novo Bairro').subscribe();
    const request = http.expectOne('/api/v1/validacoes/123/propostas/');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      valores_propostos: { bairro_informado: 'Novo Bairro' },
    });
    request.flush(pending);
  });

  it('posts an explicitly allowlisted existing-value correction', () => {
    service.createProposal(125, 'CNPJ_VERIFICADOR_INVALIDO', 'cnpj', '12ABC34501DE35').subscribe();
    const request = http.expectOne('/api/v1/validacoes/125/propostas/');
    expect(request.request.body).toEqual({ valores_propostos: { cnpj: '12ABC34501DE35' } });
    request.flush(pending);
  });

  it('rejects an ineligible code and field without issuing HTTP', () => {
    expect(() => service.createProposal(123, 'CNPJ_INVALIDO', 'cnpj', '123')).toThrow();
    expect(() => service.createProposal(123, 'BAIRRO_AUSENTE', 'cidade', 'Brasília')).toThrow();
    expect(() => service.createProposal(123, 'CEP_ZERADO', 'cep', '01001000')).toThrow();
    expect(() => service.createProposal(123, 'CNPJ_VERIFICADOR_INVALIDO', 'telefone', '11987654321')).toThrow();
    http.expectNone(() => true);
  });

  it('collects pending pages sequentially for the selected execution only', () => {
    let received: ReviewPending[] | undefined;
    service.getAllPendings(pending.execucao_id).subscribe((items) => { received = items; });
    http.expectOne((req) => req.url === `/api/v1/execucoes/${pending.execucao_id}/pendencias/` && req.params.get('page') === '1')
      .flush({ count: 26, next: '?page=2', previous: null, results: [] });
    http.expectOne((req) => req.url === `/api/v1/execucoes/${pending.execucao_id}/pendencias/` && req.params.get('page') === '2')
      .flush({ count: 26, next: null, previous: '?page=1', results: [pending] });
    expect(received).toEqual([pending]);
  });

  it('posts the decision to the pending UUID with the contract payload', () => {
    service.createDecision(pending.id, 'rejeitada', 'Não corresponde ao cadastro.').subscribe();
    const request = http.expectOne(`/api/v1/pendencias/${pending.id}/decisoes/`);
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      resultado: 'rejeitada',
      justificativa: 'Não corresponde ao cadastro.',
    });
    request.flush({
      id: '33333333-3333-4333-8333-333333333333',
      pendencia_id: pending.id,
      usuario: { id: 7, nome_exibicao: 'Pessoa de Teste' },
      resultado: 'rejeitada',
      justificativa: 'Não corresponde ao cadastro.',
      decidido_em: '2026-11-16T10:05:00-03:00',
      valores_anteriores: {},
      valores_aprovados: {},
      validacao_aprovacao: {},
      versao_regras: '2.0.1',
      evento_id: '44444444-4444-4444-8444-444444444444',
    });
  });

  it('searches later queue pages for a pending after a proposal conflict', () => {
    service.findPendingByValidation(pending.execucao_id, 123, 'bairro_informado').subscribe((found) => {
      expect(found).toEqual(pending);
    });

    const firstPage = http.expectOne((req) => req.url === `/api/v1/execucoes/${pending.execucao_id}/pendencias/` && req.params.get('page') === '1');
    expect(firstPage.request.params.get('campo')).toBe('bairro_informado');
    firstPage.flush({
      count: 26,
      next: `http://localhost/api/v1/execucoes/${pending.execucao_id}/pendencias/?page=2`,
      previous: null,
      results: [],
    });

    const secondPage = http.expectOne((req) => req.url === `/api/v1/execucoes/${pending.execucao_id}/pendencias/` && req.params.get('page') === '2');
    expect(secondPage.request.params.get('campo')).toBe('bairro_informado');
    secondPage.flush({ count: 26, next: null, previous: '?page=1', results: [pending] });
  });
});
