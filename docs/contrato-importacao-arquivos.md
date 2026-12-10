# Contrato de importação de arquivos — Primora ETL

> **Consolidação documental — 04/11/2026, sem mudança contratual.** As pendências de enriquecimento/auditoria no corpo v1.4 devem ser lidas por etapa: o CEP controlado já está descrito na [Etapa 3A](implementacao-etapa-3a.md), e a [auditoria detalhada](auditoria-detalhada.md) registra a evolução posterior. IBGE, revisão humana e dashboard completo seguem planejados. A transição DRF/Angular da [Etapa 4A](etapa-4a/README.md) e da [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) preserva este contrato; não comprova uma API REST implementada.

**Versão:** 1.4 | **Data:** 03/11/2026

**Estado:** importação bruta (Etapa 1), tratamento local, validação matemática e
auditoria por campo (Etapa 2) implementados. A Etapa 3A acrescenta consultas ViaCEP/
BrasilAPI controladas, desabilitadas por padrão. IBGE, revisão humana e dashboard
completo permanecem planejados.

## Objetivo e situação da entrega

Receber cadastros atuais e futuros em CSV, XLS, XLSX e JSON no esquema lógico de
11 colunas, preservando arquivo e dados originais. A amostra de 47 clientes fictícios
é uma referência, **não um limite** de registros ou localidades. A aplicação respeita
os limites operacionais configuráveis descritos abaixo.

Na Etapa 1 estão disponíveis autenticação, upload privado, pré-validação estrutural,
confirmação, persistência bruta no PostgreSQL e prévia. Na Etapa 2, o usuário inicia
separadamente o tratamento local com pandas, recebe alertas e consulta alterações
auditadas e indicadores por execução. Nesse perfil local nenhuma API é consultada. Detalhes, formatos
de datas e referências locais estão no [registro da Etapa 2](implementacao-etapa-2.md).

O perfil externo da [Etapa 3A](implementacao-etapa-3a.md) exige habilitação global
e solicitação explícita no comando administrativo. Só envia o CEP validado e mantém
o mesmo contrato de importação, os dados brutos e os resultados anteriores.

Este contrato consolida a especificação aprovada na `main` e o comportamento
existente em `dev-rodrigo`. Quando houver diferença, a implementação atual e o
requisito aprovado pendente são identificados explicitamente.

## 1. Esquema canônico de entrada

As 11 colunas são obrigatórias no arquivo, em qualquer ordem:

| Coluna | Tipo canônico previsto | Pode estar vazia na linha? | Uso no tratamento |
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
  qualidade por linha na pré-validação. Ao tratar na Etapa 2, ausências essenciais
  geram alertas sem excluir a linha. Arquivo sem registros é recusado explicitamente.
- Colunas adicionais e a ordem recebida são preservadas no bruto e nos metadados.
  Na Etapa 2, as colunas extras continuam no bruto e não são copiadas automaticamente
  para `ClienteTratado`.
- Na leitura bruta, os valores não recebem trim, mudança de caixa, limpeza ou validação cadastral.
  CSV mantém texto; Excel/JSON podem preservar tipos nativos nos campos que não
  são identificadores, conforme a seção 2. O tratamento posterior mantém o bruto
  intacto e audita os valores normalizados em estruturas separadas.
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

| Classe | Exemplo | Comportamento entregue | Pendente |
|---|---|---|---|
| Falha de arquivo | Corrompido, falso XLSX, conteúdo não tabular, limite excedido | Recusar estrutura/importação; quando salvo, conservar original privado com status inválido | Manter proteção em novas funcionalidades |
| Falha de esquema | Coluna ausente, cabeçalho duplicado, JSON sem objetos | Bloquear confirmação e informar o motivo | Normalização aprovada de cabeçalhos e contrato JSON alvo |
| Falha de linha/campo | CNPJ com DV incorreto, CEP vazio, telefone inválido, data impossível | Importar bruto; no tratamento, registrar alertas e manter todas as linhas | Enriquecimento e regras de revisão humana |
| Divergência semântica | Taguatinga Sul versus CEP que aponta Taguatinga Norte | Sem consulta/comparação externa; conservar detalhe geográfico local | Criar pendência diante de evidência externa, sem mudança silenciosa |
| Falha de fonte externa | Timeout ViaCEP, BrasilAPI ou IBGE | Nenhuma consulta externa nas Etapas 1 e 2 | Continuar com dados locais; registrar `nao_verificado`, não `inexistente` |
| Erro técnico na carga | Falha ao persistir registros | Desfazer todo o lote da execução afetada, preservar brutos/snapshots anteriores e registrar mensagem segura quando possível | Estender a garantia às integrações futuras |

Identificador numérico em Excel/JSON, tipo incompatível, número não finito ou
caractere não suportado é erro de leitura estrutural nesta etapa; difere de um
valor textual cadastral incorreto, que permanece bruto sem validação de qualidade.

## 5. CNPJ legado e alfanumérico — ADR-011

