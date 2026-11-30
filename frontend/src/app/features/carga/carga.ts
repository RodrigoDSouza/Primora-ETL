import { ChangeDetectionStrategy, ChangeDetectorRef, Component, inject } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { ProcessingService } from '../../core/services/processing.service';
import { RegistroDetalhe } from './components/registro-detalhe/registro-detalhe';
import { CargaService } from './services/carga.service';
import {
  CargaExecution,
  CargaRecord,
  CargaSituacao,
} from './models/carga.models';

@Component({
  selector: 'app-carga',
  imports: [RouterLink, RegistroDetalhe],
  templateUrl: './carga.html',
  styleUrl: './carga.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Carga {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly cargaService = inject(CargaService);
  private readonly processingService = inject(ProcessingService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly importId = this.route.snapshot.paramMap.get('id') ?? '';
  readonly pageSize = 25;
  executionId = this.route.snapshot.paramMap.get('executionId') ?? '';

  execution: CargaExecution | null = null;
  records: CargaRecord[] = [];
  selectedSituation: CargaSituacao = 'todos';
  expandedRecordId: number | null = null;

  counts = { todos: 0, pendentes: 0, resolvidos: 0 };
  resultCount = 0;
  currentPage = 1;
  hasNextPage = false;
  hasPreviousPage = false;

  isLoadingExecution = true;
  isLoadingRecords = false;
  isRestoringExecution = false;
  apiError = '';
  statusMessage = '';

  constructor() {
    if (!this.importId) {
      this.apiError = 'Identificador da importação não informado.';
      this.isLoadingExecution = false;
      return;
    }

    if (this.executionId) {
      this.loadExecution();
    } else {
      this.restoreLatestExecution();
    }
  }

  get statusLabel(): string {
    const labels: Record<string, string> = {
      executando: 'Em execução',
      concluido: 'Concluído',
      concluido_com_alertas: 'Concluído com alertas',
      falhou: 'Falhou',
    };
    return labels[this.execution?.status ?? ''] ?? this.execution?.status ?? '—';
  }

  get pageStart(): number {
    return this.resultCount === 0 ? 0 : (this.currentPage - 1) * this.pageSize + 1;
  }

  get pageEnd(): number {
    return Math.min(this.currentPage * this.pageSize, this.resultCount);
  }

  get canLoadPreviousPage(): boolean {
    return this.hasPreviousPage && !this.isLoadingRecords;
  }

  get canLoadNextPage(): boolean {
    return this.hasNextPage && !this.isLoadingRecords;
  }

  get isExecutionCompleted(): boolean {
    return ['concluido', 'concluido_com_alertas'].includes(this.execution?.status ?? '');
  }

  setSituation(situation: CargaSituacao): void {
    if (this.selectedSituation === situation || this.isLoadingRecords) return;
    this.selectedSituation = situation;
    this.currentPage = 1;
    this.loadRecords(1);
  }

  toggleRecord(record: CargaRecord): void {
    this.expandedRecordId = this.expandedRecordId === record.cliente_id
      ? null
      : record.cliente_id;
  }

  refreshExecution(): void {
    if (this.executionId && !this.isLoadingExecution) this.loadExecution();
  }

  handleRecordUpdated(): void {
    if (this.isExecutionCompleted) this.loadRecords(this.currentPage);
  }

  refreshRecords(): void {
    if (this.isExecutionCompleted) this.loadRecords(this.currentPage);
  }

  nextPage(): void {
    if (this.canLoadNextPage) this.loadRecords(this.currentPage + 1);
  }

  previousPage(): void {
    if (this.canLoadPreviousPage) this.loadRecords(this.currentPage - 1);
  }

  recordTitle(record: CargaRecord): string {
    const values = record.valores_efetivos ?? record.valores_tratados;
    const title = values['razao_social'] ?? values['nome'] ?? values['id_cliente'];
    return title === null || title === undefined || title === ''
      ? 'Registro sem identificação'
      : String(title);
  }

  recordIdentifier(record: CargaRecord): string {
    const values = record.valores_efetivos ?? record.valores_tratados;
    const cnpj = values['cnpj'];
    const clientId = values['id_cliente'];
    if (cnpj !== null && cnpj !== undefined && cnpj !== '') return `CNPJ: ${cnpj}`;
    if (clientId !== null && clientId !== undefined && clientId !== '') return `ID: ${clientId}`;
    return `Registro ${record.cliente_id}`;
  }

  private restoreLatestExecution(): void {
    this.isRestoringExecution = true;
    this.processingService.findLatestTreatment(this.importId).subscribe({
      next: (execution) => {
        this.isRestoringExecution = false;
        if (!execution) {
          this.isLoadingExecution = false;
          this.statusMessage = 'Ainda não existe uma execução de tratamento para esta importação.';
          this.cdr.markForCheck();
          return;
        }

        this.executionId = execution.id;
        void this.router.navigate(
          ['/importacoes', this.importId, 'tratamento', 'execucoes', execution.id],
          { replaceUrl: true },
        );
      },
      error: (error: unknown) => {
        this.isRestoringExecution = false;
        this.isLoadingExecution = false;
        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível recuperar a execução desta importação.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  private loadExecution(): void {
    this.isLoadingExecution = true;
    this.apiError = '';
    this.statusMessage = '';

    this.cargaService.getExecution(this.executionId).subscribe({
      next: (execution) => {
        if (execution.arquivo.id !== this.importId || execution.tipo !== 'tratamento') {
          this.isLoadingExecution = false;
          this.apiError = 'A execução retornada não corresponde a esta importação.';
          this.cdr.markForCheck();
          return;
        }

        this.execution = execution;
        this.isLoadingExecution = false;

        if (execution.status === 'executando') {
          this.statusMessage = 'O tratamento ainda está em andamento. Atualize a página quando a execução for concluída.';
          this.cdr.markForCheck();
          return;
        }

        if (execution.status === 'falhou') {
          this.statusMessage = 'A execução falhou. O reprocessamento será disponibilizado em uma próxima etapa.';
          this.cdr.markForCheck();
          return;
        }

        if (!this.isExecutionCompleted) {
          this.statusMessage = 'A execução ainda não está disponível para consulta na Carga.';
          this.cdr.markForCheck();
          return;
        }

        this.loadRecords(1);
      },
      error: (error: unknown) => {
        this.isLoadingExecution = false;
        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível carregar os dados da execução.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  private loadRecords(page: number): void {
    if (!this.executionId || !this.isExecutionCompleted) return;

    this.isLoadingRecords = true;
    this.apiError = '';
    this.cdr.markForCheck();

    this.cargaService.getRecords(this.executionId, this.selectedSituation, page).subscribe({
      next: (response) => {
        if (
          response.execucao_id !== this.executionId ||
          response.situacao_selecionada !== this.selectedSituation
        ) {
          this.isLoadingRecords = false;
          this.apiError = 'A resposta da Carga não corresponde à execução ou ao filtro selecionado.';
          this.cdr.markForCheck();
          return;
        }

        this.records = response.results;
        if (this.expandedRecordId !== null && !this.records.some((record) => record.cliente_id === this.expandedRecordId)) {
          this.expandedRecordId = null;
        }
        this.resultCount = response.count;
        this.counts = response.contadores;
        this.currentPage = page;
        this.hasNextPage = response.next !== null;
        this.hasPreviousPage = response.previous !== null;
        this.isLoadingRecords = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.isLoadingRecords = false;
        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível carregar os registros da Carga.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  private getErrorMessage(error: unknown, fallback: string): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) return 'Não foi possível conectar ao servidor Django.';
      if (error.status === 401 || error.status === 403) return 'Sua sessão expirou ou não possui autorização para acessar esta Carga.';
      if (error.status === 404) return 'A execução não foi encontrada ou ainda não está disponível para a Carga.';
      const body = error.error as { detail?: unknown } | null;
      if (typeof body?.detail === 'string') return body.detail;
    }
    return fallback;
  }
}
