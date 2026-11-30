import {
  ChangeDetectionStrategy,
  ChangeDetectorRef,
  Component,
  EventEmitter,
  Input,
  OnChanges,
  Output,
  inject,
} from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { DatePipe } from '@angular/common';

import {
  CargaOccurrence,
  CargaRecord,
  CargaRecordDetail,
} from '../../models/carga.models';
import { CargaService } from '../../services/carga.service';

interface CampoValor {
  campo: string;
  valor: string;
}

@Component({
  selector: 'app-registro-detalhe',
  standalone: true,
  imports: [DatePipe],
  templateUrl: './registro-detalhe.html',
  styleUrl: './registro-detalhe.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RegistroDetalhe implements OnChanges {
  @Input({ required: true }) executionId = '';
  @Input({ required: true }) record!: CargaRecord;
  @Output() updated = new EventEmitter<void>();

  private readonly cargaService = inject(CargaService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly editableFields = [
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

  detail: CargaRecordDetail | null = null;
  isLoading = false;
  errorMessage = '';
  expandedOccurrenceKey: string | null = null;
  draftValues: Record<string, string> = {};
  savingOccurrenceKey: string | null = null;
  pendingRevisionId: string | null = null;
  actionMessage = '';
  actionError = '';

  get originalFields(): CampoValor[] {
    return this.toFields(this.detail?.dados_originais);
  }

  get treatedFields(): CampoValor[] {
    return this.toFields(this.detail?.valores_tratados);
  }

  get effectiveFields(): CampoValor[] {
    return this.toFields(this.detail?.valores_efetivos);
  }

  get pendingOccurrences(): CargaOccurrence[] {
    return (this.detail?.ocorrencias ?? []).filter((item) => item.bloqueante);
  }

  get alertOccurrences(): CargaOccurrence[] {
    return (this.detail?.ocorrencias ?? []).filter((item) => !item.bloqueante);
  }

  ngOnChanges(): void {
    if (this.executionId && this.record) this.loadDetail();
  }

  occurrenceKey(occurrence: CargaOccurrence): string {
    return `${occurrence.campo}::${occurrence.codigo}::${occurrence.origem}`;
  }

  isOccurrenceExpanded(occurrence: CargaOccurrence): boolean {
    return this.expandedOccurrenceKey === this.occurrenceKey(occurrence);
  }

  toggleOccurrence(occurrence: CargaOccurrence): void {
    const key = this.occurrenceKey(occurrence);
    this.expandedOccurrenceKey = this.expandedOccurrenceKey === key ? null : key;
    this.actionMessage = '';
    this.actionError = '';
    if (this.expandedOccurrenceKey === key) {
      const current = this.detail?.valores_efetivos[occurrence.campo];
      this.draftValues[occurrence.campo] = this.formatValue(current) === '—'
        ? ''
        : this.formatValue(current);
    }
    this.cdr.markForCheck();
  }

  setDraftValue(field: string, value: string): void {
    this.draftValues = { ...this.draftValues, [field]: value };
    if (value.trim()) this.actionError = '';
  }

  isDraftEmpty(occurrence: CargaOccurrence): boolean {
    return !(this.draftValues[occurrence.campo] ?? '').trim();
  }

  isEditable(occurrence: CargaOccurrence): boolean {
    return this.editableFields.includes(occurrence.campo);
  }

  actionLabel(occurrence: CargaOccurrence): string {
    return occurrence.bloqueante ? 'Salvar correção e validar' : 'Salvar valor opcional e validar';
  }

  savingLabel(occurrence: CargaOccurrence): string {
    return occurrence.bloqueante ? 'Salvando e validando…' : 'Salvando valor e validando…';
  }

  saveOccurrence(occurrence: CargaOccurrence): void {
    const key = this.occurrenceKey(occurrence);
    if (!this.isEditable(occurrence) || this.savingOccurrenceKey) return;

    const value = this.draftValues[occurrence.campo] ?? '';
    if (!value.trim()) {
      this.actionError = 'Este campo não pode ficar vazio. Informe um valor antes de salvar.';
      this.actionMessage = '';
      this.cdr.markForCheck();
      return;
    }
    const current = this.formatValue(this.detail?.valores_efetivos[occurrence.campo]);
    const comparableCurrent = current === '—' ? '' : current.trim();
    if (value.trim() === comparableCurrent) {
      this.actionError = 'Informe um valor diferente do valor efetivo atual.';
      this.actionMessage = '';
      return;
    }

    this.savingOccurrenceKey = key;
    this.actionError = '';
    this.actionMessage = 'Registrando correção versionada…';
    this.cdr.markForCheck();

    this.cargaService.correctRecord(this.executionId, this.record.cliente_id, {
      valores: { [occurrence.campo]: value },
    }).subscribe({
      next: (revision) => {
        this.pendingRevisionId = revision.id;
        this.actionMessage = 'Correção registrada. Revalidando os registros da execução…';
        this.cdr.markForCheck();
        this.cargaService.revalidate(this.executionId, { revisao_id: revision.id }).subscribe({
          next: (result) => {
            this.savingOccurrenceKey = null;
            this.pendingRevisionId = null;
            this.actionMessage = result.pendentes > 0
              ? 'Revalidação concluída. Confira as pendências que permaneceram.'
              : 'Revalidação concluída com sucesso.';
            this.loadDetail();
            this.updated.emit();
            this.cdr.markForCheck();
          },
          error: (error: unknown) => {
            this.savingOccurrenceKey = null;
            this.actionMessage = '';
            this.actionError = this.getErrorMessage(
              error,
              'A correção foi registrada, mas a revalidação não foi concluída. Você pode tentar novamente.',
            );
            // Keep the last assessed occurrence list visible until revalidation succeeds.
            this.cdr.markForCheck();
          },
        });
      },
      error: (error: unknown) => {
        this.savingOccurrenceKey = null;
        this.actionMessage = '';
        this.actionError = this.getErrorMessage(error, 'Não foi possível registrar a correção.');
        this.cdr.markForCheck();
      },
    });
  }

  retryRevalidation(): void {
    if (!this.pendingRevisionId || this.savingOccurrenceKey) return;
    this.savingOccurrenceKey = 'revalidation';
    this.actionError = '';
    this.actionMessage = 'Tentando revalidar os registros da execução…';
    this.cdr.markForCheck();

    this.cargaService.revalidate(this.executionId, { revisao_id: this.pendingRevisionId }).subscribe({
      next: (result) => {
        this.savingOccurrenceKey = null;
        this.pendingRevisionId = null;
        this.actionMessage = result.pendentes > 0
          ? 'Revalidação concluída. Confira as pendências que permaneceram.'
          : 'Revalidação concluída com sucesso.';
        this.loadDetail();
        this.updated.emit();
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.savingOccurrenceKey = null;
        this.actionMessage = '';
        this.actionError = this.getErrorMessage(error, 'Não foi possível concluir a revalidação. Tente novamente.');
        this.cdr.markForCheck();
      },
    });
  }
  private loadDetail(): void {
    this.isLoading = true;
    this.errorMessage = '';

    this.cargaService.getRecordDetail(this.executionId, this.record.cliente_id).subscribe({
      next: (detail) => {
        this.detail = detail;
        this.isLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.isLoading = false;
        this.errorMessage = this.getErrorMessage(error, 'Não foi possível carregar os detalhes deste registro.');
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

  private getErrorMessage(error: unknown, fallback: string): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) return 'Não foi possível conectar ao servidor.';
      if (error.status === 400) {
        const body = error.error as { detail?: unknown; valores?: unknown } | null;
        if (typeof body?.detail === 'string') return body.detail;
        if (Array.isArray(body?.valores)) return body.valores.join(' ');
        if (body?.valores && typeof body.valores === 'object') {
          return Object.values(body.valores as Record<string, unknown>).flat().join(' ');
        }
      }
      if (error.status === 401 || error.status === 403) return 'Sua sessão expirou ou não possui autorização para corrigir este registro.';
      if (error.status === 404) return 'Este registro ou execução não foi encontrado.';
    }
    return fallback;
  }
}
