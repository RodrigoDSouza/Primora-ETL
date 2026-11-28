import { ChangeDetectorRef } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { ImportService } from '../../core/services/import.service';
import { LoadService, LoadSummary } from '../../core/services/load.service';
import {
  ProcessingChange,
  ProcessingExecution,
  ProcessingResult,
  ProcessingService,
  ProcessingValidation,
} from '../../core/services/processing.service';
import {
  isReviewCorrectionEligible,
  ReviewPending,
  ReviewProposalField,
  ReviewService,
} from '../../core/services/review.service';

interface DisplayIssue {
  severity: string;
  title: string;
  message: string;
  code: string;
  validation: ProcessingValidation;
}

interface DisplayField {
  name: string;
  label: string;
  original: string;
  treated: string;
  changed: boolean;
  currentValue: unknown;
  issues: DisplayIssue[];
  missing: boolean;
}

interface DisplayChange {
  field: string;
  original: string;
  treated: string;
  rule: string;
  version: string;
}

interface DisplayRecord {
  line: number;
  clientId: string;
  status: string;
  statusClass: string;
  fields: DisplayField[];
  changes: DisplayChange[];
  hasAttention: boolean;
  attentionCount: number;
  reviewItems: ReviewPending[];
}

interface MetricItem {
  label: string;
  value: number;
}

@Component({
  selector: 'app-processing',
  imports: [RouterLink, FormsModule, DatePipe],
  templateUrl: './processing.html',
  styleUrl: './processing.scss',
})
export class Processing {
  readonly importId: string;
  executionId = '';
  private initialResultsPage = 1;

  fileName = 'Importação';

  execution: ProcessingExecution | null = null;
  loadSummary: LoadSummary | null = null;
  isLoadingLoadSummary = false;
  loadSummaryError = '';
  results: ProcessingResult[] = [];
  records: DisplayRecord[] = [];
  activeTab: 'todos' | 'revisao' = 'todos';
  expandedRecordLine: number | null = null;
  get requiredColumnCount(): number {
    return this.requiredFields.length;
  }


  resultCount = 0;
  currentPage = 1;
  hasNextPage = false;
  hasPreviousPage = false;

  isProcessing = false;
  isLoadingExecution = true;
  isLoadingResults = false;

  feedback = '';
  apiError = '';
  proposalValues: Record<number, string> = {};
  proposalSaving: Record<number, boolean> = {};
  proposalErrors: Record<number, string> = {};

  private readonly fieldLabels: Record<string, string> = {
    id_cliente: 'ID do cliente',
    razao_social: 'Razão social',
    cnpj: 'CNPJ',
    telefone: 'Telefone',
    email: 'E-mail',
    bairro_informado: 'Bairro informado',
    bairro_agrupamento: 'Bairro de agrupamento',
    cep: 'CEP',
    cidade: 'Cidade',
    uf: 'UF',
    data_cadastro: 'Data de cadastro',
    vendedor_responsavel: 'Vendedor responsável',
  };

  private readonly requiredFields = [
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
  private readonly route: ActivatedRoute,
  private readonly importService: ImportService,
  private readonly processingService: ProcessingService,
  private readonly reviewService: ReviewService,
  private readonly loadService: LoadService,
  private readonly router: Router,
  private readonly cdr: ChangeDetectorRef,
) {
  this.importId = this.route.snapshot.paramMap.get('id') ?? '';
  this.executionId = this.route.snapshot.paramMap.get('executionId') ?? '';
  const requestedPage = Number(this.route.snapshot.queryParamMap?.get('resultadoPagina') ?? 1);
  this.initialResultsPage = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;

  if (!this.importId) {
    this.apiError = 'Identificador da importação não informado.';
    this.cdr.markForCheck();
    return;
  }

  this.importService.getImportacao(this.importId).subscribe({
    next: (importacao) => {
      this.fileName = importacao.nome_original;
      this.cdr.markForCheck();
    },
    error: (error: unknown) => {
      this.apiError = this.getErrorMessage(
        error,
        'Não foi possível carregar os dados da importação.',
      );
      this.cdr.markForCheck();
    },
  });

  this.restoreExecution();
}

