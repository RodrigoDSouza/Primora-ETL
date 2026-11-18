import { Component } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

interface UploadNavigationState {
  fileName?: string;
  fileSizeBytes?: number;
  delimiter?: string;
  sheetName?: string;
}

@Component({
  selector: 'app-import-detail',
  imports: [RouterLink],
  templateUrl: './detail.html',
})
export class ImportDetail {
  readonly columns = [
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

  readonly previewRows = [
    [
      'CLI-001',
      'Empresa Exemplo A',
      '00.000.000/0001-00',
      '(61) 3000-0001',
      'contato@exemplo-a.example',
      'Centro',
      '70000-000',
      'Brasília',
      'DF',
      '2025-01-15',
      'Equipe A',
    ],
    [
      'CLI-002',
      'Empresa Exemplo B',
      '11.111.111/0001-11',
      '(62) 3000-0002',
      'contato@exemplo-b.example',
      'Setor Sul',
      '74000-000',
      'Goiânia',
      'GO',
      '2025-02-20',
      'Equipe B',
    ],
  ];

  readonly importId: string;
  readonly fileName: string;
  readonly fileSizeBytes: number;
  readonly delimiter: string;
  readonly sheetName: string;
  feedback = '';

  constructor(
    private readonly route: ActivatedRoute,
    private readonly router: Router,
  ) {
    const state = this.router.getCurrentNavigation()?.extras.state as
      | UploadNavigationState
      | undefined;

    this.importId = this.route.snapshot.paramMap.get('id') ?? 'demonstracao';
    this.fileName = state?.fileName ?? 'clientes_exemplo.csv';
    this.fileSizeBytes = state?.fileSizeBytes ?? 24576;
    this.delimiter = state?.delimiter ?? ';';
    this.sheetName = state?.sheetName ?? '';
  }

  get fileFormat(): string {
    return this.fileName.split('.').pop()?.toUpperCase() ?? '—';
  }

  get delimiterLabel(): string {
    return this.delimiter === ';' ? 'Ponto e vírgula (;)' : 'Vírgula (,)';
  }

  get fileSizeLabel(): string {
    const size = this.fileSizeBytes / (1024 * 1024);
    return size < 1
      ? `${Math.max(1, Math.round(this.fileSizeBytes / 1024))} KB`
      : `${size.toFixed(2)} MiB`;
  }

  confirmImport(): void {
    this.feedback =
      'Esta é uma demonstração da tela. A confirmação real e a gravação dos registros brutos serão conectadas ao Django na etapa de integração.';
  }

  downloadOriginal(): void {
    this.feedback =
      'O download ficará disponível após o envio e a preservação do arquivo original pelo Django.';
  }
}
