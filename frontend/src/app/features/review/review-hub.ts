import { HttpErrorResponse } from '@angular/common/http';
import { DatePipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnDestroy, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import {
  ProcessingExecution,
  ProcessingExecutionReference,
  ProcessingResult,
  ProcessingService,
  ProcessingValidation,
} from '../../core/services/processing.service';
import {
  isReviewCorrectionEligible,
  ReviewDecision,
  ReviewPending,
  ReviewProposalField,
  ReviewService,
} from '../../core/services/review.service';

interface CorrectionRow {
  result: ProcessingResult;
  validation: ProcessingValidation;
  currentValue: unknown;
}

@Component({
  selector: 'app-review-hub',
  imports: [FormsModule, RouterLink, DatePipe],
  templateUrl: './review-hub.html',
})
export class ReviewHub implements OnDestroy {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly processing = inject(ProcessingService);
  private readonly review = inject(ReviewService);
  private readonly cdr = inject(ChangeDetectorRef);
  private executionRequest?: Subscription;
  private resultsRequest?: Subscription;
  private pendingsRequest?: Subscription;
  private pendingDetailRequest?: Subscription;

  executions: ProcessingExecutionReference[] = [];
  execution: ProcessingExecution | null = null;
  executionPage = 1;
  executionCount = 0;
  executionNext = false;
  executionPrevious = false;
  executionLoading = false;
  executionError = '';

  executionId = '';
  results: ProcessingResult[] = [];
  resultPage = 1;
  resultCount = 0;
  resultNext = false;
  resultPrevious = false;
  resultsLoading = false;
  resultsError = '';

  pendings: ReviewPending[] = [];
  pendingPage = 1;
  readonly pageSize = 25;
  pendingsLoading = false;
  pendingsError = '';
  selectedPending: ReviewPending | null = null;
  pendingDetailLoading = false;
  pendingDetailError = '';

  proposalValues: Record<number, string> = {};
  proposalSaving: Record<number, boolean> = {};
  proposalErrors: Record<number, string> = {};
  proposalFeedback: Record<number, string> = {};
  decisionResult: '' | 'aprovada' | 'rejeitada' = '';
  justification = '';
  decisionSaving = false;
  decisionError = '';
  feedback = '';

  readonly fieldLabels: Record<string, string> = {
    id_cliente: 'ID do cliente', razao_social: 'Razão social', cnpj: 'CNPJ',
    telefone: 'Telefone', email: 'E-mail', cep: 'CEP', uf: 'UF',
    cidade: 'Cidade', bairro_informado: 'Bairro informado',
    data_cadastro: 'Data de cadastro', vendedor_responsavel: 'Vendedor responsável',
  };

  constructor() {
    const requestedExecution = this.route.snapshot.queryParamMap.get('execucao');
    this.loadExecutions(1);
    if (requestedExecution) this.selectExecution(requestedExecution, false);
  }

  ngOnDestroy(): void {
    this.executionRequest?.unsubscribe();
    this.resultsRequest?.unsubscribe();
    this.pendingsRequest?.unsubscribe();
    this.pendingDetailRequest?.unsubscribe();
  }

  get correctionRows(): CorrectionRow[] {
    return this.results.flatMap((result) => {
      const treated = result.tratado;
      if (!treated) return [];
      return treated.validacoes.map((validation) => ({
        result,
        validation,
        currentValue: treated[validation.campo],
      }));
    });
  }

  get pagePendings(): ReviewPending[] {
    const start = (this.pendingPage - 1) * this.pageSize;
    return this.pendings.slice(start, start + this.pageSize);
  }

  get pendingPages(): number {
    return Math.max(1, Math.ceil(this.pendings.length / this.pageSize));
  }

  get resultPages(): number {
    return Math.max(1, Math.ceil(this.resultCount / this.pageSize));
  }

  get isReviewActionInProgress(): boolean {
    return this.decisionSaving || Object.values(this.proposalSaving).some(Boolean);
  }

  canPropose(row: CorrectionRow): boolean {
    return !!this.execution &&
      ['concluido', 'concluido_com_alertas'].includes(this.execution.status) &&
      isReviewCorrectionEligible(row.validation, row.currentValue) &&
      !this.pendingForRow(row);
  }

  pendingForRow(row: CorrectionRow): ReviewPending | undefined {
    const clientId = row.result.tratado?.['id'];
    return this.pendings.find((pending) =>
      pending.validacao_origem.id === row.validation.id ||
      (pending.cliente_id === clientId && pending.campos.includes(row.validation.campo)),
    );
  }

  selectExecution(value: string | ProcessingExecutionReference, updateUrl = true): void {
    const id = typeof value === 'string' ? value : value.id;
    if (this.isReviewActionInProgress && id !== this.executionId) return;
    if (!id || (id === this.executionId && (this.execution || this.resultsLoading))) return;
    this.executionId = id;
    this.execution = null;
    this.results = [];
    this.pendings = [];
    this.selectedPending = null;
    this.resultPage = 1;
    this.pendingPage = 1;
    this.feedback = '';
    if (updateUrl) {
      void this.router.navigate(['/revisao'], { queryParams: { execucao: id }, replaceUrl: true });
    }
    this.loadResults(1, id);
    this.loadPendings(id);
  }

  loadExecutionPage(page: number): void {
    this.loadExecutions(page);
  }

  loadResultPage(page: number): void {
    if (page < 1 || this.resultsLoading || !this.executionId) return;
    this.loadResults(page, this.executionId);
  }

  loadPendingPage(page: number): void {
    if (page < 1 || page > this.pendingPages) return;
    this.pendingPage = page;
  }

  setProposalValue(validationId: number, value: string): void {
    this.proposalValues[validationId] = value;
  }

  submitProposal(row: CorrectionRow): void {
    const { validation, currentValue } = row;
    const id = validation.id;
    const value = this.proposalValues[id] ?? '';
    if (!this.canPropose(row) || this.proposalSaving[id]) return;
    if (!value.trim() || value.length > 10000) {
      this.proposalErrors[id] = 'Informe um valor textual de até 10000 caracteres.';
      this.cdr.markForCheck();
      return;
    }
    this.proposalSaving[id] = true;
    this.proposalErrors[id] = '';
    this.proposalFeedback[id] = '';
    this.cdr.markForCheck();
    this.review.createProposal(
      id,
      validation.codigo_regra,
      validation.campo as ReviewProposalField,
      value,
    ).subscribe({
      next: (pending) => {
        this.proposalSaving[id] = false;
        this.proposalFeedback[id] = 'Proposta tecnicamente validada pelo servidor e registrada; ainda depende de decisão humana.';
        this.feedback = 'A proposta foi vinculada à validação e à execução selecionadas.';
        this.loadPendings(this.executionId);
        this.cdr.markForCheck();
        if (this.selectedPending?.id === pending.id) this.loadPending(pending.id);
      },
      error: (error: unknown) => {
        this.proposalSaving[id] = false;
        this.proposalErrors[id] = this.errorMessage(error, 'Não foi possível registrar a proposta.');
        if (error instanceof HttpErrorResponse && error.status === 409) {
          this.loadPendings(this.executionId);
        }
        this.cdr.markForCheck();
      },
    });
  }

  openPending(pending: ReviewPending): void {
    this.selectedPending = pending;
    this.decisionResult = '';
    this.justification = '';
    this.loadPending(pending.id);
  }

  submitDecision(): void {
    const pending = this.selectedPending;
    const justification = this.justification.trim();
    if (!pending || pending.situacao !== 'aberta' || !this.decisionResult ||
        !justification || justification.length > 2000 || this.decisionSaving) return;
    this.decisionSaving = true;
    this.decisionError = '';
    this.cdr.markForCheck();
    this.review.createDecision(pending.id, this.decisionResult, justification).subscribe({
      next: (decision) => {
        this.decisionSaving = false;
        this.feedback = `Decisão ${decision.resultado} registrada.`;
        this.pendingPage = Math.min(this.pendingPage, this.pendingPages);
        this.loadPendings(this.executionId);
        this.loadPending(pending.id);
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.decisionSaving = false;
        this.decisionError = this.errorMessage(error, 'Não foi possível registrar a decisão.');
        if (error instanceof HttpErrorResponse && error.status === 409) {
          // Refresh evidence and queue; never retry a decision automatically.
          this.loadPending(pending.id);
          this.loadPendings(this.executionId);
        }
        this.cdr.markForCheck();
      },
    });
  }

  displayValue(value: unknown): string {
    if (value === null) return 'Ausente';
    if (value === undefined) return '—';
    return typeof value === 'string' ? value : JSON.stringify(value);
  }

  statusLabel(status: string): string {
    return ({ aberta: 'Aberta', aprovada: 'Aprovada', rejeitada: 'Rejeitada' } as Record<string, string>)[status] ?? status;
  }

  private loadExecutions(page: number): void {
    this.executionRequest?.unsubscribe();
    this.executionPage = page;
    this.executionLoading = true;
    this.executionError = '';
    this.cdr.markForCheck();
    this.executionRequest = this.processing.getExecutions(page).subscribe({
      next: (response) => {
        this.executions = response.results.filter((item) => item.tipo === 'tratamento');
        this.executionCount = response.count;
        this.executionNext = response.next !== null;
        this.executionPrevious = response.previous !== null;
        this.executionLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.executionLoading = false;
        this.executionError = this.errorMessage(error, 'Não foi possível carregar as execuções.');
        this.cdr.markForCheck();
      },
    });
  }

  private loadResults(page: number, executionId: string): void {
    this.resultsRequest?.unsubscribe();
    this.resultsLoading = true;
    this.resultsError = '';
    this.cdr.markForCheck();
    this.resultsRequest = this.processing.getResults(executionId, page).subscribe({
      next: (response) => {
        if (response.execucao.id !== executionId || response.execucao.tipo !== 'tratamento') {
          this.results = [];
          this.execution = null;
          this.resultsError = 'A resposta não corresponde a uma execução de tratamento.';
        } else {
          this.execution = response.execucao;
          this.results = response.results;
          this.resultCount = response.count;
          this.resultPage = page;
          this.resultNext = response.next !== null;
          this.resultPrevious = response.previous !== null;
        }
        this.resultsLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.results = [];
        this.resultsLoading = false;
        this.resultsError = this.errorMessage(error, 'Não foi possível carregar os resultados.');
        this.cdr.markForCheck();
      },
    });
  }

  private loadPendings(executionId: string): void {
    this.pendingsRequest?.unsubscribe();
    this.pendingsLoading = true;
    this.pendingsError = '';
    this.cdr.markForCheck();
    this.pendingsRequest = this.review.getAllPendings(executionId).subscribe({
      next: (pendings) => {
        this.pendings = pendings;
        this.pendingPage = Math.min(this.pendingPage, Math.max(1, Math.ceil(pendings.length / this.pageSize)));
        this.pendingsLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.pendings = [];
        this.pendingsLoading = false;
        this.pendingsError = this.errorMessage(error, 'Não foi possível carregar as pendências.');
        this.cdr.markForCheck();
      },
    });
  }

  private loadPending(id: string): void {
    this.pendingDetailRequest?.unsubscribe();
    this.pendingDetailLoading = true;
    this.pendingDetailError = '';
    this.pendingDetailRequest = this.review.getPending(id).subscribe({
      next: (pending) => {
        this.selectedPending = pending;
        this.pendingDetailLoading = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.pendingDetailLoading = false;
        this.pendingDetailError = this.errorMessage(error, 'Não foi possível atualizar a pendência.');
        this.cdr.markForCheck();
      },
    });
  }

  private errorMessage(error: unknown, fallback: string): string {
    if (!(error instanceof HttpErrorResponse)) return error instanceof Error ? error.message : fallback;
    const body = error.error && typeof error.error === 'object' ? error.error as Record<string, unknown> : {};
    const bodyMessage = typeof body['detail'] === 'string'
      ? body['detail']
      : Object.values(body).flatMap((value) => Array.isArray(value) ? value : [value])
        .filter((value): value is string => typeof value === 'string').join(' ');
    if (error.status === 400) return bodyMessage || 'Os dados enviados foram recusados. Confira a proposta.';
    if (error.status === 403) return 'Sessão expirada ou operação não autorizada. Entre novamente.';
    if (error.status === 404) return 'A execução, validação ou pendência não está disponível no seu escopo.';
    if (error.status === 409) return bodyMessage || 'O contexto mudou. A pendência foi atualizada.';
    if (error.status === 503) return 'O serviço está temporariamente indisponível. Tente novamente mais tarde.';
    if (error.status === 0) return 'Não foi possível conectar ao Django.';
    return bodyMessage || fallback;
  }
}
