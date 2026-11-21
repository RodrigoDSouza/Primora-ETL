
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ImportacaoUpload {
  id: string;
  nome_original: string;
  formato: string;
  tamanho_bytes: number;
  status_validacao: string;
  mensagem_validacao: string;
  colunas: string[];
  total_linhas: number;
  abas: string[];
  aba_selecionada: string;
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
}
