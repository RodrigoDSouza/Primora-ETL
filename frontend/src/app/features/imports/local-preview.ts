import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { LocalFilePreviewService } from '../../core/services/local-file-preview.service';
import type { LocalFilePreview } from '../../core/services/local-file-preview.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import type { PendingUpload } from '../../core/services/pending-upload.service';

@Component({
  selector: 'app-local-preview',
  templateUrl: './local-preview.html',
})
export class LocalPreview implements OnInit {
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

  preview: LocalFilePreview | null;
  selection: PendingUpload | null;
  isStarting = false;
  actionError = '';

  constructor(
    private readonly router: Router,
    private readonly pendingUpload: PendingUploadService,
    private readonly previewService: LocalFilePreviewService,
    private readonly cdr: ChangeDetectorRef,
  ) {
    this.preview = this.pendingUpload.getLocalPreview();
    this.selection = this.pendingUpload.getSelection();
  }

  ngOnInit(): void {
    if (!this.preview || !this.selection) {
      void this.router.navigate(['/importacoes/nova'], {
        queryParams: { aviso: 'previa-ausente' },
      });
    }
  }

  backToSelection(): void {
    void this.router.navigateByUrl('/importacoes/nova');
  }

  async startOfficialTreatment(): Promise<void> {
    if (!this.selection || this.isStarting) return;
    this.actionError = '';
    this.isStarting = true;
    this.cdr.markForCheck();
    const saved = this.pendingUpload.save(this.selection);
    if (!saved) {
      this.isStarting = false;
      this.actionError = 'O envio não pôde ser iniciado agora. Volte à seleção e tente novamente.';
      this.cdr.markForCheck();
      return;
    }
    await this.router.navigateByUrl('/importacoes/nova');
  }

  formatCell(value: unknown): string {
    return this.previewService.formatCell(value);
  }

  get selectedFileSize(): string {
    const size = this.selection?.file.size ?? 0;
    const kb = size / 1024;
    return kb >= 1024 ? `${(kb / 1024).toFixed(2)} MB` : `${kb.toFixed(2)} KB`;
  }

  isRequired(column: string): boolean {
    return this.requiredColumns.includes(column);
  }

  isMissing(column: string): boolean {
    return this.preview?.missingRequiredColumns.includes(column) ?? false;
  }
}