  toggleRecord(line: number): void {
    this.expandedRecordLine = this.expandedRecordLine === line ? null : line;
  }

  get alertRecordsOnCurrentPage(): number {
    return this.records.filter((record) => record.hasAttention).length;
  }

  get visibleRecords(): DisplayRecord[] {
    return this.activeTab === 'revisao'
      ? this.records.filter((record) => record.reviewItems.length > 0)
      : this.records;
  }

  get reviewRecordsCount(): number {
    return this.records.filter((record) => record.reviewItems.length > 0).length;
  }

  setActiveTab(tab: 'todos' | 'revisao'): void {
    this.activeTab = tab;
    this.expandedRecordLine = null;
  }

  get statusLabel(): string {
    const labels: Record<string, string> = {
      executando: 'Em execução',
      concluido: 'Concluído',
      concluido_com_alertas: 'Concluído com alertas',
      falhou: 'Falhou',
    };

    const status = this.execution?.status ?? '';

    return labels[status] ?? status;
  }

  get canReprocess(): boolean {
    return this.execution?.status === 'falhou';
  }

  get canCheckRetry(): boolean {
    return (
      this.execution?.status === 'falhou' &&
      !this.canReprocess
    );
  }

  get metrics(): MetricItem[] {
    const values = this.execution?.metricas;

    if (!values) {
      return [];
    }

    const definitions = [
      { key: 'recebidos', label: 'Registros recebidos' },
      { key: 'tratados', label: 'Registros tratados' },
      {
        key: 'registros_com_alertas',
        label: 'Registros com alertas',
      },
      {
        key: 'campos_normalizados',
        label: 'Campos normalizados',
      },
      { key: 'cnpj_validos', label: 'CNPJs válidos' },
      { key: 'cnpj_invalidos', label: 'CNPJs inválidos' },
      { key: 'cnpj_ausentes', label: 'CNPJs ausentes' },
      {
        key: 'ceps_com_problemas',
        label: 'CEPs com problemas',
      },
      {
        key: 'datas_inconsistentes',
        label: 'Datas inconsistentes',
      },
    ];

    return definitions.flatMap((definition) => {
      const value = values[definition.key];

      if (typeof value !== 'number') {
        return [];
      }

      return [{
        label: definition.label,
        value,
      }];
    });
  }

  get canLoadNextPage(): boolean {
    return this.hasNextPage && !this.isLoadingResults;
  }

  get canLoadPreviousPage(): boolean {
    return this.hasPreviousPage && !this.isLoadingResults;
  }

  reprocess(): void {
    if (!this.execution || !this.canReprocess || this.isProcessing) {
      return;
    }

    this.executeProcessing(this.execution.id);
  }

  checkRetryStatus(): void {
    if (!this.canCheckRetry || !this.executionId || this.isLoadingResults) {
      return;
    }

    this.loadResults(this.initialResultsPage, this.executionId);
  }

  refreshResults(): void {
    this.loadResults(this.currentPage);
  }

  nextPage(): void {
    if (this.canLoadNextPage) {
      this.loadResults(this.currentPage + 1);
    }
  }

  previousPage(): void {
    if (this.canLoadPreviousPage) {
      this.loadResults(this.currentPage - 1);
    }
  }

  canProposeCorrection(
    validation: ProcessingValidation,
    currentValue: unknown,
  ): boolean {
    return (
      !!this.execution &&
      ['concluido', 'concluido_com_alertas'].includes(this.execution.status) &&
      isReviewCorrectionEligible(validation, currentValue)
    );
  }

  setProposalValue(validationId: number, value: string): void {
    this.proposalValues[validationId] = value;
  }

