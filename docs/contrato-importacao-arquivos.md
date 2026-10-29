# Contrato de importação de arquivos — Primora ETL

**Versão:** 1.1 | **Data:** 29/10/2026

**Estado:** importação bruta implementada na Etapa 1; requisitos aprovados para
tratamento, validação cadastral e auditoria por campo ainda planejados.

## Objetivo e situação da entrega

Receber cadastros atuais e futuros em CSV, XLS, XLSX e JSON no esquema lógico de
11 colunas, preservando arquivo e dados originais. A amostra de 47 clientes fictícios
é uma referência, **não um limite** de registros ou localidades. A aplicação respeita
os limites operacionais configuráveis descritos abaixo.

Na Etapa 1 estão disponíveis autenticação, upload privado, pré-validação estrutural,
confirmação, persistência bruta no PostgreSQL e prévia. Limpeza com pandas,
validação matemática de CNPJ, enriquecimento, revisão humana, auditoria de
alterações e dashboard são requisitos das próximas etapas.

Este contrato consolida a especificação aprovada na `main` e o comportamento
existente em `dev-rodrigo`. Quando houver diferença, a implementação atual e o
requisito aprovado pendente são identificados explicitamente.

## 1. Esquema canônico de entrada

As 11 colunas são obrigatórias no arquivo, em qualquer ordem:

| Coluna | Tipo canônico previsto | Pode estar vazia na linha? | Uso no tratamento planejado |
|---|---|---|---|
| `id_cliente` | texto | Sim | Identificação dentro do lote; alerta se ausente |
| `razao_social` | texto | Sim | Nome do cliente; alerta de qualidade se ausente |
| `cnpj` | texto | Sim | Identificador numérico ou alfanumérico; alerta se ausente/inválido |
| `telefone` | texto | Sim | Contato |
| `email` | texto | Sim | Contato |
| `bairro_informado` | texto | Sim | Normalização, CEP e agrupamento |
| `cep` | texto | Sim | Consulta postal |
| `cidade` | texto | Sim | Município / IBGE |
| `uf` | texto | Sim | Unidade federativa / IBGE |
| `data_cadastro` | texto na entrada | Sim | Data brasileira; alerta se ausente/inválida |
| `vendedor_responsavel` | texto | Sim | Responsável pelo cadastro |

### Implementado na Etapa 1

- Nomes de cabeçalho devem corresponder **exatamente** aos nomes canônicos,
  diferenciando maiúsculas/minúsculas e sem retirar espaços externos.
- Cabeçalhos vazios (`""`), duplicados exatos ou colunas obrigatórias ausentes
  recusam a estrutura. Não há dedução de nomes por IA ou correspondência aproximada.
- Campos vazios e registros inteiramente vazios são preservados, sem alertas de
  qualidade por linha nesta etapa. Arquivo sem registros é recusado explicitamente.
- Colunas adicionais e a ordem recebida são preservadas no bruto e nos metadados.
  Não há tabelas tratadas nas quais essas colunas possam ser incluídas automaticamente.
- Os valores não recebem trim, mudança de caixa, limpeza ou validação cadastral.
  CSV mantém texto; Excel/JSON podem preservar tipos nativos nos campos que não
  são identificadores, conforme a seção 2.
- `numero_linha` é a posição do registro, a partir de 1 após o cabeçalho; não é a
  linha física de um CSV com campos multilinha.

### Requisito aprovado pendente: normalização de cabeçalhos

Remover somente espaços externos e BOM do cabeçalho, comparar sem diferenciar
maiúsculas/minúsculas por convenção explícita e recusar duplicados **depois dessa
normalização**. A leitura atual já remove o BOM inicial de arquivos UTF-8 CSV/JSON,
mas não normaliza cada cabeçalho. Até essa regra ser implementada, use os nomes
exatos acima. Perfis versionados de mapeamento poderão flexibilizar o esquema no
futuro, sem deduções silenciosas.

## 2. Contrato por formato

### CSV `.csv` — implementado

- UTF-8 com ou sem BOM; Windows-1252 como alternativa. Falhas de decodificação
  são apresentadas com mensagem segura.
