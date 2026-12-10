import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectorRef, Component, OnDestroy, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import {
  AuditEvent,
  AuditExecution,
  AuditFilters,
  AuditService,
} from '../../core/services/audit.service';

interface AuditFilterForm {
  inicio: string;
  fim: string;
  usuario: string;
  operacao: string;
  arquivo: string;
  execucao: string;
  cliente: string;
  resultado: string;
}

@Component({
  selector: 'app-audit-history',
  imports: [FormsModule, RouterLink],
  templateUrl: './history.html',
})
export class AuditHistory implements OnDestroy {
  private readonly auditService = inject(AuditService);
  private readonly cdr = inject(ChangeDetectorRef);
  private eventsRequest?: Subscription;
  private executionsRequest?: Subscription;
  private detailRequest?: Subscription;
  readonly pageSize = 25;

  readonly operations = [
    { value: 'arquivo_recebido', label: 'Arquivo recebido' },
    { value: 'importacao_confirmada', label: 'Importação confirmada' },
    { value: 'tratamento_iniciado', label: 'Tratamento iniciado' },
    { value: 'tratamento_concluido', label: 'Tratamento concluído' },
    { value: 'reprocessamento_solicitado', label: 'Reprocessamento solicitado' },
    { value: 'execucao_falhou', label: 'Execução falhou' },
    { value: 'consulta_cep_solicitada', label: 'Consulta de CEP solicitada' },
    { value: 'enriquecimento_cep_concluido', label: 'Enriquecimento de CEP concluído' },
    { value: 'correcao_aprovada', label: 'Correção aprovada' },
    { value: 'correcao_rejeitada', label: 'Correção rejeitada' },
    { value: 'analise_ia_solicitada', label: 'Análise por IA solicitada' },
    { value: 'sugestao_ia_registrada', label: 'Sugestão de IA registrada' },
    { value: 'registro_inserido', label: 'Registro inserido' },
    { value: 'valor_alterado', label: 'Valor alterado' },
    { value: 'exclusao_logica', label: 'Exclusão lógica' },
    { value: 'exportacao_gerada', label: 'Exportação Gold gerada' },
  ];

  readonly results = [
    { value: 'solicitado', label: 'Solicitado' },
    { value: 'iniciado', label: 'Iniciado' },
    { value: 'sucesso', label: 'Sucesso' },
    { value: 'com_alertas', label: 'Com alertas' },
    { value: 'falha', label: 'Falha' },
  ];

  filters = this.emptyFilters();
  private appliedFilters: AuditFilters = {};
  events: AuditEvent[] = [];
  executions: AuditExecution[] = [];
  eventCount = 0;
  executionCount = 0;
  eventPage = 1;
  executionPage = 1;
  selectedEvent: AuditEvent | null = null;
  filtersValid = true;
  filterMessage = '';
  eventsErrorMessage = '';
  executionsErrorMessage = '';
  detailErrorMessage = '';
  loadingEvents = false;
  loadingExecutions = false;
  loadingDetail = false;

  constructor() {
    this.loadHistory();
  }

  ngOnDestroy(): void {
    this.eventsRequest?.unsubscribe();
    this.executionsRequest?.unsubscribe();
    this.detailRequest?.unsubscribe();
  }

  get eventPages(): number {
    return Math.max(1, Math.ceil(this.eventCount / this.pageSize));
  }

  get executionPages(): number {
    return Math.max(1, Math.ceil(this.executionCount / this.pageSize));
  }

  applyFilters(): void {
    const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    const invalidUuid = [this.filters.arquivo, this.filters.execucao].some(
      (value) => !!value.trim() && !uuidPattern.test(value.trim()),
    );
    const user = this.filters.usuario.trim();
    const invalidUser = !!user && (!/^[0-9]+$/.test(user) || Number(user) < 1);

    if (this.filters.inicio && this.filters.fim && this.filters.inicio > this.filters.fim) {
      this.setFilterError('A data inicial deve ser anterior ou igual à data final.');
      return;
    }
    if (invalidUuid) {
      this.setFilterError('Informe um UUID válido para o arquivo e/ou para a execução.');
      return;
    }
    if (invalidUser) {
      this.setFilterError('Informe o ID numérico do usuário registrado no evento.');
      return;
    }

    this.filtersValid = true;
    this.filterMessage = '';
    this.appliedFilters = this.toApiFilters(this.filters);
    this.eventPage = 1;
    this.executionPage = 1;
    this.loadHistory();
  }

  clearFilters(): void {
    this.filters = this.emptyFilters();
    this.appliedFilters = {};
    this.filtersValid = true;
    this.filterMessage = '';
    this.eventPage = 1;
    this.executionPage = 1;
    this.loadHistory();
  }

  changeEventPage(direction: -1 | 1): void {
    const page = this.eventPage + direction;
    if (page < 1 || page > this.eventPages) return;
    this.eventPage = page;
    this.loadEvents();
  }

  changeExecutionPage(direction: -1 | 1): void {
    const page = this.executionPage + direction;
    if (page < 1 || page > this.executionPages) return;
    this.executionPage = page;
    this.loadExecutions();
  }

