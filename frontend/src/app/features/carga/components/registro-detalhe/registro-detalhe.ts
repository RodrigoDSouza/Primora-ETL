import { ChangeDetectionStrategy, ChangeDetectorRef, Component, Input, OnChanges, inject } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';

import { CargaRecord, CargaRecordDetail } from '../../models/carga.models';
import { CargaService } from '../../services/carga.service';

interface CampoValor {
  campo: string;
  valor: string;
}

@Component({
  selector: 'app-registro-detalhe',
  standalone: true,
  templateUrl: './registro-detalhe.html',
  styleUrl: './registro-detalhe.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RegistroDetalhe implements OnChanges {
  @Input({ required: true }) executionId = '';
  @Input({ required: true }) record!: CargaRecord;

  private readonly cargaService = inject(CargaService);
  private readonly cdr = inject(ChangeDetectorRef);

  detail: CargaRecordDetail | null = null;
  isLoading = false;
  errorMessage = '';

  get originalFields(): CampoValor[] {
    return this.toFields(this.detail?.dados_originais);
  }

  get treatedFields(): CampoValor[] {
    return this.toFields(this.detail?.valores_tratados);
  }

  get effectiveFields(): CampoValor[] {
    return this.toFields(this.detail?.valores_efetivos);
  }

  ngOnChanges(): void {
    if (this.executionId && this.record) this.loadDetail();
  }

  private loadDetail(): void {
    this.isLoading = true;
    this.errorMessage = '';
    this.detail = null;

    this.cargaService.getRecordDetail(this.executionId, this.record.cliente_id).subscribe({
      next: (detail) => {
        this.detail = detail;
        this.isLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.isLoading = false;
        this.errorMessage = this.getErrorMessage(error);
        this.cdr.markForCheck();
      },
    });
  }

  private toFields(values: Record<string, unknown> | undefined): CampoValor[] {
    if (!values) return [];
    return Object.entries(values).map(([campo, valor]) => ({
      campo,
      valor: this.formatValue(valor),
    }));
  }

  private formatValue(value: unknown): string {
    if (value === null || value === undefined || value === '') return '—';
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  }

  private getErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) return 'Não foi possível conectar ao servidor para consultar este registro.';
      if (error.status === 401 || error.status === 403) return 'Sua sessão expirou ou não possui autorização para consultar este registro.';
      if (error.status === 404) return 'Este registro não foi encontrado nesta execução.';
      const detail = error.error as { detail?: unknown } | null;
      if (typeof detail?.detail === 'string') return detail.detail;
    }
    return 'Não foi possível carregar os detalhes deste registro.';
  }
}
