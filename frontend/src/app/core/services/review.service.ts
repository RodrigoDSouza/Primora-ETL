import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { EMPTY, Observable, defaultIfEmpty, expand, find, from, map, mergeMap } from 'rxjs';

export interface ReviewUser {
  id: number;
  nome_exibicao: string;
}

export interface ReviewEvidence {
  id: number;
  campo: string;
  codigo_regra: string;
  severidade: string;
  mensagem: string;
}

export interface ReviewDecision {
  id: string;
  pendencia_id: string;
  usuario: ReviewUser;
  resultado: string;
  justificativa: string;
  decidido_em: string;
  valores_anteriores: Record<string, unknown>;
  valores_aprovados: Record<string, unknown>;
  validacao_aprovacao: Record<string, unknown>;
  versao_regras: string;
  evento_id: string;
}

export interface ReviewPending {
  id: string;
  execucao_id: string;
  cliente_id: number;
  registro_bruto_id: number;
  validacao_origem: ReviewEvidence;
  consulta_cep_id: number | null;
  origem: string;
  campos: string[];
  valores_anteriores: Record<string, unknown>;
  valores_propostos: Record<string, unknown>;
  proposta_por: ReviewUser | null;
  situacao: string;
  versao_contrato: string;
  criado_em: string;
  decisao: ReviewDecision | null;
}

export interface ReviewPage<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ReviewFilters {
  situacao?: 'aberta' | 'aprovada' | 'rejeitada';
  origem?: 'postal' | 'usuario';
  campo?: string;
  page?: number | 'last';
}

export type ReviewProposalField =
  | 'id_cliente'
  | 'razao_social'
  | 'cnpj'
  | 'cep'
  | 'uf'
  | 'cidade'
  | 'bairro_informado'
  | 'data_cadastro';

export type ReviewMissingCode =
  | 'ID_AUSENTE'
  | 'RAZAO_AUSENTE'
  | 'CNPJ_AUSENTE'
  | 'CEP_AUSENTE'
  | 'UF_AUSENTE'
  | 'CIDADE_AUSENTE'
  | 'BAIRRO_AUSENTE'
  | 'DATA_AUSENTE';

export const REVIEW_MISSING_FIELDS: Readonly<Record<ReviewMissingCode, ReviewProposalField>> = {
  ID_AUSENTE: 'id_cliente',
  RAZAO_AUSENTE: 'razao_social',
  CNPJ_AUSENTE: 'cnpj',
  CEP_AUSENTE: 'cep',
  UF_AUSENTE: 'uf',
  CIDADE_AUSENTE: 'cidade',
  BAIRRO_AUSENTE: 'bairro_informado',
  DATA_AUSENTE: 'data_cadastro',
};

@Injectable({ providedIn: 'root' })
export class ReviewService {
  private readonly http = inject(HttpClient);

  getPendings(
    executionId: string,
    filters: ReviewFilters = {},
  ): Observable<ReviewPage<ReviewPending>> {
    return this.http.get<ReviewPage<ReviewPending>>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/pendencias/`,
      { params: this.buildParams(filters) },
    );
  }

  getPending(pendingId: string): Observable<ReviewPending> {
    return this.http.get<ReviewPending>(
      `/api/v1/pendencias/${encodeURIComponent(pendingId)}/`,
    );
  }

  createProposal(
    validationId: number,
    code: string,
    field: string,
    value: string,
  ): Observable<ReviewPending> {
    if (
      !Number.isSafeInteger(validationId) ||
      validationId <= 0 ||
      !(code in REVIEW_MISSING_FIELDS) ||
      REVIEW_MISSING_FIELDS[code as ReviewMissingCode] !== field ||
      typeof value !== 'string' ||
      !value.trim() ||
      value.length > 10000
    ) {
      throw new Error('Informe um valor válido para a evidência de campo ausente elegível.');
    }

    return this.http.post<ReviewPending>(
      `/api/v1/validacoes/${validationId}/propostas/`,
      { valores_propostos: { [field]: value } },
    );
  }

  createDecision(
    pendingId: string,
    resultado: 'aprovada' | 'rejeitada',
    justificativa: string,
  ): Observable<ReviewDecision> {
    if (
      !['aprovada', 'rejeitada'].includes(resultado) ||
      !justificativa.trim() ||
      justificativa.length > 2000
    ) {
      throw new Error('Informe um resultado permitido e uma justificativa de até 2000 caracteres.');
    }

    return this.http.post<ReviewDecision>(
      `/api/v1/pendencias/${encodeURIComponent(pendingId)}/decisoes/`,
      { resultado, justificativa },
    );
  }

  findPendingByValidation(
    executionId: string,
    validationId: number,
    field: string,
  ): Observable<ReviewPending | null> {
    const filters = { campo: field };
    let pageNumber = 1;

    return this.getPendings(executionId, { ...filters, page: pageNumber }).pipe(
      expand((page) => {
        if (!page.next) return EMPTY;
        pageNumber += 1;
        return this.getPendings(executionId, { ...filters, page: pageNumber });
      }),
      mergeMap((page) => from(page.results)),
      find((pending) => pending.validacao_origem.id === validationId),
      map((pending) => pending ?? null),
      defaultIfEmpty(null),
    );
  }

  private buildParams(filters: ReviewFilters): HttpParams {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== null && value !== '') {
        params = params.set(key, String(value));
      }
    }
    return params;
  }
}
