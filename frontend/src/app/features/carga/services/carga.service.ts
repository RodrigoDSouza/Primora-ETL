import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { HttpResponse } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  CargaCorrectionRequest,
  CargaCorrectionResponse,
  CargaExecution,
  CargaRecordDetail,
  CargaRecordsPage,
  CargaRevalidationRequest,
  CargaRevalidationResponse,
  CargaSituacao,
  CargaGoldSummary,
} from '../models/carga.models';

@Injectable({ providedIn: 'root' })
export class CargaService {
  private readonly http = inject(HttpClient);

  getExecution(executionId: string): Observable<CargaExecution> {
    return this.http.get<CargaExecution>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/`,
    );
  }

  getGoldSummary(executionId: string): Observable<CargaGoldSummary> {
    return this.http.get<CargaGoldSummary>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/gold/`,
    );
  }

  exportCsv(executionId: string, sha256Gold: string): Observable<HttpResponse<Blob>> {
    return this.http.post(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/exportacoes/`,
      {
        formato: 'csv',
        sha256_gold: sha256Gold,
        somente_elegiveis: false,
      },
      { observe: 'response', responseType: 'blob' },
    );
  }

  getRecords(
    executionId: string,
    situation: CargaSituacao = 'todos',
    page = 1,
  ): Observable<CargaRecordsPage> {
    const params = new HttpParams()
      .set('situacao', situation)
      .set('page', page);

    return this.http.get<CargaRecordsPage>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/carga/registros/`,
      { params },
    );
  }

  getRecordDetail(
    executionId: string,
    clientId: number,
  ): Observable<CargaRecordDetail> {
    return this.http.get<CargaRecordDetail>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/carga/registros/${clientId}/`,
    );
  }

  correctRecord(
    executionId: string,
    clientId: number,
    request: CargaCorrectionRequest,
  ): Observable<CargaCorrectionResponse> {
    return this.http.post<CargaCorrectionResponse>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/carga/registros/${clientId}/correcoes/`,
      request,
    );
  }

  revalidate(executionId: string, request: CargaRevalidationRequest): Observable<CargaRevalidationResponse> {
    return this.http.post<CargaRevalidationResponse>(
      `/api/v1/execucoes/${encodeURIComponent(executionId)}/carga/revalidar/`,
      request,
    );
  }
}
