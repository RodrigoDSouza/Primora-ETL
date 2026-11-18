import { Component } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

interface DemoIssue {
  severity: 'erro' | 'alerta' | 'info';
  title: string;
  message: string;
  code: string;
}

interface DemoField {
  name: string;
  label: string;
  original: string;
  treated: string;
  changed: boolean;
  issues: DemoIssue[];
}

interface DemoChange {
  field: string;
  original: string;
  treated: string;
  rule: string;
  version: string;
}

interface DemoRecord {
  line: number;
  clientId: string;
  status: string;
  statusClass: string;
  fields: DemoField[];
  changes: DemoChange[];
}

interface ProcessingNavigationState {
  fileName?: string;
}

@Component({
  selector: 'app-processing',
  imports: [RouterLink],
  templateUrl: './processing.html',
})
export class Processing {
  readonly importId: string;
  readonly fileName: string;
  processingStarted = false;
  executionHistory: number[] = [];
  selectedExecution = 0;
  feedback = '';

  readonly metrics = [
    { label: 'Registros recebidos', value: '2' },
    { label: 'Registros tratados', value: '2' },
    { label: 'Registros com alertas', value: '2' },
    { label: 'Campos normalizados', value: '9' },
    { label: 'CNPJs matematicamente válidos', value: '0' },
    { label: 'CNPJs inválidos', value: '2' },
    { label: 'CNPJs ausentes', value: '0' },
    { label: 'CEPs com problemas', value: '0' },
    { label: 'Datas inconsistentes', value: '0' },
  ];

