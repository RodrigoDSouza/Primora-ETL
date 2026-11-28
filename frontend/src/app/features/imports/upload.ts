import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ActivatedRoute } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { ImportService } from '../../core/services/import.service';
import { AuthService } from '../../core/services/auth.service';
import { PendingUpload, PendingUploadService } from '../../core/services/pending-upload.service';
import { LocalFilePreviewService } from '../../core/services/local-file-preview.service';
import type { LocalFilePreview } from '../../core/services/local-file-preview.service';

@Component({
  selector: 'app-upload',
  imports: [FormsModule],
  templateUrl: './upload.html',
})
export class Upload implements OnInit {
  isUploading = false;
  isPreparingUpload = false;
  isPendingUpload = false;
  isReadingFile = false;
  isDragOver = false;
  apiError = '';
  fileError = '';
  feedback = '';
  sheetNames: string[] = [];
  delimiter = ';';
  sheetName = '';
  selectedFile: File | null = null;
  localPreview: LocalFilePreview | null = null;
  importName = '';
  private readRevision = 0;

  readonly maxFileSize = 10 * 1024 * 1024;
  readonly requiredColumns = [
    'id_cliente', 'razao_social', 'cnpj', 'telefone', 'email', 'bairro_informado',
    'cep', 'cidade', 'uf', 'data_cadastro', 'vendedor_responsavel',
  ];

  constructor(
    private readonly router: Router,
    private readonly route: ActivatedRoute,
    private readonly importService: ImportService,
    private readonly authService: AuthService,
    private readonly pendingUpload: PendingUploadService,
    private readonly filePreviewService: LocalFilePreviewService,
    private readonly cdr: ChangeDetectorRef,
  ) {}

  ngOnInit(): void {
    if (this.route.snapshot.queryParamMap.get('aviso') === 'previa-ausente') {
      this.feedback = 'A prévia não está mais disponível nesta sessão do navegador. Selecione o arquivo para gerar uma nova.';
    }
    const pending = this.pendingUpload.get();
    if (pending) {
      this.restoreSelection(pending, true);
      this.isPreparingUpload = true;
      this.authService.checkSession().subscribe({
        next: (authenticated) => {
          this.isPreparingUpload = false;
          if (authenticated) this.startUpload(pending);
          else {
            this.feedback = 'Entre para continuar o envio oficial do arquivo preservado.';
            this.cdr.markForCheck();
            this.navigateToLogin();
          }
          this.cdr.markForCheck();
        },
        error: () => {
          this.isPreparingUpload = false;
          this.apiError = 'NÃ£o foi possÃ­vel confirmar sua sessÃ£o. O arquivo foi preservado; tente novamente.';
          this.cdr.markForCheck();
        },
      });
      return;
    }

    const selection = this.pendingUpload.getSelection();
    if (selection) this.restoreSelection(selection, false);
    this.localPreview = this.pendingUpload.getLocalPreview();
  }

  removeSelectedFile(fileInput: HTMLInputElement): void {
    if (this.isPendingUpload || this.isUploading || this.isPreparingUpload) return;
    this.selectFile(null);
    this.delimiter = ';';
    this.sheetName = '';
    this.importName = '';
    fileInput.value = '';
    this.cdr.markForCheck();
  }

  onFileChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectFile(input.files?.[0] ?? null);
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.isDragOver = !this.isPendingUpload && !this.isUploading && !this.isPreparingUpload;
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    this.isDragOver = false;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.isDragOver = false;
    if (this.isPendingUpload || this.isUploading || this.isPreparingUpload) return;
    this.selectFile(event.dataTransfer?.files?.[0] ?? null);
  }

  private selectFile(file: File | null): void {
    if (!this.isPendingUpload) this.pendingUpload.clearSelection();
    this.selectedFile = file;
    this.fileError = '';
    if (!file) this.importName = '';
    this.feedback = '';
    this.apiError = '';
    this.sheetNames = [];
    this.sheetName = '';
    this.localPreview = null;
    this.readRevision += 1;

    if (!this.selectedFile) {
      this.pendingUpload.clearSelection();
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
      return;
    }

    this.persistSelection();
    if (['xls', 'xlsx'].includes(extension)) this.inspectSheets(this.selectedFile);
  }

  onDelimiterChange(): void {
    this.persistSelection();
  }

  onSheetChange(sheetName: string): void {
    this.sheetName = sheetName;
    this.persistSelection();
  }

  async viewPreview(): Promise<void> {
    this.feedback = '';
    this.apiError = '';
    const file = this.selectedFile;
    if (!file || this.fileError || this.isReadingFile || this.isPendingUpload) return;
    this.isReadingFile = true;
    this.cdr.markForCheck();
    try {
      const preview = await this.filePreviewService.read(file, this.delimiter, this.sheetName);
      this.pendingUpload.saveSelection({ file, delimiter: this.delimiter, sheetName: this.sheetName });
      this.pendingUpload.saveLocalPreview(preview);
      this.localPreview = preview;
    } catch (error: unknown) {
      this.fileError = error instanceof Error ? error.message : 'NÃ£o foi possÃ­vel ler o arquivo localmente.';
    } finally {
      this.isReadingFile = false;
      this.cdr.markForCheck();
    }
  }

  startOfficialUpload(): void {
    if (!this.selectedFile || !this.localPreview || this.isUploading || this.isPreparingUpload) return;
    const draft: PendingUpload = {
      file: this.selectedFile,
      delimiter: this.delimiter,
      sheetName: this.sheetName,
    };
    if (!this.pendingUpload.save(draft)) {
      this.apiError = 'Não foi possível preparar o envio. Tente novamente.';
      return;
    }
    this.checkSessionAndUpload(draft);
  }

  formatPreviewCell(value: unknown): string {
    return this.filePreviewService.formatCell(value);
  }

  retryOfficialUpload(): void {
    const pending = this.pendingUpload.get();
    if (pending && !this.isUploading && !this.isPreparingUpload) this.checkSessionAndUpload(pending);
  }

  cancelPendingUpload(fileInput: HTMLInputElement): void {
    if (this.isUploading || this.isPreparingUpload || !this.pendingUpload.cancel()) return;
    this.selectedFile = null;
    this.delimiter = ';';
    this.sheetName = '';
    this.isPendingUpload = false;
    this.sheetNames = [];
    this.fileError = '';
    this.apiError = '';
    this.feedback = 'Envio pendente cancelado. VocÃª pode selecionar outro arquivo.';
    fileInput.value = '';
    this.cdr.markForCheck();
  }

  private checkSessionAndUpload(draft: PendingUpload): void {
    this.isPreparingUpload = true;
    this.authService.checkSession().subscribe({
      next: (authenticated) => {
        this.isPreparingUpload = false;
        if (authenticated) this.startUpload(draft);
        else {
          this.cdr.markForCheck();
          this.navigateToLogin();
        }
      },
      error: () => {
        this.isPreparingUpload = false;
        this.apiError = 'NÃ£o foi possÃ­vel confirmar sua sessÃ£o. O arquivo foi preservado; tente novamente.';
        this.cdr.markForCheck();
      },
    });
  }

  private restoreSelection(draft: PendingUpload, pending: boolean): void {
    this.selectedFile = draft.file;
    this.delimiter = draft.delimiter;
    this.sheetName = draft.sheetName;
    this.isPendingUpload = pending;
    if (pending) this.inspectSheets(draft.file);
    this.cdr.markForCheck();
  }

  private persistSelection(): void {
    if (this.selectedFile && !this.isPendingUpload) {
      this.pendingUpload.saveSelection({
        file: this.selectedFile,
        delimiter: this.delimiter,
        sheetName: this.sheetName,
      });
    }
  }

  private inspectSheets(file: File): void {
    const revision = ++this.readRevision;
    this.isReadingFile = true;
    this.filePreviewService.inspectSheetNames(file).then(
      (sheets) => {
        if (revision !== this.readRevision) return;
        this.sheetNames = sheets;
        if (!sheets.includes(this.sheetName)) this.sheetName = sheets[0] ?? '';
        this.persistSelection();
        this.isReadingFile = false;
        this.cdr.markForCheck();
      },
      (error: unknown) => {
        if (revision !== this.readRevision) return;
        this.fileError = error instanceof Error ? error.message : 'NÃ£o foi possÃ­vel verificar as abas.';
        this.isReadingFile = false;
        this.cdr.markForCheck();
      },
    );
  }

  private startUpload(draft: PendingUpload): void {
    if (!this.pendingUpload.beginUpload()) {
      this.feedback = 'O envio deste arquivo jÃ¡ estÃ¡ em andamento.';
      this.cdr.markForCheck();
      return;
    }
    this.isPendingUpload = true;
    this.isUploading = true;
    this.apiError = '';
    this.cdr.markForCheck();

    this.importService.upload(draft.file, draft.delimiter, draft.sheetName).subscribe({
      next: (response) => {
        this.pendingUpload.complete();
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
          this.feedback = 'Sua sessÃ£o expirou. O arquivo foi preservado para continuar apÃ³s o login.';
          this.cdr.markForCheck();
          this.navigateToLogin();
          return;
        }
        this.apiError = this.getUploadErrorMessage(uploadError);
        this.feedback = 'A sessÃ£o continua ativa. A API recusou o envio; revise a mensagem antes de tentar novamente.';
        this.cdr.markForCheck();
      },
      error: () => {
        this.isPreparingUpload = false;
        this.pendingUpload.finishUpload();
        this.apiError = 'NÃ£o foi possÃ­vel confirmar sua sessÃ£o apÃ³s a recusa. O arquivo foi preservado; tente novamente.';
        this.cdr.markForCheck();
      },
    });
  }

  private navigateToLogin(): void {
    void this.router.navigate(['/entrar'], { queryParams: { returnUrl: '/importacoes/nova' } });
  }

  private getUploadErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) return 'NÃ£o foi possÃ­vel conectar ao servidor. Verifique se o Django estÃ¡ em execuÃ§Ã£o.';
      const body = error.error as Record<string, unknown> | null;
      if (body && typeof body['detail'] === 'string') return body['detail'];
      if (body && typeof body['mensagem'] === 'string') return body['mensagem'];
      if (body) {
        const messages = Object.values(body)
          .flatMap((value) => (Array.isArray(value) ? value : [value]))
          .filter((value): value is string => typeof value === 'string');
        if (messages.length) return messages.join(' ');
      }
    }
    return 'Ocorreu um erro ao enviar o arquivo. Tente novamente.';
  }

  get selectedFileSize(): string {
    if (!this.selectedFile) return '';
    const sizeInKb = this.selectedFile.size / 1024;
    return sizeInKb >= 1024 ? `${(sizeInKb / 1024).toFixed(2)} MB` : `${sizeInKb.toFixed(2)} KB`;
  }
}
