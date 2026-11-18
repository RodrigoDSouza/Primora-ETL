import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

interface AuditFilters {
  inicio: string;
  fim: string;
  usuario: string;
  operacao: string;
  arquivo: string;
  execucao: string;
  cliente: string;
  resultado: string;
}

interface AuditEvent {
  id: string;
  date: string;
  dateLabel: string;
  requester: string;
  executor: string;
  responsible: string;
  operation: string;
  operationLabel: string;
  message: string;
  fileName: string;
  fileId: string;
  entity: string;
  recordId: string;
  executionId: string;
  origin: string;
  originLabel: string;
  result: string;
  resultLabel: string;
  justification: string;
  clientIds: string[];
}

interface AuditExecution {
  id: string;
  date: string;
  dateLabel: string;
  fileName: string;
  fileId: string;
  type: string;
  typeLabel: string;
  status: string;
  statusLabel: string;
  totalRows: number;
  clientIds: string[];
}

@Component({
  selector: 'app-audit-history',
  imports: [FormsModule, RouterLink],
  templateUrl: './history.html',
})
export class AuditHistory {
  readonly pageSize = 3;
  readonly users = [
    { value: 'operador.demo', label: 'operador.demo' },
    { value: 'coordenador.demo', label: 'coordenador.demo' },
  ];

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

  filters: AuditFilters = this.emptyFilters();
  appliedFilters: AuditFilters = this.emptyFilters();
  filtersValid = true;
  filterMessage = '';
  feedback = '';
  eventPage = 1;
  executionPage = 1;

  readonly events: AuditEvent[] = [
    {
      id: 'e3000000-0000-4000-8000-000000000001',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:10:12',
      requester: 'operador.demo',
      executor: 'operador.demo',
      responsible: 'Não se aplica',
      operation: 'arquivo_recebido',
      operationLabel: 'Arquivo recebido',
      message: 'operador.demo enviou o arquivo clientes_teste_primora.csv.',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      entity: 'arquivo_importado',
      recordId: 'Não registrado',
      executionId: '',
      origin: 'usuario',
      originLabel: 'Usuário',
      result: 'sucesso',
      resultLabel: 'Sucesso',
      justification: 'Não registrada',
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'e3000000-0000-4000-8000-000000000002',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:12:45',
      requester: 'operador.demo',
      executor: 'operador.demo',
      responsible: 'Não se aplica',
      operation: 'importacao_confirmada',
      operationLabel: 'Importação confirmada',
      message: 'operador.demo confirmou a importação do arquivo clientes_teste_primora.csv.',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      entity: 'execucao_etl',
      recordId: 'Não registrado',
      executionId: 'b2000000-0000-4000-8000-000000000001',
      origin: 'usuario',
      originLabel: 'Usuário',
      result: 'sucesso',
      resultLabel: 'Sucesso',
      justification: 'Não registrada',
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'e3000000-0000-4000-8000-000000000003',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:14:03',
      requester: 'operador.demo',
      executor: 'Sistema ETL',
      responsible: 'Não se aplica',
      operation: 'tratamento_iniciado',
      operationLabel: 'Tratamento iniciado',
      message: 'Sistema ETL iniciou o tratamento. Operação solicitada por operador.demo.',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      entity: 'execucao_etl',
      recordId: 'Não registrado',
      executionId: 'b2000000-0000-4000-8000-000000000002',
      origin: 'sistema',
      originLabel: 'Sistema',
      result: 'iniciado',
      resultLabel: 'Iniciado',
      justification: 'Não registrada',
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'e3000000-0000-4000-8000-000000000004',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:14:08',
      requester: 'operador.demo',
      executor: 'Sistema ETL',
      responsible: 'Não se aplica',
      operation: 'tratamento_concluido',
      operationLabel: 'Tratamento concluído',
      message: 'Sistema ETL normalizou 9 campos. Operação solicitada por operador.demo.',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      entity: 'execucao_etl',
      recordId: 'Não registrado',
      executionId: 'b2000000-0000-4000-8000-000000000002',
      origin: 'sistema',
      originLabel: 'Sistema',
      result: 'com_alertas',
      resultLabel: 'Com alertas',
      justification: 'Não registrada',
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'e3000000-0000-4000-8000-000000000005',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:20:31',
      requester: 'coordenador.demo',
      executor: 'coordenador.demo',
      responsible: 'Não se aplica',
      operation: 'reprocessamento_solicitado',
      operationLabel: 'Reprocessamento solicitado',
      message: 'coordenador.demo solicitou o reprocessamento.',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      entity: 'execucao_etl',
      recordId: 'Não registrado',
      executionId: 'b2000000-0000-4000-8000-000000000003',
      origin: 'usuario',
      originLabel: 'Usuário',
      result: 'solicitado',
      resultLabel: 'Solicitado',
      justification: 'Não registrada',
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'e3000000-0000-4000-8000-000000000006',
      date: '2026-11-16',
      dateLabel: '16/11/2026 16:42:19',
      requester: 'operador.demo',
      executor: 'Sistema ETL',
      responsible: 'Não se aplica',
      operation: 'enriquecimento_cep_concluido',
      operationLabel: 'Enriquecimento de CEP concluído',
      message: 'Sistema ETL concluiu a rodada de enriquecimento de CEP. Operação solicitada por operador.demo.',
      fileName: 'base_clientes_novembro.xlsx',
      fileId: 'a1000000-0000-4000-8000-000000000002',
      entity: 'execucao_etl',
      recordId: 'Não registrado',
      executionId: 'b2000000-0000-4000-8000-000000000004',
      origin: 'sistema',
      originLabel: 'Sistema',
      result: 'com_alertas',
      resultLabel: 'Com alertas',
      justification: 'Não registrada',
      clientIds: ['CLI-010', 'CLI-011'],
    },
  ];

