import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import type { NgForm } from '@angular/forms';
import { Router } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { ImportService } from '../../core/services/import.service';
import { AuthService } from '../../core/services/auth.service';
import { PendingUpload, PendingUploadService } from '../../core/services/pending-upload.service';

@Component({
  selector: 'app-upload',
  imports: [FormsModule],
  templateUrl: './upload.html',
})
export class Upload implements OnInit {
  isUploading = false;
  isPreparingUpload = false;
  isPendingUpload = false;
  requiresLogin = false;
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
    private readonly importService: ImportService,
    private readonly authService: AuthService,
    private readonly pendingUpload: PendingUploadService,
    private readonly cdr: ChangeDetectorRef,
  ) {}

  ngOnInit(): void {
    const pending = this.pendingUpload.get();
    if (!pending) return;

    this.restorePendingUpload(pending);
    this.isPreparingUpload = true;
    this.authService.checkSession().subscribe({
      next: (authenticated) => {
        this.isPreparingUpload = false;
        if (authenticated) {
          this.startUpload(pending);
        } else {
          this.requiresLogin = true;
          this.feedback = 'Entre para continuar o envio do arquivo selecionado.';
        }
        this.cdr.markForCheck();
      },
      error: () => {
        this.isPreparingUpload = false;
        this.apiError = 'Não foi possível confirmar sua sessão. O arquivo foi preservado; tente novamente.';
        this.cdr.markForCheck();
      },
    });
  }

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
      this.isUploading ||
      this.isPreparingUpload
    ) {
      return;
    }

    const draft: PendingUpload = {
      file: this.selectedFile,
      delimiter: this.delimiter,
      sheetName: this.sheetName.trim(),
    };
    if (!this.pendingUpload.save(draft)) {
      this.feedback = 'Cancele o envio pendente antes de escolher outro arquivo.';
      this.cdr.markForCheck();
      return;
    }

    this.isPendingUpload = true;
    this.isPreparingUpload = true;
    this.requiresLogin = false;
    this.cdr.markForCheck();

    this.authService.checkSession().subscribe({
      next: (authenticated) => {
        if (authenticated) {
          this.startUpload(draft);
          return;
        }

        this.isPreparingUpload = false;
        this.requiresLogin = true;
        this.feedback = 'Entre para enviar o arquivo selecionado. Ele ficará preservado durante o login.';
        this.cdr.markForCheck();
        this.navigateToLogin();
      },
      error: () => {
        this.isPreparingUpload = false;
        this.apiError = 'Não foi possível confirmar sua sessão. O arquivo foi preservado; tente novamente.';
        this.cdr.markForCheck();
      },
    });
  }

  continueToLogin(): void {
    if (this.pendingUpload.hasPendingUpload()) this.navigateToLogin();
  }

  cancelPendingUpload(fileInput: HTMLInputElement): void {
    if (this.isUploading || this.isPreparingUpload) return;
    if (!this.pendingUpload.cancel()) return;
    this.selectedFile = null;
    this.delimiter = ';';
    this.sheetName = '';
    this.isPendingUpload = false;
    this.requiresLogin = false;
    this.feedback = 'Envio pendente cancelado. Você pode selecionar outro arquivo.';
    this.apiError = '';
    fileInput.value = '';
    this.cdr.markForCheck();
  }

  private restorePendingUpload(draft: PendingUpload): void {
    this.selectedFile = draft.file;
    this.delimiter = draft.delimiter;
    this.sheetName = draft.sheetName;
    this.isPendingUpload = true;
    this.fileError = '';
    this.feedback = 'Arquivo e opções preservados. Retomando o envio...';
    this.cdr.markForCheck();
  }

  private startUpload(draft: PendingUpload): void {
    this.isPreparingUpload = false;
    if (!this.pendingUpload.beginUpload()) {
      this.feedback = 'O envio deste arquivo já está em andamento.';
      this.cdr.markForCheck();
      return;
    }

    this.requiresLogin = false;
    this.isUploading = true;
    this.apiError = '';
    this.cdr.markForCheck();

    this.importService.upload(draft.file, draft.delimiter, draft.sheetName).subscribe({
      next: (response) => {
        this.pendingUpload.clear();
        this.isUploading = false;
        this.isPendingUpload = false;
        this.cdr.markForCheck();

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
        if (error instanceof HttpErrorResponse && (error.status === 401 || error.status === 403)) {
          this.confirmSessionAfterRejection(error);
          return;
        }

        this.pendingUpload.finishUpload();
        this.apiError = this.getUploadErrorMessage(error);
        this.cdr.markForCheck();
      },
    });
  }

  private confirmSessionAfterRejection(uploadError: unknown): void {
    this.isPreparingUpload = true;
    this.authService.refreshSession().subscribe({
      next: (authenticated) => {
        this.isPreparingUpload = false;
        this.pendingUpload.finishUpload();
        if (!authenticated) {
          this.requiresLogin = true;
          this.feedback = 'Sua sessão expirou. O arquivo foi preservado para continuar após o login.';
          this.cdr.markForCheck();
          this.navigateToLogin();
          return;
        }

        this.apiError = this.getUploadErrorMessage(uploadError);
        this.feedback = 'A sessão continua ativa. A API recusou o envio; revise a mensagem antes de tentar novamente.';
        this.cdr.markForCheck();
      },
      error: () => {
        this.isPreparingUpload = false;
        this.pendingUpload.finishUpload();
        this.apiError = 'Não foi possível confirmar sua sessão após a recusa. O arquivo foi preservado; tente novamente.';
        this.cdr.markForCheck();
      },
    });
  }

  private navigateToLogin(): void {
    void this.router.navigate(['/entrar'], {
      queryParams: { returnUrl: '/importacoes/nova' },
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