  submitCorrection(
    validation: ProcessingValidation,
    currentValue: unknown,
    fieldValue: string,
  ): void {
    const validationId = validation.id;
    const value = fieldValue;
    const field = validation.campo as ReviewProposalField;

    if (
      !this.execution ||
      !this.canProposeCorrection(validation, currentValue) ||
      this.proposalSaving[validationId]
    ) {
      return;
    }
    if (!value.trim() || value.length > 10000) {
      this.proposalErrors[validationId] = 'Informe um valor textual de até 10000 caracteres.';
      this.cdr.markForCheck();
      return;
    }

    this.proposalSaving[validationId] = true;
    this.proposalErrors[validationId] = '';
    this.cdr.markForCheck();

    this.reviewService
      .createProposal(validationId, validation.codigo_regra, field, value)
      .subscribe({
        next: (pending) => {
          this.proposalSaving[validationId] = false;
          this.cdr.markForCheck();
          void this.router.navigate(
            [
              '/importacoes',
              this.importId,
              'tratamento',
              'execucoes',
              this.execution?.id,
              'revisao',
            ],
            {
              queryParams: { resultadoPagina: this.currentPage },
              state: { focusPendingId: pending.id, feedback: 'Proposta registrada.' },
            },
          );
        },
        error: (error: unknown) => {
          this.proposalSaving[validationId] = false;
          if (error instanceof HttpErrorResponse && error.status === 409) {
            const conflictMessage = this.getErrorMessage(
              error,
              'A evidência já possui uma proposta diferente. Revise a pendência antes de continuar.',
            );
            this.proposalErrors[validationId] = conflictMessage;
            this.cdr.markForCheck();
            this.reviewService
              .findPendingByValidation(this.execution!.id, validationId, validation.campo)
              .subscribe({
                next: (pending) => {
                  if (pending) {
                    void this.router.navigate(
                      [
                        '/importacoes',
                        this.importId,
                        'tratamento',
                        'execucoes',
                        this.execution?.id,
                        'revisao',
                      ],
                      {
                        queryParams: { resultadoPagina: this.currentPage },
                        state: { focusPendingId: pending.id, conflictMessage },
                      },
                    );
                  } else {
                    this.cdr.markForCheck();
                  }
                },
                error: (lookupError: unknown) => {
                  this.proposalErrors[validationId] =
                    `${conflictMessage} Não foi possível atualizar a lista de pendências: ${this.getErrorMessage(lookupError, 'erro de consulta')}`;
                  this.cdr.markForCheck();
                },
              });
            return;
          }
          this.proposalErrors[validationId] = this.getErrorMessage(
            error,
            'Não foi possível registrar a proposta.',
          );
          this.cdr.markForCheck();
        },
      });
  }

  private executeProcessing(previousExecutionId: string): void {
  if (this.isProcessing) return;
  this.isProcessing = true;
  this.apiError = '';
  this.feedback = '';

  this.cdr.markForCheck();

  const request$ = this.processingService.reprocess(this.importId, previousExecutionId);

  request$.subscribe({
    next: (execution) => {
      this.isProcessing = false;
      this.execution = execution;
      this.executionId = execution.id;

      this.feedback = this.getExecutionFeedback(execution.status);

      this.cdr.markForCheck();

      this.navigateToExecution(execution.id);
      this.loadResults(1, execution.id);
    },

    error: (error: unknown) => {
      this.isProcessing = false;

      const body =
        error instanceof HttpErrorResponse
          ? error.error
          : null;

      if (this.isExecutionPayload(body)) {
        this.execution = body;
        this.executionId = body.id;

        this.apiError =
          body.erro?.mensagem ??
          'O servidor não conseguiu concluir o processamento.';

        this.cdr.markForCheck();

        this.navigateToExecution(body.id);
        this.loadResults(1, body.id);
        return;
      }

      this.apiError = this.getErrorMessage(
        error,
        'Não foi possível iniciar o tratamento.',
      );

      this.cdr.markForCheck();
    },
  });
}

  private restoreExecution(): void {
  if (this.executionId) {
    this.loadResults(1, this.executionId);
    return;
  }
  this.findExistingExecution(1);
}

  private findExistingExecution(page: number): void {
  this.processingService.findLatestTreatment(this.importId, page).subscribe({
    next: (response) => {
      if (response) {
        this.executionId = response.id;
        this.navigateToExecution(response.id);
        this.loadResults(1, response.id);
        return;
      }
      this.isLoadingExecution = false;
      this.feedback = 'Ainda não existe uma execução de tratamento para esta importação. Inicie-a no resumo da importação.';
      this.cdr.markForCheck();
    },
    error: (error: unknown) => {
      this.isLoadingExecution = false;
      this.apiError = this.getErrorMessage(error, 'Não foi possível recuperar a execução desta importação.');
      this.cdr.markForCheck();
    },
  });
}

