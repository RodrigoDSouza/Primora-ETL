import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import type { NgForm } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

@Component({
  selector: 'app-upload',
  imports: [FormsModule, RouterLink],
  templateUrl: './upload.html',
})
export class Upload {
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

  constructor(private readonly router: Router) {}

  onFileChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile = input.files?.[0] ?? null;
    this.fileError = '';
    this.feedback = '';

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

    if (form.invalid || !this.selectedFile || this.fileError) {
      return;
    }

    void this.router.navigate(['/importacoes', 'demonstracao'], {
      state: {
        fileName: this.selectedFile.name,
        fileSizeBytes: this.selectedFile.size,
        delimiter: this.delimiter,
        sheetName: this.sheetName,
      },
    });
  }

  get selectedFileSize(): string {
    if (!this.selectedFile) {
      return '';
    }

    const size = this.selectedFile.size / (1024 * 1024);
    return size < 1
      ? `${Math.max(1, Math.round(this.selectedFile.size / 1024))} KB`
      : `${size.toFixed(2)} MiB`;
  }
}
