
import { ChangeDetectorRef, Component } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

import {
  ImportService,
  ImportacaoDetalhe,
  ImportacaoPrevia,
} from '../../core/services/import.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';
import {
  ProcessingExecution,
  ProcessingService,
} from '../../core/services/processing.service';

@Component({
  selector: 'app-import-detail',
  imports: [RouterLink, FormsModule, DatePipe],
  templateUrl: './detail.html',
})
export class ImportDetail {
  readonly importId: string;

  importacao: ImportacaoDetalhe | null = null;
  previa: ImportacaoPrevia | null = null;

  selectedSheet = '';
  alertFilter: 'all' | 'alerts' = 'all';
  readonly temporaryPageSize = 5;
  temporaryPage = 1;
  expandedTemporaryLines = new Set<number>();

  isLoading = true;
  isValidating = false;
  isConfirming = false;
  isStartingTreatment = false;
  isLinkingTemporaryImport = false;
  private resumeTemporaryLoadAfterLogin = false;
  isRedirectingToLoad = false;
  confirmationUncertain = false;
  treatmentStartFailed = false;
  importExecutionId: string | null = null;

  feedback = '';
  apiError = '';

  constructor(
    private readonly route: ActivatedRoute,
    private readonly router: Router,
    private readonly importService: ImportService,
    private readonly processingService: ProcessingService,
    private readonly pendingUpload: PendingUploadService,
    private readonly authService: AuthService,
    private readonly cdr: ChangeDetectorRef,
  ) {
    this.importId = this.route.snapshot.paramMap.get('id') ?? '';
    this.resumeTemporaryLoadAfterLogin = this.route.snapshot.queryParamMap.get('continuarCarga') === '1';
    this.isRedirectingToLoad = this.resumeTemporaryLoadAfterLogin;

    if (!this.importId) {
      this.apiError = 'Identificador da importação não informado.';
      this.isLoading = false;
    } else if (this.temporarySession) {
      this.loadData(this.resumeTemporaryLoadAfterLogin ? () => this.resumeAfterLogin() : undefined);
    } else {
      // A rota de detalhes existe apenas durante a sessão temporária de validação.
      // Importações já vinculadas devem ser acessadas pela tela de Carga, não por este resumo legado.
      this.authService.checkSession().subscribe({
        next: (authenticated) => {
          if (authenticated) {
            void this.router.navigate(['/importacoes/nova'], {
              queryParams: { aviso: 'importacao-ja-enviada' },
            });
            return;
          }
          this.loadData(this.resumeTemporaryLoadAfterLogin ? () => this.resumeAfterLogin() : undefined);
        },
        error: () => this.loadData(this.resumeTemporaryLoadAfterLogin ? () => this.resumeAfterLogin() : undefined),
      });
    }
  }

  get temporarySession() {
    return this.pendingUpload.getTemporaryImport(this.importId);
  }

  get isTemporaryImport(): boolean {
    return this.temporarySession !== null;
  }

  get temporarySampleAlertCount(): number {
    return this.previa?.validacao?.alertas_por_linha.length ?? 0;
  }

  get visibleTemporaryRecords(): Array<{
    numeroLinha: number;
    registro: Record<string, string | number | boolean | null>;
    alertas: Array<{ campo: string; mensagem: string; tipo: 'alerta' | 'erro'; codigo: string }>;
  }> {
    const records = this.previa?.registros ?? [];
    const alertsByLine = new Map(
      (this.previa?.validacao?.alertas_por_linha ?? []).map((item) => [
        item.numero_linha,
        item.alertas,
      ]),
    );
    return records
      .map((registro, index) => ({
        numeroLinha: index + 1,
        registro,
        alertas: alertsByLine.get(index + 1) ?? [],
      }))
      .filter((item) => this.alertFilter === 'all' || item.alertas.length > 0);
  }

  get temporaryTotalPages(): number {
    return Math.max(1, Math.ceil(this.visibleTemporaryRecords.length / this.temporaryPageSize));
  }

  get paginatedTemporaryRecords(): typeof this.visibleTemporaryRecords {
    const start = (this.temporaryPage - 1) * this.temporaryPageSize;
    return this.visibleTemporaryRecords.slice(start, start + this.temporaryPageSize);
  }

  get temporaryPageStart(): number {
    return this.visibleTemporaryRecords.length === 0
      ? 0
      : (this.temporaryPage - 1) * this.temporaryPageSize + 1;
  }

  get temporaryPageEnd(): number {
    return Math.min(
      this.temporaryPage * this.temporaryPageSize,
      this.visibleTemporaryRecords.length,
    );
  }

  setTemporaryAlertFilter(filter: 'all' | 'alerts'): void {
    this.alertFilter = filter;
    this.temporaryPage = 1;
    this.expandedTemporaryLines.clear();
  }

