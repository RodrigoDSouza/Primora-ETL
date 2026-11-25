
import { ChangeDetectorRef, Component } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import {
  ImportService,
  ImportacaoDetalhe,
  ImportacaoPrevia,
} from '../../core/services/import.service';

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

  isLoading = true;
  isValidating = false;
  isConfirming = false;

  feedback = '';
  apiError = '';

  constructor(
    private readonly route: ActivatedRoute,
    private readonly router: Router,
    private readonly importService: ImportService,
    private readonly cdr: ChangeDetectorRef,
  ) {
    this.importId = this.route.snapshot.paramMap.get('id') ?? '';

    if (!this.importId) {
      this.apiError = 'Identificador da importação não informado.';
      this.isLoading = false;
    } else {
      this.loadData();
    }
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

  loadData(): void {
    this.isLoading = true;
    this.apiError = '';
    this.previa = null;

    this.cdr.markForCheck();

    // Primeiro, carrega os detalhes da importação.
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
          },
          error: (error: unknown) => {
            this.apiError = this.getErrorMessage(
              error,
              'Os detalhes foram carregados, mas não foi possível consultar a prévia dos registros.',
            );

            this.cdr.markForCheck();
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

    this.importService
      .prevalidar(this.importId, this.selectedSheet.trim())
      .subscribe({
        next: (response) => {
          this.isValidating = false;

          this.feedback =
            `Pré-validação concluída. Estado retornado: ${response.status_validacao}.`;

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

  confirmImport(): void {
    this.isConfirming = true;
    this.apiError = '';
    this.feedback = '';

    this.cdr.markForCheck();

    this.importService.confirmar(this.importId).subscribe({
      next: () => {
        this.isConfirming = false;

        this.feedback =
          'Importação confirmada. Os registros brutos foram preservados pelo servidor.';

        this.cdr.markForCheck();

        // Atualiza status e consulta novamente os registros brutos.
        this.loadData();
      },
      error: (error: unknown) => {
        this.isConfirming = false;

        this.apiError = this.getErrorMessage(
          error,
          'Não foi possível confirmar a importação.',
        );

        this.cdr.markForCheck();
      },
    });
  }

  goToProcessing(): void {
    void this.router.navigate([
      '/importacoes',
      this.importId,
      'tratamento',
    ]);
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