  openEvent(event: AuditEvent): void {
    this.detailRequest?.unsubscribe();
    this.selectedEvent = event;
    this.loadingDetail = true;
    this.detailErrorMessage = '';
    this.cdr.markForCheck();
    this.detailRequest = this.auditService.getEvent(event.id).subscribe({
      next: (detail) => {
        this.selectedEvent = detail;
        this.loadingDetail = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.loadingDetail = false;
        this.detailErrorMessage = this.describeError(error);
        this.cdr.markForCheck();
      },
    });
  }

  closeEvent(): void {
    this.detailRequest?.unsubscribe();
    this.selectedEvent = null;
    this.loadingDetail = false;
    this.cdr.markForCheck();
  }

  operationLabel(code: string | null): string {
    return this.operations.find((operation) => operation.value === code)?.label ?? this.unknownLabel(code);
  }

  resultLabel(code: string | null): string {
    return this.results.find((result) => result.value === code)?.label ?? this.unknownLabel(code);
  }

  originLabel(code: string | null): string {
    const labels: Record<string, string> = { usuario: 'Usuário', sistema: 'Sistema', ia: 'IA' };
    return code ? labels[code] ?? 'Não identificada' : 'Não identificada';
  }

  dateLabel(value: string | null): string {
    if (!value) return 'Não registrada';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return 'Data inválida';
    return new Intl.DateTimeFormat('pt-BR', {
      dateStyle: 'short',
      timeStyle: 'medium',
      timeZone: 'America/Sao_Paulo',
    }).format(date);
  }

  userLabel(user: { id: number; nome_exibicao: string } | null): string {
    return user?.nome_exibicao ?? 'Não identificado';
  }

  eventPageLabel(): string {
    return `Página ${this.eventPage} de ${this.eventPages}`;
  }

  executionPageLabel(): string {
    return `Página ${this.executionPage} de ${this.executionPages}`;
  }

  private loadHistory(): void {
    this.loadEvents();
    this.loadExecutions();
  }

  private loadEvents(): void {
    this.eventsRequest?.unsubscribe();
    this.loadingEvents = true;
    this.eventsErrorMessage = '';
    this.cdr.markForCheck();
    this.eventsRequest = this.auditService.getEvents({ ...this.appliedFilters, page: this.eventPage }).subscribe({
      next: (response) => {
        this.events = response.results;
        this.eventCount = response.count;
        this.loadingEvents = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.events = [];
        this.eventCount = 0;
        this.loadingEvents = false;
        this.eventsErrorMessage = this.describeError(error);
        this.cdr.markForCheck();
      },
    });
  }

  private loadExecutions(): void {
    this.executionsRequest?.unsubscribe();
    this.loadingExecutions = true;
    this.executionsErrorMessage = '';
    this.cdr.markForCheck();
    this.executionsRequest = this.auditService.getExecutions({ ...this.appliedFilters, page: this.executionPage }).subscribe({
      next: (response) => {
        this.executions = response.results;
        this.executionCount = response.count;
        this.loadingExecutions = false;
        this.cdr.markForCheck();
      },
      error: (error: unknown) => {
        this.executions = [];
        this.executionCount = 0;
        this.loadingExecutions = false;
        this.executionsErrorMessage = this.describeError(error);
        this.cdr.markForCheck();
      },
    });
  }

  private toApiFilters(filters: AuditFilterForm): AuditFilters {
    return {
      inicio: filters.inicio || undefined,
      fim: filters.fim || undefined,
      usuario: filters.usuario.trim() || undefined,
      operacao: filters.operacao || undefined,
      resultado: filters.resultado || undefined,
      arquivo: filters.arquivo.trim() || undefined,
      execucao: filters.execucao.trim() || undefined,
      cliente: filters.cliente || undefined,
    };
  }

  private describeError(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 403) return 'Entre na sua conta para consultar a auditoria.';
      if (error.status === 400) {
        const detail = this.responseMessage(error.error);
        return detail || 'A API recusou um ou mais filtros informados. Confira os valores e tente novamente.';
      }
      if (error.status === 404) return 'A página ou o evento solicitado não está disponível.';
      if (error.status === 0) return 'Não foi possível conectar ao servidor Django.';
      const detail = this.responseMessage(error.error);
      if (detail) return detail;
    }
    if (error instanceof Error && error.message) return error.message;
    return 'Não foi possível carregar os dados de auditoria. Tente novamente.';
  }

  private responseMessage(body: unknown): string {
    if (!body || typeof body !== 'object') return '';
    const values = Object.values(body as Record<string, unknown>);
    return values
      .flatMap((value) => Array.isArray(value) ? value : [value])
      .filter((value): value is string => typeof value === 'string')
      .join(' ');
  }

  private setFilterError(message: string): void {
    this.filtersValid = false;
    this.filterMessage = message;
  }

  private unknownLabel(value: string | null): string {
    return value || 'Não identificado';
  }

  private emptyFilters(): AuditFilterForm {
    return {
      inicio: '',
      fim: '',
      usuario: '',
      operacao: '',
      arquivo: '',
      execucao: '',
      cliente: '',
      resultado: '',
    };
  }
}