  readonly records: DemoRecord[] = [
    {
      line: 1,
      clientId: 'CLI-001',
      status: 'Com dados inválidos',
      statusClass: 'tag-error',
      fields: [
        {
          name: 'id_cliente',
          label: 'ID do cliente',
          original: 'CLI-001',
          treated: 'CLI-001',
          changed: false,
          issues: [],
        },
        {
          name: 'razao_social',
          label: 'Razão social',
          original: '  Alfa Comercio de Exemplo Ltda  ',
          treated: 'Alfa Comercio de Exemplo Ltda',
          changed: true,
          issues: [],
        },
        {
          name: 'cnpj',
          label: 'CNPJ',
          original: '12.345.678/0001-90',
          treated: '12345678000190',
          changed: true,
          issues: [{
            severity: 'erro',
            title: 'Erro de qualidade',
            message: 'Dígitos verificadores incompatíveis; o número não foi corrigido.',
            code: 'CNPJ_VERIFICADOR_INVALIDO',
          }],
        },
        {
          name: 'telefone',
          label: 'Telefone',
          original: '(61) 3000-0001',
          treated: '(61) 3000-0001',
          changed: false,
          issues: [],
        },
        {
          name: 'email',
          label: 'E-mail',
          original: 'contato.alfa@example.com',
          treated: 'contato.alfa@example.com',
          changed: false,
          issues: [],
        },
        {
          name: 'bairro_informado',
          label: 'Bairro padronizado',
          original: 'Centro',
          treated: 'Centro',
          changed: false,
          issues: [],
        },
        {
          name: 'cep',
          label: 'CEP',
          original: '70000-000',
          treated: '70000000',
          changed: true,
          issues: [],
        },
        {
          name: 'cidade',
          label: 'Cidade',
          original: 'Brasilia',
          treated: 'Brasília',
          changed: true,
          issues: [],
        },
        {
          name: 'uf',
          label: 'UF',
          original: 'DF',
          treated: 'DF',
          changed: false,
          issues: [],
        },
        {
          name: 'data_cadastro',
          label: 'Data de cadastro',
          original: '2025-01-15',
          treated: '15/01/2025',
          changed: true,
          issues: [],
        },
        {
          name: 'vendedor_responsavel',
          label: 'Vendedor responsável',
          original: 'Ana Exemplo',
          treated: 'Ana Exemplo',
          changed: false,
          issues: [],
        },
        {
          name: 'bairro_agrupamento',
          label: 'Agrupamento comercial',
          original: '∅',
          treated: 'Centro',
          changed: true,
          issues: [],
        },
      ],
      changes: [
        { field: 'razao_social', original: '  Alfa Comercio de Exemplo Ltda  ', treated: 'Alfa Comercio de Exemplo Ltda', rule: 'RAZAO_ESPACOS', version: '2.0.1' },
        { field: 'cnpj', original: '12.345.678/0001-90', treated: '12345678000190', rule: 'CNPJ_NORMALIZAR', version: '2.0.1' },
        { field: 'cep', original: '70000-000', treated: '70000000', rule: 'CEP_NORMALIZAR', version: '2.0.1' },
        { field: 'cidade', original: 'Brasilia', treated: 'Brasília', rule: 'CIDADE_GRAFIA_LOCAL', version: '2.0.1' },
        { field: 'data_cadastro', original: '2025-01-15', treated: '15/01/2025', rule: 'DATA_FORMATO_EXPLICITO', version: '2.0.1' },
      ],
    },
    {
      line: 2,
      clientId: 'CLI-002',
      status: 'Com dados inválidos',
      statusClass: 'tag-error',
      fields: [
        {
          name: 'id_cliente',
          label: 'ID do cliente',
          original: 'CLI-002',
          treated: 'CLI-002',
          changed: false,
          issues: [],
        },
        {
          name: 'razao_social',
          label: 'Razão social',
          original: 'Beta Servicos de Demonstracao Ltda',
          treated: 'Beta Servicos de Demonstracao Ltda',
          changed: false,
          issues: [],
        },
        {
          name: 'cnpj',
          label: 'CNPJ',
          original: '23.456.789/0001-01',
          treated: '23456789000101',
          changed: true,
          issues: [{
            severity: 'erro',
            title: 'Erro de qualidade',
            message: 'Dígitos verificadores incompatíveis; o número não foi corrigido.',
            code: 'CNPJ_VERIFICADOR_INVALIDO',
          }],
        },
        {
          name: 'telefone',
          label: 'Telefone',
          original: '(61) 3000-0002',
          treated: '(61) 3000-0002',
          changed: false,
          issues: [],
        },
        {
          name: 'email',
          label: 'E-mail',
          original: 'financeiro.beta@example.com',
          treated: 'financeiro.beta@example.com',
          changed: false,
          issues: [],
        },
        {
          name: 'bairro_informado',
          label: 'Bairro padronizado',
          original: 'Asa Norte',
          treated: 'Asa Norte',
          changed: false,
          issues: [],
        },
        {
          name: 'cep',
          label: 'CEP',
          original: '70700-000',
          treated: '70700000',
          changed: true,
          issues: [],
        },
        {
          name: 'cidade',
          label: 'Cidade',
          original: 'Brasilia',
          treated: 'Brasília',
          changed: true,
          issues: [],
        },
        {
          name: 'uf',
          label: 'UF',
          original: 'DF',
          treated: 'DF',
          changed: false,
          issues: [],
        },
        {
          name: 'data_cadastro',
          label: 'Data de cadastro',
          original: '2025-02-03',
          treated: '03/02/2025',
          changed: true,
          issues: [],
        },
        {
          name: 'vendedor_responsavel',
          label: 'Vendedor responsável',
          original: 'Bruno Modelo',
          treated: 'Bruno Modelo',
          changed: false,
          issues: [],
        },
        {
          name: 'bairro_agrupamento',
          label: 'Agrupamento comercial',
          original: '∅',
          treated: 'Asa Norte',
          changed: true,
          issues: [],
        },
      ],
      changes: [
        { field: 'cnpj', original: '23.456.789/0001-01', treated: '23456789000101', rule: 'CNPJ_NORMALIZAR', version: '2.0.1' },
        { field: 'cep', original: '70700-000', treated: '70700000', rule: 'CEP_NORMALIZAR', version: '2.0.1' },
        { field: 'cidade', original: 'Brasilia', treated: 'Brasília', rule: 'CIDADE_GRAFIA_LOCAL', version: '2.0.1' },
        { field: 'data_cadastro', original: '2025-02-03', treated: '03/02/2025', rule: 'DATA_FORMATO_EXPLICITO', version: '2.0.1' },
      ],
    },
  ];

  constructor(
    private readonly route: ActivatedRoute,
    private readonly router: Router,
  ) {
    const state = this.router.getCurrentNavigation()?.extras.state as
      | ProcessingNavigationState
      | undefined;

    this.importId = this.route.snapshot.paramMap.get('id') ?? 'demonstracao';
    this.fileName = state?.fileName ?? 'clientes_teste_primora.csv';
  }

  startProcessing(): void {
    this.processingStarted = true;
    this.executionHistory = [1];
    this.selectedExecution = 1;
    this.feedback =
      'Tratamento demonstrativo concluído. Nenhum dado foi enviado ou gravado no Django.';
  }

  reprocess(): void {
    const latestExecution = this.executionHistory[this.executionHistory.length - 1] ?? 0;
    const nextExecution = latestExecution + 1;
    this.executionHistory = [...this.executionHistory, nextExecution];
    this.selectedExecution = nextExecution;
    this.feedback =
      'Nova execução demonstrativa criada. O histórico anterior foi mantido apenas nesta prévia.';
  }

  selectExecution(execution: number): void {
    this.selectedExecution = execution;
    this.feedback = `Você está visualizando a execução demonstrativa ${execution}.`;
  }
}