  private navigateToExecution(executionId: string): void {
  void this.router.navigate([
    '/importacoes', this.importId, 'tratamento', 'execucoes', executionId,
  ]);
}

  private loadResults(page: number, executionId = this.executionId || this.execution?.id || ''): void {
  if (!executionId) {
    return;
  }

  this.executionId = executionId;
  this.isLoadingExecution = true;
  this.isLoadingResults = true;
  this.apiError = '';

  this.cdr.markForCheck();

  this.processingService
    .getResults(executionId, page)
    .subscribe({
      next: (response) => {
        if (
          response.execucao.id !== executionId ||
          response.execucao.arquivo_id !== this.importId ||
          response.execucao.tipo !== 'tratamento'
        ) {
          this.isLoadingExecution = false;
          this.isLoadingResults = false;
          this.apiError = 'A execução retornada não corresponde a esta importação.';
          this.cdr.markForCheck();
          return;
        }
        this.execution = response.execucao;
        this.loadExecutionSummary(executionId);
        this.results = response.results;
        this.resultCount = response.count;
        this.currentPage = page;

        this.hasNextPage = response.next !== null;
        this.hasPreviousPage = response.previous !== null;

        this.records = response.results.map((record) =>
          this.mapRecord(record),
        );

        this.isLoadingResults = false;
        this.isLoadingExecution = false;

        this.cdr.markForCheck();
      },

      error: (error: unknown) => {
        this.isLoadingResults = false;
        this.isLoadingExecution = false;

        this.apiError = this.getErrorMessage(
          error,
          'A execução foi localizada, mas não foi possível carregar os resultados.',
        );

        this.cdr.markForCheck();
      },
    });
}


