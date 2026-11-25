import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ProcessingError {
  codigo: string;
  mensagem: string;
}

export interface ProcessingExecution {
  id: string;
  arquivo_id: string;
  execucao_origem_id: string | null;
  tipo: string;
  status: string;
  versao_regras: string;
  iniciado_em: string;
  finalizado_em: string | null;
  total_linhas: number;
  metricas: Record<string, number | Record<string, number>>;
  erro: ProcessingError | null;
}

export interface ProcessingChange {
  id: number;
  campo: string;
  valor_original: string | number | boolean | null;
  valor_tratado: string | number | boolean | null;
  codigo_regra: string;
  versao_regra: string;
  criado_em: string;
}

export interface ProcessingValidation {
  id: number;
  campo: string;
  codigo_regra: string;
  resultado: string;
  severidade: string;
  mensagem: string;
  detalhes: Record<string, unknown>;
}

export interface TreatedRecord {
  [key: string]: unknown;

  alteracoes: ProcessingChange[];
  validacoes: ProcessingValidation[];
  status_qualidade: string;
}

export interface ProcessingResult {
  id: number;
  execucao_id: string;
  numero_linha: number;
  status_leitura: string;
  dados_originais: Record<
    string,
    string | number | boolean | null
  >;
  tratado: TreatedRecord | null;
}

export interface ProcessingResultsPage {
  count: number;
  next: string | null;
  previous: string | null;
  execucao: ProcessingExecution;
  results: ProcessingResult[];
}

@Injectable({
  providedIn: 'root',
})
export class ProcessingService {
  private readonly http = inject(HttpClient);

  process(arquivoId: string): Observable<ProcessingExecution> {
    return this.http.post<ProcessingExecution>(
      `/api/v1/importacoes/${arquivoId}/processar/`,
      {},
    );
  }

  reprocess(
    arquivoId: string,
    previousExecutionId: string,
  ): Observable<ProcessingExecution> {
    return this.http.post<ProcessingExecution>(
      `/api/v1/importacoes/${arquivoId}/processar/`,
      {
        reprocessar: true,
        execucao_anterior_id: previousExecutionId,
      },
    );
  }

  getResults(
    executionId: string,
    page = 1,
  ): Observable<ProcessingResultsPage> {
    return this.http.get<ProcessingResultsPage>(
      `/api/v1/execucoes/${executionId}/resultados/`,
      {
        params: { page },
      },
    );
  }
}