- Separador padrão `;`, com seleção explícita de `,` no formulário. Não há detecção
  automática de delimitador.
- A biblioteca padrão `csv` verifica o cabeçalho e o comprimento dos registros;
  pandas tabulariza com `dtype=object`, equivalente à estratégia aprovada de
  preservar texto, sem exigir o uso direto de `read_csv`.
- Todos os valores permanecem texto, inclusive zeros, letras de CNPJ, espaços,
  `NA`, campos vazios e valores que começam com `=`.
- Linha física em branco gera registro com campos vazios. Quantidade de campos
  diferente do cabeçalho recusa o arquivo inteiro, sem truncar ou descartar linhas.
- Conteúdo binário renomeado para CSV é recusado.

### Excel `.xls` e `.xlsx` — implementado

- XLS é lido com xlrd; XLSX com openpyxl; pandas representa os dados tabulares.
  O conteúdo deve corresponder ao formato e a planilha deve ser tabular.
- Havendo várias abas, o usuário escolhe **uma** antes de confirmar. Não há escolha
  automática nem mesclagem de abas. A aba não pode ser alterada após a importação.
- `id_cliente`, `cnpj`, `telefone` e `cep` devem estar em células de **texto** ou
  vazias. Identificadores numéricos são recusados mesmo com máscara visual `0000`:
  zeros perdidos na origem não são reconstruídos.
- Células vazias viram `null`. Datas/horas nativas são serializadas em ISO no JSONB;
  outros valores suportados permanecem nos tipos lidos. O original conserva os bytes.
- Fórmulas XLSX são preservadas como expressões textuais, sem cálculo; fórmulas
  sem representação textual são recusadas. XLS usa os valores armazenados pela
  aplicação de origem; xlrd não calcula fórmulas. O original conserva as expressões.
- Macros nunca são executadas. XLSX com projeto VBA, criptografia, ZIP/XML malformado,
  coordenadas excessivas ou expansão acima do limite é recusado.

A sinalização de confiança nos valores de fórmulas, prevista na especificação,
não significa que o resultado calculado seja validado hoje: a Etapa 1 usa a política
conservadora descrita acima, sem calcular ou confiar em resultados externos.

### JSON `.json` — implementação atual e contrato alvo aprovado

**Implementado:** UTF-8 com ou sem BOM, contendo um array não vazio de objetos.
Listas de listas, objeto na raiz e JSON Lines são recusados. A biblioteca padrão
`json` valida a estrutura e pandas tabulariza os registros.

- As colunas são a união das chaves, na ordem de primeira ocorrência. As 11 colunas
  precisam existir nessa união; chave ausente em uma linha vira `null`.
- Chaves duplicadas, números não finitos e Unicode incompatível com JSONB são recusados.
- `null`, texto vazio e tipos JSON são preservados. O leitor também conserva objetos
  e listas aninhados em campos que não são identificadores, inclusive colunas extras,
  sem expandi-los em novas colunas.
- `id_cliente`, `cnpj`, `telefone` e `cep` devem ser texto ou `null`. Números nesses
  campos são recusados para proteger zeros e letras.

**Requisito aprovado pendente:** exigir objetos homogêneos com o esquema das
11 colunas e estrutura plana; estruturas aninhadas dependerão de versão explícita.
O leitor atual ainda aceita união de chaves e valores aninhados. Para seguir o
contrato alvo, envie objetos homogêneos e planos; essa restrição ainda não é imposta
integralmente pelo código. A consolidação documental não muda o leitor.

Exemplo compatível com o formato atual e o contrato alvo:

```json
[
  {
    "id_cliente": "CLI0001",
    "razao_social": "Empresa Exemplo",
    "cnpj": "00.000.000/0001-00",
    "telefone": "(61) 3000-0000",
    "email": "contato@example.invalid",
    "bairro_informado": "Águas Claras",
    "cep": "71926-750",
    "cidade": "Brasília",
    "uf": "DF",
    "data_cadastro": "2023-06-21",
    "vendedor_responsavel": "Responsável Exemplo"
  }
]
```

