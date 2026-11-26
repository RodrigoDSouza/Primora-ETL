
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { map, Observable } from 'rxjs';

export interface AuditUser {
  id: number;
  nome_exibicao: string;
}

export interface AuditEvent {
  id: string;
  criado_em: string;
  operacao: string | null;
  origem: string | null;
  resultado: string | null;
  arquivo_id: string | null;
  execucao_id: string | null;
  usuario_iniciador: AuditUser | null;
  usuario_decisor: AuditUser | null;
  evento_origem_id: string | null;
}

export interface AuditExecution {
  id: string;
  arquivo: {
    id: string;
    nome_original: string;
  };
  tipo: string;
  status: string;
  iniciado_em: string;
  finalizado_em: string | null;
  usuario_solicitante: AuditUser | null;
  executor: {
    tipo: string;
    nome_exibicao: string;
  } | null;
  total_linhas: number;
  versao_regras: string;
}

export interface AuditPage<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface AuditFilters {
  inicio?: string;
  fim?: string;
  usuario?: string;
  operacao?: string;
  resultado?: string;
  arquivo?: string;
  execucao?: string;
  cliente?: string;
  page?: number;
}

function readAuditPage<T>(value: unknown): AuditPage<T> {
  if (!value || typeof value !== 'object') {
    throw new Error('A API de auditoria retornou um envelope de paginação inválido.');
  }

  const page = value as Partial<AuditPage<T>>;
  if (
    !Number.isInteger(page.count) ||
    !Array.isArray(page.results) ||
    (page.next !== null && typeof page.next !== 'string') ||
    (page.previous !== null && typeof page.previous !== 'string')
  ) {
    throw new Error('A API de auditoria retornou um envelope de paginação inválido.');
  }

  return value as AuditPage<T>;
}

@Injectable({
  providedIn: 'root',
})
export class AuditService {
  private readonly http = inject(HttpClient);

  getEvents(
    filters: AuditFilters = {},
  ): Observable<AuditPage<AuditEvent>> {
    return this.http.get<unknown>(
      '/api/v1/auditoria/eventos/',
      {
        params: this.buildParams(filters),
      },
    ).pipe(map((response) => readAuditPage<AuditEvent>(response)));
  }

  getEvent(id: string): Observable<AuditEvent> {
    return this.http.get<AuditEvent>(
      `/api/v1/auditoria/eventos/${id}/`,
    );
  }

  getExecutions(
    filters: AuditFilters = {},
  ): Observable<AuditPage<AuditExecution>> {
    return this.http.get<unknown>(
      '/api/v1/auditoria/execucoes/',
      {
        params: this.buildParams(filters),
      },
    ).pipe(map((response) => readAuditPage<AuditExecution>(response)));
  }

  private buildParams(filters: AuditFilters): HttpParams {
    let params = new HttpParams();

    for (const [key, value] of Object.entries(filters)) {
      if (
        value !== undefined &&
        value !== null &&
        value !== ''
      ) {
        params = params.set(key, String(value));
      }
    }

    return params;
  }
}
