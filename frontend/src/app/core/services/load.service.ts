import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface LoadCount {
  ocorrencias: number;
  registros_afetados: number;
}

export interface LoadSummary {
  execucao_id: string;
  status_execucao: string;
  dados_tratados: {
    total: number;
  };
  alertas: LoadCount & {
    erros: LoadCount;
  };
  pendencias: {
    total: number;
    abertas: number;
    aprovadas: number;
    rejeitadas: number;
  };
}

@Injectable({ providedIn: 'root' })
export class LoadService {
  private readonly http = inject(HttpClient);

  getSummary(executionId: string): Observable<LoadSummary> {
    return this.http.get<LoadSummary>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/carga/resumo/`,
    );
  }
}