  readonly executions: AuditExecution[] = [
    {
      id: 'b2000000-0000-4000-8000-000000000003',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:20:30',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      type: 'tratamento',
      typeLabel: 'Tratamento local',
      status: 'executando',
      statusLabel: 'Em processamento',
      totalRows: 2,
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'b2000000-0000-4000-8000-000000000002',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:14:03',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      type: 'tratamento',
      typeLabel: 'Tratamento local',
      status: 'concluido_com_alertas',
      statusLabel: 'Concluída com alertas',
      totalRows: 2,
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'b2000000-0000-4000-8000-000000000001',
      date: '2026-11-17',
      dateLabel: '17/11/2026 09:12:45',
      fileName: 'clientes_teste_primora.csv',
      fileId: 'a1000000-0000-4000-8000-000000000001',
      type: 'importacao',
      typeLabel: 'Importação bruta',
      status: 'concluido',
      statusLabel: 'Concluída',
      totalRows: 2,
      clientIds: ['CLI-001', 'CLI-002'],
    },
    {
      id: 'b2000000-0000-4000-8000-000000000004',
      date: '2026-11-16',
      dateLabel: '16/11/2026 16:42:10',
      fileName: 'base_clientes_novembro.xlsx',
      fileId: 'a1000000-0000-4000-8000-000000000002',
      type: 'tratamento',
      typeLabel: 'Tratamento local',
      status: 'concluido_com_alertas',
      statusLabel: 'Concluída com alertas',
      totalRows: 128,
      clientIds: ['CLI-010', 'CLI-011'],
    },
  ];

