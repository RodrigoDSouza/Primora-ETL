import { Injectable } from '@angular/core';

export interface LocalFilePreview {
  columns: string[];
  rows: unknown[][];
  recordCount: number;
  sampleRows: unknown[][];
  sheetNames: string[];
  selectedSheet: string;
  missingRequiredColumns: string[];
  emptyFieldCount: number;
}

const REQUIRED_COLUMNS = [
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

const SAMPLE_SIZE = 10;
const MAX_FILE_SIZE = 10 * 1024 * 1024;

@Injectable({ providedIn: 'root' })
export class LocalFilePreviewService {
  async inspectSheetNames(file: File): Promise<string[]> {
    const extension = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!['xls', 'xlsx'].includes(extension)) return [];
    if (file.size === 0) throw new Error('O arquivo estÃ¡ vazio.');
    if (file.size > MAX_FILE_SIZE) throw new Error('O arquivo excede o limite de 10 MiB.');
    const XLSX = await import('xlsx');
    const workbook = XLSX.read(await this.readArrayBuffer(file), { type: 'array', bookSheets: true });
    return workbook.SheetNames;
  }

  async read(
    file: File,
    delimiter = ';',
    selectedSheet = '',
  ): Promise<LocalFilePreview> {
    if (file.size === 0) throw new Error('O arquivo está vazio.');
    if (file.size > MAX_FILE_SIZE) throw new Error('O arquivo excede o limite de 10 MiB.');

    const extension = file.name.split('.').pop()?.toLowerCase();
    if (!extension || !['csv', 'xls', 'xlsx', 'json'].includes(extension)) {
      throw new Error('Formato não permitido. Envie CSV, XLS, XLSX ou JSON.');
    }

    try {
      if (extension === 'json') return this.readJson((await this.readText(file)).replace(/^\uFEFF/, ''));

      const XLSX = await import('xlsx');
      const workbook = XLSX.read(await this.readArrayBuffer(file), {
        type: 'array',
        FS: delimiter,
        raw: true,
        cellDates: false,
      });
      const sheetNames = workbook.SheetNames;
      if (!sheetNames.length) throw new Error('O arquivo não contém abas legíveis.');
      const sheetName = selectedSheet || sheetNames[0];
      const sheet = workbook.Sheets[sheetName];
      if (!sheet) throw new Error('A aba selecionada não existe no arquivo.');
      const matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
        header: 1,
        defval: null,
        raw: true,
        blankrows: false,
      }) as unknown[][];

      return this.toPreview(matrix, sheetNames, sheetName);
    } catch (error: unknown) {
      if (error instanceof Error) {
        throw new Error(`Não foi possível ler a prévia local: ${error.message}`);
      }
      throw new Error('Não foi possível ler a prévia local. Confira o arquivo e tente novamente.');
    }
  }

  formatCell(value: unknown): string {
    if (value === null || value === undefined || value === '') return 'Vazio';
    if (typeof value === 'object') {
      try {
        return JSON.stringify(value) ?? String(value);
      } catch {
        return String(value);
      }
    }
    return String(value);
  }

  private readJson(text: string): LocalFilePreview {
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch {
      throw new Error('O JSON não pôde ser interpretado.');
    }

    if (!Array.isArray(parsed) || parsed.length === 0 || parsed.some((row) => !this.isRecord(row))) {
      throw new Error('O JSON deve conter um array não vazio de objetos.');
    }

    const records = parsed as Record<string, unknown>[];
    const columns = [...new Set(records.flatMap((row) => Object.keys(row)))];
    const rows = records.map((record) => columns.map((column) => record[column] ?? null));
    return this.toPreview([columns, ...rows], [], '');
  }

  private toPreview(
    matrix: unknown[][],
    sheetNames: string[],
    selectedSheet: string,
  ): LocalFilePreview {
    const header = matrix[0] ?? [];
    const columns = header.map((value) => (value === null || value === undefined ? '' : String(value)));
    const rows = matrix.slice(1).map((row) => columns.map((_, index) => row[index] ?? null));
    const present = new Set(columns);
    const missingRequiredColumns = REQUIRED_COLUMNS.filter((column) => !present.has(column));
    const emptyFieldCount = rows.reduce(
      (total, row) => total + row.filter((value) => this.isEmpty(value)).length,
      0,
    );

    return {
      columns,
      rows,
      recordCount: rows.length,
      sampleRows: rows.slice(0, SAMPLE_SIZE),
      sheetNames,
      selectedSheet,
      missingRequiredColumns,
      emptyFieldCount,
    };
  }

  private isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null && !Array.isArray(value);
  }

  private isEmpty(value: unknown): boolean {
    return value === null || value === undefined || (typeof value === 'string' && value.trim() === '');
  }

  private readText(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result ?? ''));
      reader.onerror = () => reject(reader.error ?? new Error('Falha ao ler o arquivo.'));
      reader.readAsText(file, 'UTF-8');
    });
  }

  private readArrayBuffer(file: File): Promise<ArrayBuffer> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        if (reader.result instanceof ArrayBuffer) resolve(reader.result);
        else reject(new Error('Não foi possível ler os dados binários da planilha.'));
      };
      reader.onerror = () => reject(reader.error ?? new Error('Falha ao ler o arquivo.'));
      reader.readAsArrayBuffer(file);
    });
  }
}