  toggleTemporaryRecord(numeroLinha: number): void {
    const expanded = new Set(this.expandedTemporaryLines);
    if (expanded.has(numeroLinha)) {
      expanded.delete(numeroLinha);
    } else {
      expanded.add(numeroLinha);
    }
    this.expandedTemporaryLines = expanded;
  }

  changeTemporaryPage(page: number): void {
    if (page < 1 || page > this.temporaryTotalPages) return;
    this.temporaryPage = page;
    this.expandedTemporaryLines.clear();
  }

  hasTemporaryAlert(item: { alertas: Array<{ campo: string }> }, column: string): boolean {
    return item.alertas.some((alerta) => alerta.campo === column);
  }

  get fileFormat(): string {
    return this.importacao?.formato?.toUpperCase() ?? '—';
  }

  get statusLabel(): string {
    const labels: Record<string, string> = {
      pendente: 'Pré-validação pendente',
      valido: 'Estrutura válida',
      invalido: 'Estrutura inválida',
      importado: 'Importação concluída',
    };

    const status = this.importacao?.status_validacao ?? '';

    return labels[status] ?? status;
  }

  get canPrevalidate(): boolean {
    const status = this.importacao?.status_validacao;

    return status === 'pendente' || status === 'invalido';
  }

  get canConfirm(): boolean {
    return this.importacao?.status_validacao === 'valido';
  }

  get isImported(): boolean {
    return this.importacao?.status_validacao === 'importado';
  }

