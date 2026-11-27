import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectorRef, Component, OnDestroy, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import {
  ReviewDecision,
  ReviewFilters,
  ReviewPending,
  ReviewService,
} from '../../core/services/review.service';

interface ReviewFilterForm {
  situacao: '' | 'aberta' | 'aprovada' | 'rejeitada';
  origem: '' | 'postal' | 'usuario';
  campo: string;
}

interface ReviewNavigationState {
  focusPendingId?: string;
  feedback?: string;
  conflictMessage?: string;
}

@Component({
  selector: 'app-review',
  imports: [FormsModule, RouterLink],
  templateUrl: './review.html',
})
export class Review implements OnDestroy {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly reviewService = inject(ReviewService);
  private readonly cdr = inject(ChangeDetectorRef);
  private listRequest?: Subscription;
  private detailRequest?: Subscription;

  readonly importId: string;
  readonly executionId: string;
  readonly resultPage: number;
  readonly pageSize = 25;
  readonly fields = [
    'id_cliente',
    'razao_social',
    'cnpj',
    'telefone',
    'email',
    'bairro_informado',
    'bairro_agrupamento',
    'cep',
    'cidade',
    'uf',
    'data_cadastro',
    'vendedor_responsavel',
  ];

  filters: ReviewFilterForm = this.emptyFilters();
  private appliedFilters: ReviewFilters = {};
  pendings: ReviewPending[] = [];
  selectedPending: ReviewPending | null = null;
  count = 0;
  currentPage = 1;
  hasNextPage = false;
  hasPreviousPage = false;
  isLoadingList = false;
  isLoadingDetail = false;
  isSubmittingDecision = false;
  errorMessage = '';
  detailErrorMessage = '';
  conflictMessage = '';
  feedback = '';
  decisionResult: '' | 'aprovada' | 'rejeitada' = '';
  justification = '';

  constructor() {
    this.importId = this.route.snapshot.paramMap.get('id') ?? '';
    this.executionId = this.route.snapshot.paramMap.get('executionId') ?? '';
    const requestedResultPage = Number(this.route.snapshot.queryParamMap?.get('resultadoPagina') ?? 1);
    this.resultPage = Number.isSafeInteger(requestedResultPage) && requestedResultPage > 0
      ? requestedResultPage
      : 1;

    const state = this.router.getCurrentNavigation()?.extras.state as ReviewNavigationState | undefined;
    this.feedback = state?.feedback ?? '';
    this.conflictMessage = state?.conflictMessage ?? '';

    if (!this.executionId) {
      this.errorMessage = 'Identificador da execução não informado.';
      return;
    }

    this.loadPendings();
    if (state?.focusPendingId) this.loadPendingDetail(state.focusPendingId);
  }

  ngOnDestroy(): void {
    this.listRequest?.unsubscribe();
    this.detailRequest?.unsubscribe();
  }

  get pages(): number {
    return Math.max(1, Math.ceil(this.count / this.pageSize));
  }

  get canLoadPreviousPage(): boolean {
    return this.hasPreviousPage && !this.isLoadingList;
  }

  get canLoadNextPage(): boolean {
    return this.hasNextPage && !this.isLoadingList;
  }

  hasProposal(pending: ReviewPending): boolean {
    return Object.keys(pending.valores_propostos).length > 0;
  }

  applyFilters(): void {
    this.appliedFilters = {
      situacao: this.filters.situacao || undefined,
      origem: this.filters.origem || undefined,
      campo: this.filters.campo || undefined,
    };
    this.currentPage = 1;
    this.loadPendings(1);
  }

  clearFilters(): void {
    this.filters = this.emptyFilters();
    this.appliedFilters = {};
    this.currentPage = 1;
    this.loadPendings(1);
  }

  nextPage(): void {
    if (this.canLoadNextPage) this.loadPendings(this.currentPage + 1);
  }

  previousPage(): void {
    if (this.canLoadPreviousPage) this.loadPendings(this.currentPage - 1);
  }

  openPending(pending: ReviewPending): void {
    this.loadPendingDetail(pending.id);
  }

  submitDecision(): void {
    const pending = this.selectedPending;
    const justification = this.justification.trim();
    if (
      !pending ||
      pending.situacao !== 'aberta' ||
      !this.decisionResult ||
      !justification ||
      justification.length > 2000 ||
      this.isSubmittingDecision
    ) {
      return;
    }

    this.isSubmittingDecision = true;
    this.errorMessage = '';
    this.detailErrorMessage = '';
    this.conflictMessage = '';
    this.feedback = '';
    this.cdr.markForCheck();

    this.reviewService
      .createDecision(pending.id, this.decisionResult, justification)
      .subscribe({
        next: (decision) => {
          this.isSubmittingDecision = false;
          this.feedback = this.decisionFeedback(decision);
          this.cdr.markForCheck();
          this.refreshAfterDecision(pending.id);
        },
        error: (error: unknown) => {
          this.isSubmittingDecision = false;
          if (error instanceof HttpErrorResponse && error.status === 409) {
            this.conflictMessage = this.getErrorMessage(
              error,
              'A pendência foi alterada por outra decisão. Confira o estado atualizado antes de continuar.',
            );
            this.cdr.markForCheck();
            this.refreshAfterDecision(pending.id);
            return;
          }
          this.errorMessage = this.getErrorMessage(error, 'Não foi possível registrar a decisão.');
          this.cdr.markForCheck();
        },
      });
  }

