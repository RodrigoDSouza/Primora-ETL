
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ImportacaoUpload {
  id: string;
  nome_original: string;
  formato: string;
  tamanho_bytes: number;
  status_validacao: string;
  mensagem_validacao: string | null;
  colunas: string[];
  total_linhas: number;
  abas: string[];
  aba_selecionada: string;
}

export interface ImportacaoDetalhe {
  id: string;
  nome_original: string;
  formato: string;
  status_validacao: string;
  enviado_em: string;
  responsavel: {
    id: number;
    nome_exibicao: string;
  } | null;
  total_linhas: number;
  abas: string[];
  aba_selecionada: string;
  mensagem_validacao: string | null;
}

export interface ImportacaoPrevia {
  arquivo_id: string;
  status_validacao: string;
  total_linhas: number;
  limite_previa: number;
  colunas: string[];
  registros: Record<string, string | number | boolean | null>[];
}

export interface ImportacaoConfirmacao {
  arquivo_id: string;
  execucao_id: string;
  status: string;
  total_linhas: number;
}

@Injectable({
  providedIn: 'root',
})
export class ImportService {
  private readonly http = inject(HttpClient);

  upload(
    file: File,
    delimiter: string,
    sheetName: string,
  ): Observable<ImportacaoUpload> {
    const formData = new FormData();

    formData.append('arquivo', file);
    formData.append('delimitador', delimiter);
    formData.append('aba', sheetName);

    return this.http.post<ImportacaoUpload>(
      '/api/v1/importacoes/upload/',
      formData,
    );
  }

  getImportacao(id: string): Observable<ImportacaoDetalhe> {
    return this.http.get<ImportacaoDetalhe>(
      `/api/v1/importacoes/${id}/`,
    );
  }

  getPrevia(id: string): Observable<ImportacaoPrevia> {
    return this.http.get<ImportacaoPrevia>(
      `/api/v1/importacoes/${id}/previa/`,
    );
  }

  prevalidar(
    id: string,
    aba: string,
  ): Observable<ImportacaoUpload> {
    return this.http.post<ImportacaoUpload>(
      `/api/v1/importacoes/${id}/prevalidar/`,
      { aba },
    );
  }

  confirmar(id: string): Observable<ImportacaoConfirmacao> {
    return this.http.post<ImportacaoConfirmacao>(
      `/api/v1/importacoes/${id}/confirmar/`,
      {},
    );
  }
}