Exemplo fictício, sem validação cadastral ou consulta a serviços externos.

## 3. Pré-validação, confirmação e segurança — implementado

1. Exigir sessão autenticada, autorização por proprietário e CSRF nas operações POST.
2. Receber um arquivo por envio, verificando extensão permitida e tamanho. Arquivos
   vazios, extensões não permitidas e tamanho excedido são recusados antes de salvar.
3. Armazenar o original em área privada, com nome interno aleatório, SHA-256,
   tamanho, usuário e horário; o nome enviado é apenas metadado, nunca caminho público.
4. Inspecionar conteúdo e estrutura, incluindo cabeçalhos, colunas extras/faltantes,
   duplicatas, linhas, abas e limites de leitura. A primeira linha é o cabeçalho;
   não há detecção automática de cabeçalhos deslocados.
5. Exibir o **resumo estrutural antes da confirmação**, solicitando escolha de aba
   quando necessário. Erro de conteúdo/esquema bloqueia a importação; o original já
   salvo pode permanecer privado com status inválido e mensagem segura.
6. Confirmar por POST: verificar novamente SHA-256 e tamanho, reler o original e
   gravar `ExecucaoETL` e todos os `RegistroBruto` em transação. Antes da confirmação
   não há execução nem registros brutos para esse upload.
7. Após importar, exibir **prévia de até 20 registros**, com escape HTML automático.
   O original é baixado como anexo binário pelo proprietário, sem URL de mídia pública.

Planilhas têm inspeção ZIP/XML e limites contra expansão excessiva; nenhum conteúdo
é executado. Erros conhecidos recebem mensagens seguras, sem credenciais, caminhos
internos ou stack traces na interface. `.env`, uploads e dados privados ficam fora
do Git. No desenvolvimento local, `DEBUG` continua uma configuração de diagnóstico;
produção/hospedagem exigirá configuração própria, fora desta etapa.

O arquivo original conserva a representação exata. JSONB preserva os valores
tabulares conforme estas regras, não a formatação JSON, ordem interna de chaves,
sintaxe CSV, tipos Excel ou expressões XLS. Administradores autorizados podem
inspecionar arquivos, execuções e registros no Admin, sem editá-los ou excluí-los;
as telas comuns isolam os dados por usuário.

### Limites configuráveis atuais

| Variável | Padrão |
|---|---:|
| `ETL_MAX_UPLOAD_BYTES` | 10 MiB (10.485.760 bytes) |
| `ETL_MAX_ROWS` | 50.000 registros |
| `ETL_MAX_COLUMNS` | 200 colunas |
| `ETL_MAX_CELLS` | 2.000.000 células |
| `ETL_MAX_EXPANDED_BYTES` | 50 MiB de XLSX descompactado |

A leitura é síncrona e limitada em memória. Os limites são operacionais e não
restringem a base à amostra de 47 clientes. O dimensionamento definitivo depende
de avaliação específica de memória/desempenho; testes de rejeição por limite não
equivalem a um benchmark de capacidade.

## 4. Erros estruturais e inconsistências de dados

| Classe | Exemplo | Etapa 1 | Requisito das próximas etapas |
|---|---|---|---|
| Falha de arquivo | Corrompido, falso XLSX, conteúdo não tabular, limite excedido | Recusar estrutura/importação; quando salvo, conservar original privado com status inválido | Manter proteção e tratamento seguro |
| Falha de esquema | Coluna ausente, cabeçalho duplicado, JSON sem objetos | Bloquear confirmação e informar o motivo | Aplicar também normalização aprovada de cabeçalhos e contrato JSON alvo |
| Falha de linha/campo | CNPJ com DV incorreto, CEP vazio, telefone inválido, data impossível | Preservar valor e linha sem validar qualidade | Registrar alertas, manter linha e processar outros campos |
| Divergência semântica | Taguatinga Sul versus CEP que aponta Taguatinga Norte | Preservar o recebido; não consultar nem comparar | Criar pendência, sem mudança silenciosa |
| Falha de fonte externa | Timeout ViaCEP, BrasilAPI ou IBGE | Não há consultas externas | Continuar com dados locais; registrar `nao_verificado`, não `inexistente` |
| Erro técnico na carga | Falha ao persistir registros | Desfazer lote bruto, registrar execução falha e mensagem segura quando possível | Evitar resultados parciais incoerentes também no tratamento |

