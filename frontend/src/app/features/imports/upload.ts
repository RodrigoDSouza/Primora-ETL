import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import type { NgForm } from '@angular/forms';
import { Router} from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { ImportService } from '../../core/services/import.service';

@Component({
  selector: 'app-upload',
  imports: [FormsModule],
  templateUrl: './upload.html',
})
export class Upload {
  isUploading = false;
  apiError = '';
  delimiter = ';';
  sheetName = '';
  selectedFile: File | null = null;
  fileError = '';
  feedback = '';

  readonly maxFileSize = 10 * 1024 * 1024;
  readonly requiredColumns = [
    'id_cliente',
    'razao_social',
    'cnpj',
    'telefone',
    'email',
    'bairro_informado',
    'cep',
    'cidade',
    'uf',
    'data_cadastro',
    'vendedor_responsavel',
  ];

  constructor(
    private readonly router: Router,
    private readonly importService: ImportService
    ) {}

  onFileChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile = input.files?.[0] ?? null;
    this.fileError = '';
    this.feedback = '';
    this.apiError = '';

    if (!this.selectedFile) {
      return;
    }

    const extension = this.selectedFile.name.split('.').pop()?.toLowerCase();
    if (!extension || !['csv', 'xls', 'xlsx', 'json'].includes(extension)) {
      this.fileError = 'Formato não permitido. Envie CSV, XLS, XLSX ou JSON.';
      return;
    }

    if (this.selectedFile.size === 0) {
      this.fileError = 'O arquivo está vazio.';
      return;
    }

    if (this.selectedFile.size > this.maxFileSize) {
      this.fileError = 'O arquivo excede o limite de 10 MiB.';
    }
  }

  onSubmit(form: NgForm): void {
  this.feedback = '';
  this.apiError = '';

  if (
    form.invalid ||
    !this.selectedFile ||
    this.fileError ||
    this.isUploading
  ) {
    return;
  }

  this.isUploading = true;

  this.importService
    .upload(this.selectedFile, this.delimiter, this.sheetName.trim())
    .subscribe({
      next: (response) => {
        this.isUploading = false;

        void this.router.navigate(['/importacoes', response.id], {
          state: {
            fileName: response.nome_original,
            fileSizeBytes: response.tamanho_bytes,
            status: response.status_validacao,
            columns: response.colunas,
            totalRows: response.total_linhas,
            sheets: response.abas,
            selectedSheet: response.aba_selecionada,
          },
        });
      },
      error: (error: unknown) => {
        this.isUploading = false;
        this.apiError = this.getUploadErrorMessage(error);
      },
    });
}


private getUploadErrorMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse) {
    if (error.status === 0) {
      return 'Não foi possível conectar ao servidor. Verifique se o Django está em execução.';
    }

    const body = error.error as Record<string, unknown> | null;

    if (body && typeof body['detail'] === 'string') {
      return body['detail'];
    }

    if (body && typeof body['mensagem'] === 'string') {
      return body['mensagem'];
    }

    if (body) {
      const messages = Object.values(body)
        .flatMap((value) => (Array.isArray(value) ? value : [value]))
        .filter((value): value is string => typeof value === 'string');

      if (messages.length > 0) {
        return messages.join(' ');
      }
    }
  }

  return 'Ocorreu um erro ao enviar o arquivo. Tente novamente.';
}

get selectedFileSize(): string {
  if (!this.selectedFile) {
    return '';
  }

  const sizeInKb = this.selectedFile.size / 1024;

  return sizeInKb >= 1024
    ? `${(sizeInKb / 1024).toFixed(2)} MB`
    : `${sizeInKb.toFixed(2)} KB`;
}

}
