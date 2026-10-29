# Contrato de importação de arquivos — etapa 1

Criado na implementação da etapa 1, a partir do pedido de 29/10/2026: o arquivo
citado no pedido não existia no checkout. Os outros documentos de `docs/` continuam
como planejamento do sistema completo, incluindo etapas futuras.

## Estrutura obrigatória

As 11 colunas abaixo devem existir, com os nomes exatos, em qualquer ordem:

```text
id_cliente;razao_social;cnpj;telefone;email;bairro_informado;cep;cidade;uf;data_cadastro;vendedor_responsavel
```

- Cabeçalhos vazios, duplicados e colunas obrigatórias ausentes recusam o arquivo.
- Não há trim, mudança de caixa, limpeza, validação real de CNPJ ou consulta externa.
- Colunas adicionais e sua ordem são preservadas.
- Campos vazios e registros inteiramente vazios não são descartados.
- Arquivos sem registros são recusados explicitamente.
- O número da linha bruta é a posição do registro, a partir de 1 após o cabeçalho;
  não é a linha física de CSV com campos multilinha.

## CSV

- `.csv`, UTF-8 com ou sem BOM; Windows-1252 como alternativa.
- Separador padrão `;`, com opção `,` no formulário, sem detecção silenciosa.
- `csv` da biblioteca padrão verifica cabeçalhos e comprimento de cada registro.
- Todos os valores permanecem texto, inclusive `00017`, `00123000`, `NA`, espaços,
  CNPJ alfanumérico e valores que começam com `=`.
- Linha física em branco gera registro com campos vazios. Quantidade de campos
  diferente do cabeçalho recusa o arquivo inteiro, sem truncar ou descartar linhas.
- Conteúdo binário renomeado para CSV é recusado.

## JSON

- `.json`, UTF-8 com ou sem BOM, com array não vazio de objetos.
- Colunas são a união das chaves, na ordem de primeira ocorrência. As 11 colunas
  precisam existir nessa união; chave ausente em um registro vira `null`.
- Chaves duplicadas, números não finitos e Unicode incompatível com JSONB são recusados.
- `null`, texto vazio, booleanos e valores adicionais aninhados são preservados.
- `id_cliente`, `cnpj`, `telefone` e `cep` devem ser texto ou `null`. Valores numéricos
  nesses campos são recusados: zeros já perdidos na origem não são reconstruídos.

## Excel

- `.xlsx`: openpyxl; `.xls`: xlrd. O conteúdo precisa corresponder ao formato.
- Com várias abas, o usuário escolhe uma antes de confirmar; nenhuma é escolhida
  automaticamente. Somente a aba escolhida gera registros na importação.
- `id_cliente`, `cnpj`, `telefone` e `cep` devem estar em células de **texto**,
  inclusive quando uma máscara visual `0000` faz uma célula numérica parecer ter zeros.
- Células vazias viram `null`; datas/horas nativas são serializadas em ISO para JSONB.
- Fórmulas XLSX são expressões textuais, sem cálculo. Fórmulas sem representação
  textual são recusadas. XLS usa os valores armazenados pela aplicação de origem;
  xlrd não calcula fórmulas. O arquivo original mantém os bytes e expressões de origem.
- Macros nunca são executadas. XLSX com projeto VBA, criptografia, estruturas
  ZIP/XML malformadas, coordenadas excessivas e expansão acima do limite são recusados.

## Fluxo e preservação

1. Login e CSRF obrigatórios nas operações POST.
2. Extensão/tamanho verificados; original privado com nome interno aleatório,
   sem rota pública. SHA-256 e tamanho registrados.
3. Pré-validação apresenta linhas, colunas e resultado estrutural. Ainda não há
   `ExecucaoETL` nem `RegistroBruto`.
4. Confirmação por POST verifica novamente a integridade e lê a aba selecionada.
5. Transação grava a execução e todos os registros. Confirmar novamente não duplica;
   falha desfaz todo o lote de registros e registra mensagem segura na execução.
6. Prévia de até 20 registros com escape HTML. Download autenticado do original
   pelo proprietário, como anexo, com os mesmos bytes recebidos.

O original conserva a representação exata. JSONB preserva os valores tabulares
segundo estas regras, não a formatação JSON, ordem interna das chaves, sintaxe CSV,
tipos Excel ou expressões XLS. O Admin permite inspeção somente leitura por pessoas
com permissão administrativa. A aplicação não oferece edição/exclusão desses dados.

## Limites configuráveis

| Variável | Padrão |
|---|---:|
| `ETL_MAX_UPLOAD_BYTES` | 10 MiB (10.485.760 bytes) |
| `ETL_MAX_ROWS` | 50.000 registros |
| `ETL_MAX_COLUMNS` | 200 colunas |
| `ETL_MAX_CELLS` | 2.000.000 células |
| `ETL_MAX_EXPANDED_BYTES` | 50 MiB de XLSX descompactado |

Leitura síncrona, limitada em memória. Sem filas, limpeza, enriquecimento,
exportação de dados tratados, retenção automática ou dashboard nesta etapa.