  get filteredEvents(): AuditEvent[] {
    if (!this.filtersValid) return [];
    const f = this.appliedFilters;
    return this.events.filter((event) => {
      if (f.inicio && event.date < f.inicio) return false;
      if (f.fim && event.date > f.fim) return false;
      if (f.usuario && event.requester !== f.usuario && event.responsible !== f.usuario) return false;
      if (f.operacao && event.operation !== f.operacao) return false;
      if (f.arquivo && event.fileId.toLowerCase() !== f.arquivo.trim().toLowerCase()) return false;
      if (f.execucao && event.executionId.toLowerCase() !== f.execucao.trim().toLowerCase()) return false;
      if (f.cliente && !event.clientIds.includes(f.cliente)) return false;
      if (f.resultado && event.result !== f.resultado) return false;
      return true;
    });
  }

  get filteredExecutions(): AuditExecution[] {
    if (!this.filtersValid) return [];
    const f = this.appliedFilters;
    return this.executions.filter((execution) => {
      if (f.inicio && execution.date < f.inicio) return false;
      if (f.fim && execution.date > f.fim) return false;
      if (f.arquivo && execution.fileId.toLowerCase() !== f.arquivo.trim().toLowerCase()) return false;
      if (f.execucao && execution.id.toLowerCase() !== f.execucao.trim().toLowerCase()) return false;
      if (f.cliente && !execution.clientIds.includes(f.cliente)) return false;
      if (f.usuario || f.operacao || f.resultado) {
        const matchingEvents = this.filteredEvents;
        if (!matchingEvents.some((event) => event.executionId === execution.id)) return false;
      }
      return true;
    });
  }

  get eventPages(): number {
    return Math.max(1, Math.ceil(this.filteredEvents.length / this.pageSize));
  }

  get executionPages(): number {
    return Math.max(1, Math.ceil(this.filteredExecutions.length / this.pageSize));
  }

  get visibleEvents(): AuditEvent[] {
    const start = (this.eventPage - 1) * this.pageSize;
    return this.filteredEvents.slice(start, start + this.pageSize);
  }

  get visibleExecutions(): AuditExecution[] {
    const start = (this.executionPage - 1) * this.pageSize;
    return this.filteredExecutions.slice(start, start + this.pageSize);
  }

  applyFilters(): void {
    const start = this.filters.inicio;
    const end = this.filters.fim;
    const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    const invalidFile = !!this.filters.arquivo && !uuidPattern.test(this.filters.arquivo.trim());
    const invalidExecution = !!this.filters.execucao && !uuidPattern.test(this.filters.execucao.trim());

    if (start && end && start > end) {
      this.filtersValid = false;
      this.filterMessage = 'A data inicial deve ser anterior ou igual à data final.';
    } else if (invalidFile || invalidExecution) {
      this.filtersValid = false;
      this.filterMessage = 'Informe um UUID válido para o arquivo e/ou para a execução.';
    } else {
      this.filtersValid = true;
      this.filterMessage = '';
      this.appliedFilters = { ...this.filters };
    }

    this.eventPage = 1;
    this.executionPage = 1;
    this.feedback = '';
  }

  clearFilters(): void {
    this.filters = this.emptyFilters();
    this.appliedFilters = this.emptyFilters();
    this.filtersValid = true;
    this.filterMessage = '';
    this.eventPage = 1;
    this.executionPage = 1;
    this.feedback = '';
  }

  changeEventPage(direction: -1 | 1): void {
    this.eventPage = Math.min(this.eventPages, Math.max(1, this.eventPage + direction));
  }

  changeExecutionPage(direction: -1 | 1): void {
    this.executionPage = Math.min(this.executionPages, Math.max(1, this.executionPage + direction));
  }

  openExecution(executionId: string): void {
    this.feedback = executionId
      ? 'A tela com os detalhes da execução será a próxima etapa da auditoria.'
      : 'Este evento não está vinculado a uma execução específica.';
  }

  eventPageLabel(): string {
    return `Página ${this.eventPage} de ${this.eventPages}`;
  }

  executionPageLabel(): string {
    return `Página ${this.executionPage} de ${this.executionPages}`;
  }

  private emptyFilters(): AuditFilters {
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