Identificador numérico em Excel/JSON, tipo incompatível, número não finito ou
caractere não suportado é erro de leitura estrutural nesta etapa; difere de um
valor textual cadastral incorreto, que permanece bruto sem validação de qualidade.

## 5. CNPJ legado e alfanumérico — ADR-011

**Implementado:** CNPJ é preservado como texto no JSONB, inclusive zeros, letras,
máscara, caixa e espaços recebidos. Não há validação estrutural do CNPJ nem de DV.
Mesmo um texto com letra nas posições finais permanece bruto; não há alerta
cadastral ou bloqueio por esse motivo na Etapa 1.

**Regras aprovadas para o tratamento, ainda não implementadas:**

- Guardar como texto `VARCHAR(14)` no tratado; nunca converter para inteiro.
- Remover somente máscara permitida, conservar zeros e converter letras para maiúsculas.
- Exigir 12 posições iniciais com A–Z ou 0–9 e duas posições finais com DVs numéricos.
- Calcular DV segundo a regra da Receita Federal para CNPJ alfanumérico,
  compatível com o legado numérico.
- Distinguir `estrutura_invalida`, `verificador_invalido` e `matematicamente_valido`.
  Validade matemática não prova existência nem situação cadastral.
- DV inválido não bloqueia o arquivo, não exclui a linha e não é corrigido por adivinhação.
- Não afirmar resultados da amostra sem teste reproduzível e conferência dos 47 valores.

Referência da especificação: [Receita Federal — CNPJ alfanumérico](https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico).
Ver também [decisões técnicas](decisoes-tecnicas.md) e [regras das nove colunas](etl-transformacao-demais-colunas.md).

## 6. Qualidade por coluna — requisitos aprovados, planejados

- Correções determinísticas automáticas com auditoria antes/depois/regra/fonte.
- Divergências externas e ambiguidades para aprovação/rejeição.
- Bairro detalhado preservando Norte/Sul/I/II; agrupamento comercial de Águas Claras,
  Taguatinga, Guará, Vicente Pires e outras localidades, sem apagar o detalhe.
- Sem restringir cidade/UF a Brasília/DF em arquivos futuros.
- Datas tratadas em `DATE`, apresentação `DD/MM/AAAA` e horário da auditoria em
  `America/Sao_Paulo`. Isso não altera o valor bruto nem sua serialização atual.
- CNPJ, CEP, telefone e `id_cliente` como texto, sem perda de zeros ou letras.
- Enriquecimento de CEP/bairro com ViaCEP, BrasilAPI como alternativa e coerência
  geográfica; conflitos não são sobrescritos silenciosamente. Integrações usam mocks nos testes.

Detalhamento: [nove colunas](etl-transformacao-demais-colunas.md),
[CEP e bairro](etl-transformacao-cep-bairro.md),
[hierarquia geográfica — ADR-010](adr-010-hierarquia-bairros-dashboard.md)
e [análise de validações](analise-validacoes.md).

## 7. Rastreabilidade, auditoria, idempotência e dashboard

**Implementado:** vínculo entre arquivo, hash, autor, upload, execução, horários,
status e posição/valores de cada registro bruto. Confirmar novamente o mesmo
`ArquivoImportado` não duplica a carga. Falha de persistência desfaz o lote e permite
nova tentativa; após conclusão não há reprocessamento pela interface atual.

Um novo upload, mesmo com bytes idênticos, cria outra entrada independente e pode
ser confirmado separadamente. A Etapa 1 não consolida clientes entre uploads.

**Requisitos aprovados para as próximas etapas:**

- Rastrear arquivo, execução, linha, campo, original, normalizado, status,
  regra/versão, fonte, usuário decisor e timestamps em auditoria por alteração.
- Reprocessamento intencional gera nova execução rastreada. A visão principal
  deve filtrar execução ou seguir política explícita de consolidação, sem somar
  execuções como se fossem novos clientes.