**Leitura bruta (Etapa 1):** CNPJ é preservado como texto no JSONB, inclusive zeros, letras,
máscara, caixa e espaços recebidos. Não há validação estrutural do CNPJ nem de DV.
Mesmo um texto com letra nas posições finais permanece bruto; não há alerta
cadastral ou bloqueio por esse motivo na Etapa 1.

**Tratamento local implementado na Etapa 2:**

- Guardar como texto `VARCHAR(14)` no tratado; nunca converter para inteiro.
- Remover somente máscara permitida, conservar zeros e converter letras para maiúsculas.
- Exigir 12 posições iniciais com A–Z ou 0–9 e duas posições finais com DVs numéricos.
- Calcular DV segundo a regra da Receita Federal para CNPJ alfanumérico,
  compatível com o legado numérico.
- Distinguir `estrutura_invalida`, `verificador_invalido` e `matematicamente_valido`.
  Validade matemática não prova existência nem situação cadastral.
- DV inválido não bloqueia o arquivo, não exclui a linha e não é corrigido por adivinhação.
- Não afirmar resultados da amostra sem teste reproduzível e conferência dos 47 valores.

O cálculo usa os valores ASCII menos 48 e módulo 11, conforme o
[manual técnico oficial](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/cnpj/manual-dv-cnpj.pdf).
Os estados persistidos são `valido` (matematicamente válido), `estrutura_invalida`,
`verificador_invalido` e `ausente`. Um CNPJ estruturalmente inválido que excede
14 caracteres fica nulo no tratado, com alerta; o valor original é conservado no
bruto e na auditoria, sem truncar. CNPJs fictícios com DV incorreto são mantidos.

Referência da especificação: [Receita Federal — CNPJ alfanumérico](https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico).
Ver também [decisões técnicas](decisoes-tecnicas.md) e [regras das nove colunas](etl-transformacao-demais-colunas.md).

## 6. Qualidade por coluna — entrega local e requisitos futuros

- Implementado: correções determinísticas locais com auditoria antes/depois/regra/versão.
  A única fonte nesta etapa são regras/referências locais versionadas.
- Planejado: divergências externas e ambiguidades para aprovação/rejeição humana.
- Bairro detalhado preservando Norte/Sul/I/II; agrupamento comercial de Águas Claras,
  Taguatinga, Guará, Vicente Pires e outras localidades, sem apagar o detalhe.
- Sem restringir cidade/UF a Brasília/DF em arquivos futuros.
- Implementado: datas tratadas em `DATE`, apresentação `DD/MM/AAAA` e horário da auditoria em
  `America/Sao_Paulo`. Isso não altera o valor bruto nem sua serialização atual.
- Nas regras `2.0.1`, datas com mês textual inglês/português inicial são aceitas
  explicitamente como `Mês D[D], AAAA`, incluindo `Aug 18, 2022` e `jul 21, 2022`.
  A vírgula é obrigatória, o ano tem quatro dígitos e o calendário é validado;
  ISO, formatos brasileiros e dia/mês português já suportados são preservados.
  A conversão usa `DATA_MES_NOME_INICIAL`; formatos anteriores mantêm
  `DATA_FORMATO_EXPLICITO`. Cada auditoria registra a versão executada.
  Ver [homologação e limites da correção](correcao-datas-etapa-2.md).
- CNPJ, CEP, telefone e `id_cliente` como texto, sem perda de zeros ou letras.
- Telefones válidos e inequívocos continuam persistidos em E.164. Nas telas, o
  tratado brasileiro aparece como `(61) 99999-1234` ou `(61) 3333-1234`; outros
  países usam apresentação internacional com DDI. Bruto e tratado são identificados
  separadamente, com acesso ao armazenado quando a máscara difere. Inválidos e
  incompletos permanecem literais; não há alteração de dados históricos. Ver
  [apresentação de telefones](apresentacao-telefones.md).
- Etapa 3A: enriquecimento de CEP/bairro com ViaCEP e BrasilAPI como alternativa,
  sob opt-in e limites. Conflitos são preservados com sugestões para revisão;
  preenchimento de bairro exige evidência específica e UF/cidade coerentes.
  Testes usam mocks; homologação real permanece pendente. IBGE é futuro.

A Etapa 2 aplica referências locais explícitas para UFs, grafias conhecidas de
cidades e equivalências geográficas. O agrupamento não afirma equivalência
administrativa entre bairro e região; fora de contexto confiável, preserva o nome.
CEP com formato válido permanece `formato_valido_nao_consultado`, sem comprovar existência.

Detalhamento: [nove colunas](etl-transformacao-demais-colunas.md),
[CEP e bairro](etl-transformacao-cep-bairro.md),
[hierarquia geográfica — ADR-010](adr-010-hierarquia-bairros-dashboard.md)
e [análise de validações](analise-validacoes.md).

## 7. Rastreabilidade, auditoria, idempotência e dashboard