  statusLabel(value: string): string {
    const labels: Record<string, string> = {
      aberta: 'Aberta',
      aprovada: 'Aprovada',
      rejeitada: 'Rejeitada',
    };
    return labels[value] ?? value;
  }

  originLabel(value: string): string {
    const labels: Record<string, string> = { postal: 'Postal', usuario: 'Usuário' };
    return labels[value] ?? value;
  }

  dateLabel(value: string): string {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return 'Data inválida';
    return new Intl.DateTimeFormat('pt-BR', {
      dateStyle: 'short',
      timeStyle: 'medium',
      timeZone: 'America/Sao_Paulo',
    }).format(date);
  }

  displayValue(value: unknown): string {
    if (value === null) return '∅';
    if (value === undefined) return '—';
    if (value === '') return '(vazio)';
    return typeof value === 'string' ? value : JSON.stringify(value);
  }

  entries(value: Record<string, unknown>): [string, unknown][] {
    return Object.entries(value);
  }

  private loadPendings(page = this.currentPage, fallbackToPreviousOn404 = false): void {
    this.listRequest?.unsubscribe();
    this.currentPage = page;
    this.isLoadingList = true;
    this.errorMessage = '';
    this.cdr.markForCheck();
    this.listRequest = this.reviewService
      .getPendings(this.executionId, { ...this.appliedFilters, page })
      .subscribe({
        next: (response) => {
          this.pendings = response.results;
          this.count = response.count;
          this.hasNextPage = response.next !== null;
          this.hasPreviousPage = response.previous !== null;
          this.isLoadingList = false;
          this.cdr.markForCheck();
        },
        error: (error: unknown) => {
          if (
            fallbackToPreviousOn404 &&
            page > 1 &&
            error instanceof HttpErrorResponse &&
            error.status === 404
          ) {
            this.loadPendings(page - 1, true);
            return;
          }
          this.pendings = [];
          this.count = 0;
          this.hasNextPage = false;
          this.hasPreviousPage = false;
          this.isLoadingList = false;
          this.errorMessage = this.getErrorMessage(error, 'Não foi possível carregar as pendências.');
          this.cdr.markForCheck();
        },
      });
  }

  private loadPendingDetail(pendingId: string): void {
    this.detailRequest?.unsubscribe();
    if (this.selectedPending?.id !== pendingId) this.selectedPending = null;
    this.isLoadingDetail = true;
    this.detailErrorMessage = '';
    this.cdr.markForCheck();
    this.detailRequest = this.reviewService.getPending(pendingId).subscribe({
      next: (pending) => {
        this.selectedPending = pending;
        this.isLoadingDetail = false;
        this.decisionResult = '';
        this.justification = '';
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.isLoadingDetail = false;
        this.detailErrorMessage = this.getErrorMessage(error, 'Não foi possível carregar o detalhe da pendência.');
        this.cdr.markForCheck();
      },
    });
  }

  private refreshAfterDecision(pendingId: string): void {
    this.loadPendingDetail(pendingId);
    this.loadPendings(this.currentPage, true);
  }

  private decisionFeedback(decision: ReviewDecision): string {
    return `Decisão ${this.statusLabel(decision.resultado).toLowerCase()} registrada.`;
  }

  private getErrorMessage(error: unknown, fallback: string): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 400) {
        return this.responseMessage(error.error) || 'Os dados enviados foram recusados. Confira os campos e tente novamente.';
      }
      if (error.status === 403) return 'A sessão expirou ou a operação não está autorizada. Entre novamente.';
      if (error.status === 404) return 'A pendência, execução ou página não está disponível no seu escopo.';
      if (error.status === 409) return this.responseMessage(error.error) || 'A pendência mudou. Os dados foram atualizados.';
      if (error.status === 503) return 'O serviço de revisão está temporariamente indisponível. Tente mais tarde.';
      if (error.status === 0) return 'Não foi possível conectar ao servidor Django.';
      return this.responseMessage(error.error) || fallback;
    }
    return error instanceof Error && error.message ? error.message : fallback;
  }

  private responseMessage(body: unknown): string {
    if (!body || typeof body !== 'object') return '';
    const data = body as Record<string, unknown>;
    if (typeof data['detail'] === 'string') return data['detail'];
    return Object.values(data)
      .flatMap((value) => Array.isArray(value) ? value : [value])
      .filter((value): value is string => typeof value === 'string')
      .join(' ');
  }

  private emptyFilters(): ReviewFilterForm {
    return { situacao: '', origem: '', campo: '' };
  }
}