  private loadExecutionSummary(executionId: string): void {
    if (!executionId) return;

    this.isLoadingLoadSummary = true;
    this.loadSummaryError = '';
    this.cdr.markForCheck();

    this.loadService.getSummary(executionId).subscribe({
      next: (summary) => {
        if (summary.execucao_id !== executionId) {
          this.loadSummary = null;
          this.loadSummaryError =
            'O resumo retornado não corresponde à execução atual.';
        } else {
          this.loadSummary = summary;
        }

        this.isLoadingLoadSummary = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.loadSummary = null;
        this.isLoadingLoadSummary = false;
        this.loadSummaryError = this.getErrorMessage(
          error,
          'Não foi possível carregar o resumo da carga.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  private mapRecord(record: ProcessingResult): DisplayRecord {
    const treated = record.tratado;
    const validations = treated?.validacoes ?? [];
    const changes = treated?.alteracoes ?? [];

    const fieldNames = [...this.requiredFields];

    if (
      treated &&
      treated['bairro_agrupamento'] !== undefined
    ) {
      fieldNames.push('bairro_agrupamento');
    }

    const fields = fieldNames.map((name) => {
      const fieldValidations = validations.filter(
        (validation) => validation.campo === name,
      );

      return {
        name,
        label: this.fieldLabels[name] ?? name,
        original: this.formatValue(
          record.dados_originais[name],
        ),
        treated: treated
          ? this.formatValue(treated[name])
          : '—',
        changed: changes.some(
          (change) => change.campo === name,
        ),
        currentValue: treated?.[name],
        issues: fieldValidations.map((validation) =>
          this.mapValidation(validation),
        ),
        missing: !!treated &&
          this.requiredFields.includes(name) &&
          this.isMissingRequiredValue(treated[name]),
      };
    });

    const hasErrors = validations.some((validation) =>
      ['erro', 'error', 'critico'].includes(
        validation.severidade.toLowerCase(),
      ),
    );

    const hasAttention = validations.some((validation) =>
      ['erro', 'error', 'critico', 'alerta', 'warning'].includes(
        validation.severidade.toLowerCase(),
      ),
    ) || fields.some((field) => field.missing);

    const attentionCount = fields.reduce(
      (total, field) => total + (field.missing ? 1 : 0) +
        field.issues.filter((issue) =>
          ['erro', 'error', 'critico', 'alerta', 'warning'].includes(issue.severity),
        ).length,
      0,
    );

    const statusClass = hasErrors
      ? 'tag-error'
      : hasAttention
        ? 'tag-warning'
        : '';

    return {
      line: record.numero_linha,
      clientId: this.formatValue(
        record.dados_originais['id_cliente'],
      ),
      status:
        treated?.status_qualidade ??
        (treated ? 'Tratado' : record.status_leitura),
      statusClass,
      fields,
      changes: changes.map((change) =>
        this.mapChange(change),
      ),
      hasAttention,
      attentionCount,
      reviewItems: treated?.pendencias_revisao ?? [],
    };
  }



  private mapValidation(
    validation: ProcessingValidation,
  ): DisplayIssue {
    const severity = validation.severidade.toLowerCase();

    const titles: Record<string, string> = {
      erro: 'Erro de qualidade',
      alerta: 'Alerta',
      info: 'Informação',
    };

    return {
      severity,
      title: titles[severity] ?? validation.severidade,
      message: validation.mensagem,
      code: validation.codigo_regra,
      validation,
    };
  }

  private mapChange(change: ProcessingChange): DisplayChange {
    return {
      field: change.campo,
      original: this.formatValue(change.valor_original),
      treated: this.formatValue(change.valor_tratado),
      rule: change.codigo_regra,
      version: change.versao_regra,
    };
  }

  private isMissingRequiredValue(value: unknown): boolean {
    return value === null ||
      value === undefined ||
      (typeof value === 'string' && value.trim().length === 0);
  }

  private formatValue(value: unknown): string {
    if (value === null) {
      return '∅';
    }

    if (value === undefined) {
      return '—';
    }

    if (value === '') {
      return '(vazio)';
    }

    return String(value);
  }

  private getExecutionFeedback(status: string): string {
    const messages: Record<string, string> = {
      executando:
        'A execução está em andamento. Atualize os resultados para consultar o estado mais recente.',
      concluido:
        'Tratamento concluído com sucesso.',
      concluido_com_alertas:
        'Tratamento concluído. Existem alertas para revisar nos resultados.',
      falhou:
        'O processamento falhou. Consulte a mensagem retornada pelo servidor.',
    };

    return messages[status] ?? 'Resposta do processamento recebida.';
  }

  private isExecutionPayload(
    value: unknown,
  ): value is ProcessingExecution {
    if (!value || typeof value !== 'object') {
      return false;
    }

    const data = value as Record<string, unknown>;

    return (
      typeof data['id'] === 'string' &&
      typeof data['status'] === 'string'
    );
  }

  private getErrorMessage(
    error: unknown,
    fallback: string,
  ): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) {
        return 'Não foi possível conectar ao Django. Verifique se o servidor está em execução.';
      }

      if (error.status === 403) {
        return 'A sessão expirou ou a operação não está autorizada. Entre novamente e tente consultar a pendência.';
      }

      if (error.status === 404) {
        return 'A validação ou a execução não está disponível no seu escopo.';
      }

      if (error.status === 503) {
        return 'O serviço de revisão está temporariamente indisponível. Tente novamente mais tarde.';
      }

      const body = error.error;

      if (body && typeof body === 'object') {
        const data = body as Record<string, unknown>;
        const nestedError = data['erro'];

        if (
          nestedError &&
          typeof nestedError === 'object'
        ) {
          const message = (
            nestedError as Record<string, unknown>
          )['mensagem'];

          if (typeof message === 'string') {
            return message;
          }
        }

        for (const key of ['detail', 'mensagem', 'message']) {
          if (typeof data[key] === 'string') {
            return data[key] as string;
          }
        }

        const messages = Object.values(data)
          .flatMap((value) =>
            Array.isArray(value) ? value : [value],
          )
          .filter(
            (value): value is string =>
              typeof value === 'string',
          );

        if (messages.length > 0) {
          return messages.join(' ');
        }
      }
    }

    return fallback;
  }
}