- Indicador de **cadastros** é contagem de linhas tratadas. **Empresas únicas** exige
  identidade confiável e não equivale automaticamente a CNPJ matematicamente válido.
- Indicadores de qualidade incluem linhas lidas/tratadas, alertas por campo,
  correções, pendências, CEP não encontrado, API indisponível, validade matemática
  de CNPJ e formatos importados.

Rastreabilidade da entrada não equivale à auditoria por campo: modelos de clientes
tratados, alterações auditadas, revisão humana e dashboard ainda não estão disponíveis.

## 8. Testes de aceite e cobertura

Os códigos da especificação aprovada foram preservados. A coluna de cobertura
distingue a entrega atual dos cenários futuros, sem atribuir execução a testes planejados.

| Código | Cenário e resultado aprovado | Cobertura na Etapa 1 |
|---|---|---|
| IMP-01 | CSV `;`, 11 cabeçalhos em qualquer ordem, leitura como texto | Implementada para nomes exatos |
| IMP-02 | CSV `,` configurado explicitamente | Implementada |
| IMP-03 | XLS/XLSX com uma aba, sem perder zeros ou letras | Implementada com identificadores em células de texto |
| IMP-04 | XLSX com múltiplas abas solicita seleção | Implementada |
| IMP-05 | JSON array com colunas equivalentes produz o mesmo resultado lógico do CSV | Implementada para dados compatíveis; homogeneidade/estrutura plana obrigatórias ainda pendentes |
| IMP-06 | JSON inválido ou não tabular é recusado com motivo | Implementada; restrição de valores aninhados pertence ao contrato alvo pendente |
| IMP-07 | Coluna obrigatória ausente bloqueia importação e lista faltantes | Implementada |
| IMP-08 | Coluna extra preservada e informada | Implementada |
| IMP-09 | Cabeçalho duplicado bloqueia até correção | Implementada para duplicados exatos; após normalização ainda pendente |
| IMP-10 | Colunas em ordem diferente são aceitas | Implementada |
| IMP-11 | CNPJ numérico com DV inválido mantém linha e gera alerta | Preservação textual disponível; validação/alerta planejados |
| IMP-12 | CNPJ alfanumérico com DV correto é validado matematicamente | Preservação textual disponível; cálculo de DV planejado |
| IMP-13 | Letra nos dois DVs gera estrutura inválida, sem parar lote | Preservação textual disponível; sinalização planejada |
| IMP-14 | Arquivo perigoso, corrompido ou acima do limite é recusado | Cobertura das verificações estruturais e limites atuais, sem execução de conteúdo |
| IMP-15 | Falha ViaCEP/BrasilAPI mantém linha e identifica indisponibilidade | Planejada; sem integração externa nesta etapa |
| IMP-16 | Reprocessamento mantém histórico sem inflar indicadores | Confirmação repetida idempotente coberta; reprocessamento/consolidação/indicadores planejados |
| IMP-17 | Arquivo só com cabeçalho/sem linhas é informado como vazio | Implementada; sem criar registros fictícios |

O [registro da Etapa 1](implementacao-etapa-1.md) documenta a execução anterior de
97 testes, com PostgreSQL real, incluindo integridade, autorização, CSRF, escape
HTML, rollback e JSONB. Esta resolução documental de conflitos não reexecuta a suíte.
Os cenários futuros permanecem no [plano de testes](plano-de-testes.md).

## 9. Decisões adiadas e limites de escopo

- Implementar e testar normalização de cabeçalhos e o contrato JSON alvo aprovado.
- Versionar perfis para cabeçalhos alternativos, JSON aninhado e outras estruturas;
  mesclagem de múltiplas abas depende de contrato próprio. Selecionar uma aba já existe.
- Definir limite definitivo de upload após avaliação de memória/desempenho.
- Definir retenção/eliminação dos originais e volume máximo histórico.
- Aprovar catálogo de equivalências de bairros e vendedores.
- Implementar tratamento, auditoria por campo, revisão, dashboard e exportação.
- Planejar filas e hospedagem Render/Supabase em etapas próprias.