**Importação (Etapa 1):** vínculo entre arquivo, hash, autor, upload, execução, horários,
status e posição/valores de cada registro bruto. Confirmar novamente o mesmo
`ArquivoImportado` não duplica a carga. Falha de persistência desfaz o lote e permite
nova tentativa. A confirmação da importação bruta continua idempotente após o tratamento.

Um novo upload, mesmo com bytes idênticos, cria outra entrada independente e pode
ser confirmado separadamente. Não há consolidação de clientes entre uploads.

**Tratamento e auditoria entregues na Etapa 2:**

- Cada tratamento tem `tipo=tratamento`, origem na importação bruta e versão de regras.
  Gera clientes, alertas e alterações próprios, sem modificar os registros brutos.
- A auditoria registra execução, registro bruto, cliente, campo, valor original,
  valor tratado, regra, versão e instante. Validação não implica alteração do valor.
- Reprocessamento explícito cria snapshot novo e conserva os anteriores. O formulário
  referencia a última execução vista; seu reenvio retorna a rodada já criada.
  Bloqueio transacional serializa solicitações concorrentes do mesmo arquivo.
- Resultados e indicadores pertencem à execução selecionada. Falha técnica desfaz
  todo o lote novo; alertas de qualidade não interrompem o tratamento.
- Bairro de agrupamento é derivado e persistido no snapshot para não reclassificar
  silenciosamente o histórico quando o dicionário mudar.

**Requisitos ainda planejados:**

- Estender a auditoria existente a propostas, fontes externas, usuário decisor
  e decisões humanas, mantendo arquivo, execução, linha, campo, valores,
  status, regra/versão e timestamps rastreáveis.
- Consolidação entre importações, quando necessária, exigirá política explícita;
  não somar execuções como se fossem novos clientes.
- Indicador de **cadastros** é contagem de linhas tratadas. **Empresas únicas** exige
  identidade confiável e não equivale automaticamente a CNPJ matematicamente válido.
- Indicadores de qualidade incluem linhas lidas/tratadas, alertas por campo,
  correções, pendências, CEP não encontrado, API indisponível, validade matemática
  de CNPJ e formatos importados.

Clientes tratados, alterações auditadas e resultados de validação estão disponíveis.
Revisão humana, fonte externa e dashboard analítico completo continuam pendentes.

## 8. Testes de aceite e cobertura

Os códigos da especificação aprovada foram preservados. A coluna de cobertura
distingue a entrega atual dos cenários futuros, sem atribuir execução a testes planejados.

| Código | Cenário e resultado aprovado | Cobertura atual |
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
| IMP-11 | CNPJ numérico com DV inválido mantém linha e gera alerta | Implementada na Etapa 2 |
| IMP-12 | CNPJ alfanumérico com DV correto é validado matematicamente | Implementada na Etapa 2 com vetor oficial independente |
| IMP-13 | Letra nos dois DVs gera estrutura inválida, sem parar lote | Implementada na Etapa 2 |
| IMP-14 | Arquivo perigoso, corrompido ou acima do limite é recusado | Cobertura das verificações estruturais e limites atuais, sem execução de conteúdo |
| IMP-15 | Falha ViaCEP/BrasilAPI mantém linha e identifica indisponibilidade | Implementada na Etapa 3A com mocks e limites; homologação real pendente |
| IMP-16 | Reprocessamento mantém histórico sem inflar indicadores | Snapshots e indicadores por execução implementados; consolidação entre uploads planejada |
| IMP-17 | Arquivo só com cabeçalho/sem linhas é informado como vazio | Implementada; sem criar registros fictícios |

O [registro da Etapa 1](implementacao-etapa-1.md) documenta seus 97 testes.
O [registro da Etapa 2](implementacao-etapa-2.md) reúne os resultados da regressão
e dos testes locais, de auditoria, concorrência e reprocessamento. Os cenários
futuros permanecem no [plano de testes](plano-de-testes.md).

## 9. Decisões adiadas e limites de escopo

- Implementar e testar normalização de cabeçalhos e o contrato JSON alvo aprovado.
- Versionar perfis para cabeçalhos alternativos, JSON aninhado e outras estruturas;
  mesclagem de múltiplas abas depende de contrato próprio. Selecionar uma aba já existe.
- Definir limite definitivo de upload após avaliação de memória/desempenho.
- Definir retenção/eliminação dos originais e volume máximo histórico.
- Aprovar catálogo de equivalências de bairros e vendedores.
- Implementar enriquecimento externo, revisão humana, dashboard completo e exportação.
- Planejar filas e hospedagem Render/Supabase em etapas próprias.


### Política de severidade do CNPJ — regras 2.0.2

Um CNPJ com estrutura válida e dígito verificador incompatível recebe `CNPJ_VERIFICADOR_INVALIDO` como alerta não bloqueante. O valor tratado permanece preservado, sem correção automática. Essa classificação permite que o registro siga como resolvido com alertas quando não houver outros bloqueios. Sequências repetidas e estruturas inválidas não são abrangidas por essa exceção.
