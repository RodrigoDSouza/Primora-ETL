import * as XLSX from 'xlsx';
import { LocalFilePreviewService } from './local-file-preview.service';

const requiredColumns = [
  'id_cliente', 'razao_social', 'cnpj', 'telefone', 'email', 'bairro_informado',
  'cep', 'cidade', 'uf', 'data_cadastro', 'vendedor_responsavel',
];

function workbookFile(
  fileName: string,
  bookType: 'xls' | 'xlsx',
  sheets: { name: string; rows: unknown[][] }[],
): File {
  const workbook = XLSX.utils.book_new();
  for (const sheet of sheets) {
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.aoa_to_sheet(sheet.rows), sheet.name);
  }
  const data = XLSX.write(workbook, { bookType, type: 'array' });
  return new File([data as BlobPart], fileName);
}

describe('LocalFilePreviewService', () => {
  const service = new LocalFilePreviewService();

  it('reads CSV locally, counts rows, identifies empty fields and required columns', async () => {
    const csv = new File(
      [`${requiredColumns.join(';')}\n1;Primora;123;555;email;;70000;Brasilia;DF;2026-01-01;Equipe\n`],
      'clientes.csv',
    );
    const preview = await service.read(csv, ';');

    expect(preview.columns).toEqual(requiredColumns);
    expect(preview.recordCount).toBe(1);
    expect(preview.missingRequiredColumns).toEqual([]);
    expect(preview.emptyFieldCount).toBe(1);
    expect(preview.sampleRows).toHaveLength(1);
  });

  it('reads JSON arrays locally and reports absent required columns', async () => {
    const json = new File(['[{"id_cliente":"10","cidade":"Brasília"}]'], 'clientes.json');
    const preview = await service.read(json);

    expect(preview.columns).toEqual(['id_cliente', 'cidade']);
    expect(preview.recordCount).toBe(1);
    expect(preview.missingRequiredColumns).toContain('razao_social');
    expect(preview.rows[0]).toEqual(['10', 'Brasília']);
  });

  it.each([
    ['.xls', 'xls' as const],
    ['.xlsx', 'xlsx' as const],
  ])('reads spreadsheet format %s locally', async (extension, type) => {
    const file = workbookFile(`clientes${extension}`, type, [{
      name: 'Dados',
      rows: [requiredColumns, ['20', 'Empresa', '123', '555', 'a@b.c', 'Centro', '70000', 'Brasília', 'DF', '2026-02-01', 'Vendas']],
    }]);
    const preview = await service.read(file);

    expect(preview.recordCount).toBe(1);
    expect(preview.columns).toEqual(requiredColumns);
    expect(preview.selectedSheet).toBe('Dados');
  });

  it('allows choosing a worksheet tab for the local preview', async () => {
    const file = workbookFile('multiplas-abas.xlsx', 'xlsx', [
      { name: 'Resumo', rows: [['item'], ['não escolhido']] },
      { name: 'Clientes', rows: [['id_cliente', 'cidade'], ['99', 'Planaltina']] },
    ]);
    const preview = await service.read(file, ';', 'Clientes');

    expect(preview.sheetNames).toEqual(['Resumo', 'Clientes']);
    expect(preview.selectedSheet).toBe('Clientes');
    expect(preview.sampleRows).toEqual([['99', 'Planaltina']]);
  });

  it('shows formatted blank values without changing the source data', () => {
    expect(service.formatCell(null)).toBe('Vazio');
    expect(service.formatCell('  ')).toBe('  ');
    expect(service.formatCell({ campo: 'valor' })).toBe('{"campo":"valor"}');
  });
});