  loadData(afterLoad?: () => void): void {
    this.isLoading = true;
    this.apiError = '';
    this.previa = null;
    this.cdr.markForCheck();

    const temporary = this.temporarySession;
    if (temporary) {
      this.importacao = {
        id: temporary.id,
        nome_original: temporary.nome_original,
        formato: temporary.formato,
        status_validacao: temporary.status_validacao,
        enviado_em: '',
        responsavel: null,
        total_linhas: temporary.total_linhas,
        abas: temporary.abas,
        aba_selecionada: temporary.aba_selecionada,
        mensagem_validacao: temporary.mensagem_validacao,
      };
      this.selectedSheet = temporary.aba_selecionada;
      if (temporary.status_validacao !== 'valido') {
        this.isLoading = false;
        this.cdr.markForCheck();
        afterLoad?.();
        return;
      }
      this.importService.getPreviaTemporaria(this.importId, temporary.accessToken).subscribe({
        next: (previa) => {
          this.previa = previa;
          this.temporaryPage = 1;
          this.expandedTemporaryLines.clear();
          this.isLoading = false;
          this.cdr.markForCheck();
          afterLoad?.();
        },
        error: (error: unknown) => {
          this.isLoading = false;
          this.apiError = this.getErrorMessage(
            error,
            'Não foi possível consultar a prévia temporária desta importação.',
          );
          this.cdr.markForCheck();
          afterLoad?.();
        },
      });
      return;
    }

    // Fluxo autenticado legado: carrega os detalhes da importação.
    this.importService.getImportacao(this.importId).subscribe({
      next: (importacao) => {
        this.importacao = importacao;

        this.selectedSheet =
          importacao.aba_selecionada || this.selectedSheet;

        this.isLoading = false;

        // Atualiza a tela assim que os detalhes chegarem.
        this.cdr.markForCheck();

        // Depois, carrega a prévia separadamente.
        this.importService.getPrevia(this.importId).subscribe({
          next: (previa) => {
            this.previa = previa;
            this.cdr.markForCheck();
            afterLoad?.();
          },
          error: (error: unknown) => {
            this.apiError = this.getErrorMessage(
              error,
              'Os detalhes foram carregados, mas não foi possível consultar a prévia dos registros.',
            );

            this.cdr.markForCheck();
            afterLoad?.();
          },
        });
      },
      error: (error: unknown) => {
        this.isLoading = false;

        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível carregar os dados desta importação.',
        );

        this.cdr.markForCheck();
        afterLoad?.();
      },
    });
  }

  prevalidar(): void {
    if (!this.selectedSheet.trim()) {
      this.apiError = 'Selecione uma aba da planilha antes de validar.';
      this.cdr.markForCheck();
      return;
    }

    this.isValidating = true;
    this.apiError = '';
    this.feedback = '';

    this.cdr.markForCheck();

    const temporary = this.temporarySession;
    const request = temporary
      ? this.importService.prevalidarTemporaria(
          this.importId,
          this.selectedSheet.trim(),
          temporary.accessToken,
        )
      : this.importService.prevalidar(this.importId, this.selectedSheet.trim());

    request.subscribe({
        next: (response) => {
          this.isValidating = false;

          this.feedback =
            `Pré-validação concluída. Estado retornado: ${response.status_validacao}.`;
          if (temporary) {
            this.pendingUpload.saveTemporaryImport({
              ...temporary,
              status_validacao: response.status_validacao,
              mensagem_validacao: response.mensagem_validacao,
              colunas: response.colunas,
              total_linhas: response.total_linhas,
              abas: response.abas,
              aba_selecionada: response.aba_selecionada,
            });
          }

          this.cdr.markForCheck();

          // Recarrega o estado real salvo no Django.
          this.loadData();
        },
        error: (error: unknown) => {
          this.isValidating = false;

          this.apiError = this.getErrorMessage(
            error,
            'Não foi possível validar a aba selecionada.',
          );

          this.cdr.markForCheck();
        },
      });
  }

  continueToLoad(): void {
    if (!this.isTemporaryImport || this.isLinkingTemporaryImport) return;
    const session = this.temporarySession;
    if (!session?.accessToken) {
      this.isRedirectingToLoad = false;
      this.apiError = 'A credencial temporária não está mais disponível. Para continuar, será necessário enviar o arquivo novamente.';
      this.cdr.markForCheck();
      return;
    }

    this.isLinkingTemporaryImport = true;
    this.isRedirectingToLoad = true;
    this.apiError = '';
    this.feedback = '';
    this.cdr.markForCheck();

    this.authService.checkSession().subscribe({
      next: (authenticated) => {
        if (!authenticated) {
          this.isLinkingTemporaryImport = false;
          this.isRedirectingToLoad = false;
          const returnUrl = this.router.createUrlTree(
            ['/importacoes', this.importId],
            { queryParams: { continuarCarga: '1' } },
          ).toString();
          void this.router.navigate(['/entrar'], { queryParams: { returnUrl } });
          return;
        }
        this.linkTemporaryImport(session.accessToken);
      },
      error: (error: unknown) => {
        this.isLinkingTemporaryImport = false;
        this.isRedirectingToLoad = false;
        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível confirmar sua sessão. Tente novamente.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  private resumeAfterLogin(): void {
    if (!this.resumeTemporaryLoadAfterLogin) return;
    this.resumeTemporaryLoadAfterLogin = false;
    this.continueToLoad();
  }

  private linkTemporaryImport(accessToken: string): void {
    const temporary = this.temporarySession;
    this.importService.vincularTemporaria(this.importId, accessToken).subscribe({
      next: () => {
        if (temporary) {
          this.importacao = {
            id: temporary.id,
            nome_original: temporary.nome_original,
            formato: temporary.formato,
            status_validacao: 'valido',
            enviado_em: '',
            responsavel: null,
            total_linhas: temporary.total_linhas,
            abas: temporary.abas,
            aba_selecionada: temporary.aba_selecionada,
            mensagem_validacao: temporary.mensagem_validacao,
          };
        }
        this.pendingUpload.clearTemporaryImport();
        this.isLinkingTemporaryImport = false;
        this.feedback = 'Arquivo vinculado à sua conta. Confirmando os dados brutos e iniciando a carga...';
        this.cdr.markForCheck();
        this.confirmImportAndStartTreatment();
      },
      error: (error: unknown) => {
        this.isLinkingTemporaryImport = false;
        this.isRedirectingToLoad = false;
        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível vincular a importação à sua conta.',
        );
        this.cdr.markForCheck();
      },
    });
  }

  confirmImportAndStartTreatment(): void {
    if (!this.canConfirm || this.isConfirming) return;
    this.isConfirming = true;
    this.confirmationUncertain = false;
    this.apiError = '';
    this.feedback = '';

    this.cdr.markForCheck();

    this.isLinkingTemporaryImport = false;
    this.importService.confirmar(this.importId).subscribe({
      next: (confirmation) => {
        this.isConfirming = false;
        this.importExecutionId = confirmation.execucao_id;
        if (this.importacao) {
          this.importacao = { ...this.importacao, status_validacao: 'importado' };
        }
        this.feedback = 'Importação confirmada. Iniciando o tratamento ETL.';
        this.cdr.markForCheck();
        this.startTreatment();
      },
      error: (error: unknown) => {
        this.isConfirming = false;
        this.confirmationUncertain = true;
        this.apiError = `${this.getErrorMessage(error, 'Não foi possível confirmar a importação.')} Verificando o estado salvo no servidor.`;
        this.cdr.markForCheck();
        this.verifyConfirmationState();
      },
    });
  }

  verifyConfirmationState(): void {
    if (this.isLoading || this.isConfirming) return;
    this.isLoading = true;
    this.apiError = '';
    this.cdr.markForCheck();

    this.importService.getImportacao(this.importId).subscribe({
      next: (importacao) => {
        this.importacao = importacao;
        this.isLoading = false;
        this.confirmationUncertain = false;
        if (importacao.status_validacao === 'importado') {
          this.feedback = 'A importação já foi confirmada. Os dados brutos permanecem preservados.';
          this.startTreatment();
        } else {
          this.apiError = 'O servidor informa que a importação ainda não foi confirmada. Você pode tentar confirmar novamente.';
        }
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.isLoading = false;
        this.confirmationUncertain = true;
        this.apiError = `Não foi possível verificar o estado da confirmação: ${this.getErrorMessage(error, 'falha ao consultar a importação.')}`;
        this.cdr.markForCheck();
      },
    });
  }

  startTreatment(): void {
    if (!this.isImported || this.isStartingTreatment) return;
    this.isStartingTreatment = true;
    this.treatmentStartFailed = false;
    this.apiError = '';
    this.feedback = '';
    this.cdr.markForCheck();

    this.recoverLatestTreatmentOrStart();
  }

  private recoverLatestTreatmentOrStart(): void {
    this.processingService.findLatestTreatment(this.importId).subscribe({
      next: (existing) => {
        if (existing) {
          this.openTreatmentId(existing.id);
          return;
        }
        this.requestTreatment();
      },
      error: (error: unknown) => {
        this.isStartingTreatment = false;
        this.treatmentStartFailed = true;
        this.apiError = this.getErrorMessage(error, 'Não foi possível consultar tratamentos existentes. Nenhum novo tratamento foi iniciado.');
        this.cdr.markForCheck();
      },
    });
  }

  private requestTreatment(): void {
    this.processingService.process(this.importId).subscribe({
      next: (execution) => this.openTreatment(execution),
      error: (error: unknown) => {
        const execution = error instanceof HttpErrorResponse
          ? this.executionFromError(error.error)
          : null;
        if (execution) {
          this.openTreatment(execution);
          return;
        }
        this.recoverAfterTreatmentFailure(error);
      },
    });
  }

  private recoverAfterTreatmentFailure(error: unknown): void {
    this.apiError = `${this.getErrorMessage(error, 'Não foi possível iniciar o tratamento.')} Consultando se o servidor chegou a criar uma execução.`;
    this.cdr.markForCheck();
    this.processingService.findLatestTreatment(this.importId).subscribe({
      next: (execution) => {
        if (execution) {
          this.openTreatmentId(execution.id);
          return;
        }
        this.isStartingTreatment = false;
        this.treatmentStartFailed = true;
        this.apiError = this.getErrorMessage(error, 'Não foi possível iniciar o tratamento.');
        this.feedback = 'A importação já está confirmada. Ao tentar novamente, o sistema consultará execuções existentes antes de qualquer novo pedido.';
        this.cdr.markForCheck();
      },
      error: (lookupError: unknown) => {
        this.isStartingTreatment = false;
        this.treatmentStartFailed = true;
        this.apiError = `${this.getErrorMessage(error, 'Não foi possível iniciar o tratamento.')} Não foi possível confirmar se uma execução foi criada: ${this.getErrorMessage(lookupError, 'consulta indisponível.')}`;
        this.feedback = 'A importação permanece confirmada. Consulte novamente as execuções antes de tentar iniciar o tratamento.';
        this.cdr.markForCheck();
      },
    });
  }

  private openTreatment(execution: ProcessingExecution): void {
    if (
      execution.arquivo_id !== this.importId ||
      execution.tipo !== 'tratamento' ||
      (this.importExecutionId !== null &&
        execution.execucao_origem_id !== this.importExecutionId)
    ) {
      this.isStartingTreatment = false;
      this.apiError = 'O servidor retornou uma execução que não corresponde a esta importação.';
      this.cdr.markForCheck();
      return;
    }
    this.openTreatmentId(execution.id);
  }

  private openTreatmentId(executionId: string): void {
    this.cdr.markForCheck();
    void this.router.navigate([
      '/importacoes', this.importId, 'tratamento', 'execucoes', executionId,
    ]).then((navigated) => {
      if (!navigated) {
        this.isStartingTreatment = false;
        this.cdr.markForCheck();
      }
    });
  }

  private executionFromError(value: unknown): ProcessingExecution | null {
    if (!value || typeof value !== 'object') return null;
    const candidate = value as Partial<ProcessingExecution>;
    return typeof candidate.id === 'string' &&
      typeof candidate.arquivo_id === 'string' &&
      candidate.arquivo_id === this.importId &&
      candidate.tipo === 'tratamento' &&
      typeof candidate.status === 'string'
      ? candidate as ProcessingExecution
      : null;
  }

  private getErrorMessage(
    error: unknown,
    fallback: string,
  ): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) {
        return 'Não foi possível conectar ao Django. Verifique se o servidor está em execução.';
      }

      const body = error.error;

      if (body && typeof body === 'object') {
        const data = body as Record<string, unknown>;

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
