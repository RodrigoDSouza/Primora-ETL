# Registro de implementação — Etapa 2

> **Registro histórico — entrega de 29/10/2026.** As limitações de consultas externas abaixo pertencem ao perfil local desta etapa; o perfil opt-in posterior está na [Etapa 3A](implementacao-etapa-3a.md). Resultados e regras históricos permanecem preservados. A arquitetura DRF/Angular da [Etapa 4A](etapa-4a/README.md) e da [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) é uma evolução planejada.

**Data:** 29/10/2026 · **Branch:** `dev-rodrigo` · **Regras da entrega inicial:** `2.0.0`

Na homologação, as regras `2.0.1` acrescentaram mês textual inicial em inglês e
português. A [correção de datas](correcao-datas-etapa-2.md) registra os novos testes,
o reprocessamento explícito e a comparação das oito datas. Os resultados iniciais
`2.0.0` abaixo são históricos e não foram substituídos pelos resultados corrigidos.

A melhoria de [apresentação de telefones](apresentacao-telefones.md), de 03/11/2026,
acrescenta máscara nacional nas telas e conserva o E.164 persistido. Não altera
as regras `2.0.1`, os snapshots nem as evidências históricas desta entrega.

A Etapa 2 evolui a fundação existente. Não houve commit, push, merge, alteração
remota nem modificação do Pull Request #4. Os registros de implementação documentam
o que foi entregue; os documentos originais de planejamento continuam como
referência do sistema completo, incluindo recursos ainda futuros.

## Entrega

O proprietário de uma importação concluída pode iniciar o tratamento, consultar
o status, comparar valores brutos/tratados, examinar alertas por campo e alterações
auditadas e visualizar indicadores por execução. Todas as linhas são mantidas,
inclusive as inconsistentes. Não há consultas de rede, DNS ou APIs externas.

O arquivo original e `RegistroBruto` não são modificados. A qualidade cadastral
é independente de falha técnica: dados inválidos geram resultados de validação;
falha de persistência desfaz todos os resultados parciais da nova execução.

## Arquitetura

- `normalization.py`: funções de normalização/validação puras, sem ORM ou rede.
  pandas com `dtype=object` constrói a tabela e identifica duplicidades do lote.
- `reference_data.py`: referências locais pequenas e explícitas, versionadas junto
  com as regras; 27 UFs, grafias de capitais, meses e equivalências da ADR-010.
- `processing.py`: autorização, bloqueio, execução, persistência atômica, métricas
  e preparação da comparação para a interface. Inserções são feitas em lotes de 500.
- Views: formulários, autorização e paginação, sem manipulação direta de DataFrames.
- Templates: comparação de 25 registros por página, alertas, auditoria e histórico,
  mantendo escape HTML e CSRF.

As únicas dependências novas são `phonenumbers` e `email-validator` (com `idna`
e `dnspython` transitivos). O telefone usa metadados locais; a validação de e-mail
sempre chama `check_deliverability=False`, sem DNS. pandas e os demais componentes
da Etapa 1 foram aproveitados. Versões efetivas estão em `uv.lock`.

## Modelos e migration

`0002_tratamento_auditoria` acrescenta:

- **ExecucaoETL:** `tipo` (`importacao`/`tratamento`), `execucao_origem`,
  `versao_regras`, `metricas` e status `concluido_com_alertas`. Execuções existentes
  recebem o tipo `importacao`; não há recarga ou alteração dos registros brutos.
- **ClienteTratado:** execução, registro bruto, 11 informações tratadas,
  `bairro_agrupamento`, estados de CNPJ/CEP/qualidade e instante de processamento.
  `data_cadastro` é `DATE`; CNPJ é texto de até 14 posições, anulável.
  `bairro_informado` armazena o detalhe padronizado, também exposto pela propriedade
  `bairro_padronizado`.
- **AlteracaoAuditada:** cliente, execução, registro bruto, campo, valores original
  e tratado em JSONB, código/versão da regra e instante.
- **ResultadoValidacao:** cliente, execução, campo, código, resultado, severidade
  (`erro`, `alerta`, `info`) e mensagem.

```mermaid
erDiagram
    ARQUIVO_IMPORTADO ||--o{ EXECUCAO_IMPORTACAO : possui
    EXECUCAO_IMPORTACAO ||--o{ REGISTRO_BRUTO : preserva
    EXECUCAO_IMPORTACAO ||--o{ EXECUCAO_TRATAMENTO : origina
    EXECUCAO_TRATAMENTO ||--o{ CLIENTE_TRATADO : gera
    REGISTRO_BRUTO ||--o{ CLIENTE_TRATADO : referencia
    CLIENTE_TRATADO ||--o{ ALTERACAO_AUDITADA : possui
    CLIENTE_TRATADO ||--o{ RESULTADO_VALIDACAO : possui
```

Os dois tipos de execução são linhas de uma mesma tabela `ExecucaoETL`.
Há unicidade de cliente por `(execucao, registro_bruto)`, de evento por
cliente/campo/regra/versão e de validação por cliente/campo/regra. As relações usam
`PROTECT`; o Admin permite apenas inspeção dos novos modelos, assim como na Etapa 1.

## Regras locais entregues

| Campo | Tratamento e validação |
|---|---|
| `id_cliente` | Texto, trim externo, zeros preservados; ausências e IDs repetidos na execução geram alerta, sem exclusão |
| `razao_social` | Remoção de espaços externos e redundantes, sem substituir palavras ou siglas |
| `cnpj` | Máscara permitida `.`, `/`, `-`, espaços externos e maiúsculas ASCII; estrutura de 12 posições A–Z/0–9 e 2 DVs numéricos; módulo 11 oficial |
| `telefone` | DDI explícito ou brasileiro quando inequívoco, DDD e metadados locais; E.164 somente se os dígitos corresponderem exatamente, sem inserir nono dígito |
| `email` | Espaços externos, normalização Unicode/domínio IDN e sintaxe; parte local não é convertida indiscriminadamente para minúsculas; repetição gera apenas alerta |
| `bairro_informado` | Espaços e equivalências explícitas da ADR-010; detalhe Norte/Sul/I/II preservado e agrupamento derivado |
| `cep` | Remove apenas espaço, tabulação, ponto e hífen; exige 8 dígitos ASCII; ausente, zerado e formato inválido são estados distintos |
| `cidade` | Espaços e grafias conhecidas de capitais; municípios desconhecidos são preservados, sem presumir Brasília |
| `uf` | Sigla em maiúsculas ou nome completo convertido pela referência local das 27 UFs |
| `data_cadastro` | Formatos explícitos, `DATE`, sem inferência ou inversão silenciosa de dia/mês |
| `vendedor_responsavel` | Espaços corrigidos; novos vendedores aceitos. Dicionário de equivalências pessoais está vazio por não haver aliases aprovados |

Datas aceitas na entrega inicial `2.0.0`: `AAAA-MM-DD`, `DD/MM/AAAA`, `DD-MM-AAAA`, dia/mês português
abreviado ou completo/ano (por exemplo `02-fev-2026`) e datetime ISO sem fuso
produzido pelo leitor Excel. Formatos numéricos brasileiros usam dia primeiro,
explicitamente; ano com dois dígitos e formatos não suportados são sinalizados.
Datas impossíveis ficam nulas no tratado. A apresentação é `DD/MM/AAAA`.

Equivalências geográficas do DF exigem `uf=DF` e cidade Brasília ou ausente.
Exemplos: `Guará I` e `Guará II` mantêm o detalhe e agrupam em `Guará`;
`Águas Claras Norte/Sul` viram `Norte/Sul (Águas Claras)` e agrupam em `Águas Claras`;
`Taguatinga Norte/Sul` mantêm o detalhe e agrupam em `Taguatinga`. Sem equivalência,
o texto é preservado; não se infere subdivisão ou bairro por CEP. O agrupamento é
persistido no snapshot para manter o histórico estável quando o dicionário evoluir.

Campos não textuais incompatíveis, como objetos JSON no lugar de um nome, ficam
nulos no tratado com erro de qualidade e auditoria do valor recebido. CNPJ maior
que 14 posições também fica nulo, sem truncamento. CNPJs representáveis com DV
incorreto permanecem como recebidos após normalização da máscara, sem inventar DV.

O CNPJ segue o [manual oficial da Receita Federal/SERPRO](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/cnpj/manual-dv-cnpj.pdf):
valores ASCII menos 48 e módulo 11 em duas etapas. O teste usa o exemplo independente
`12ABC34501DE35`, além de vetores numéricos e casos inválidos. `valido` significa
**matematicamente válido**, sem afirmar existência, identidade ou situação cadastral.

## Auditoria e reprocessamento

Cada valor efetivamente normalizado gera evento com o original exato e o resultado,
código e versão. Conversões de data para `DATE` também são auditadas, mesmo quando
a representação JSON ISO é igual. O agrupamento é uma derivação auditada separada.
Uma validação sem mudança de valor gera alerta, sem inventar evento de alteração.

Política de execução:

1. A importação bruta concluída é a origem imutável de todas as rodadas.
2. Iniciar o tratamento novamente com a mesma versão retorna a execução concluída
   mais recente, quando não houve pedido explícito de reprocessamento.
3. **Reprocessar** exige a identificação da última execução vista pelo usuário e
   cria novo snapshot, preservando resultados e auditoria anteriores.
4. Reenvio do formulário antigo retorna a rodada já criada. `select_for_update`
   no arquivo serializa solicitações concorrentes; há restrição para execução ativa.
5. Clientes, auditorias e alertas da rodada nova são gravados em transação com
   savepoint. Falha desfaz o lote inteiro e registra execução falha com mensagem segura.
6. Indicadores e comparações são filtrados pela execução selecionada. Novo upload
   idêntico continua sendo outra entrada; não existe consolidação global de clientes.

O processamento é síncrono, sem fila nem progresso em tempo real. Não há aprovação
ou rejeição humana nesta versão.

## Indicadores

- Recebidos e tratados: contagem de registros desta execução.
- Registros com alertas: linhas com ao menos um resultado de severidade `alerta` ou `erro`.
- CNPJs: válidos matematicamente, inválidos (estrutura ou DV) e ausentes.
- CEPs com problemas: ausente, zerado ou formato inválido; validade estrutural não é existência postal.
- Datas inconsistentes: linhas com erro/alerta no campo de data, inclusive ausência/formato não suportado.
- Campos normalizados: pares distintos registro/campo entre as 11 entradas que
  tiveram normalização/conversão. A derivação `bairro_agrupamento` é auditada,
  mas não entra nesse indicador.

Categorias de campos diferentes podem se sobrepor e não devem ser somadas como
populações exclusivas. Os indicadores contam cadastros/linhas, não empresas únicas.

## Testes e verificações reais

**267 testes passaram em 39,41 segundos; zero falhas e zero ignorados.**

| Grupo | Resultado |
|---|---:|
| Regressão da Etapa 1: leitores, upload, autenticação, privacidade, JSONB e integridade | 97 passaram |
| Normalização e validação das 11 colunas, tipos, nulos, datas, IDN, CNPJ e referências | 138 passaram |
| Persistência, auditoria, métricas, reprocessamento, autorização e interface | 32 passaram |

A suíte integrada usa PostgreSQL real. Há testes com duas conexões concorrentes
para início/reprocessamento, inserção parcial real antes de falhar nos três modelos
novos, rollback completo, preservação do snapshot anterior, CSRF, XSS, paginação
e bloqueio de consultas DNS/rede. Os testes antigos não foram alterados.

Também passaram `manage.py check`, `makemigrations --check --dry-run`, Ruff check/
format e `git diff --check`. A migration foi aplicada no banco local. A tela
autenticada respondeu com HTTP 200; comparação e auditoria foram conferidas
visualmente em desktop e largura de 560 px, sem cortes. A coluna de alertas teve
o espaçamento ajustado, mantendo os espaços originais nas células de dados.

Comando executado:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .tools/pytest-stage2-full
```

## Resultado calculado da amostra do professor

O arquivo `clientes_distribuidora_vetor.csv` já estava importado na área privada,
com 47 linhas. Foi processado localmente com as regras `2.0.0`.

| Indicador | Resultado |
|---|---:|
| Registros recebidos / tratados | 47 / 47 |
| Registros com alertas | 47 |
| CNPJs matematicamente válidos | 0 |
| CNPJs com verificador inválido | 47 |
| CNPJs ausentes | 0 |
| CEPs estruturalmente válidos, não consultados | 31 |
| CEPs ausentes / zerados | 13 / 3 |
| CEPs com problemas, total | 16 |
| Datas em formato não suportado | 8 |
| Campos normalizados | 201 |
| Eventos de auditoria | 247 |
| Resultados de validação por campo | 76 |

Os 247 eventos incluem 201 campos de entrada normalizados/conversões e 46
derivações de agrupamento. As 8 datas foram sinalizadas por formato não suportado,
sem presumir interpretação alternativa. Nenhum registro foi excluído.

Após o tratamento, o SHA-256 do arquivo conferiu com o registrado, e a releitura
do original produziu dados iguais aos 47 registros brutos persistidos. Os 47
clientes tratados e suas auditorias foram conservados no banco local para consulta.
O arquivo privado e seus valores individuais não foram adicionados ao Git.

Esses resultados dizem respeito à amostra fictícia e às regras atuais. CNPJ com
DV incorreto não prova inexistência de empresa; CEP não foi consultado em fonte externa.

## Arquivos criados e alterados

Criados:

- `apps/etl/services/normalization.py`, `reference_data.py` e `processing.py`.
- `apps/etl/migrations/0002_tratamento_auditoria.py`.
- `apps/etl/management/__init__.py`, `management/commands/__init__.py` e
  `management/commands/tratar_importacao.py`.
- `templates/etl/processing.html`.
- `tests/test_normalization.py`, `tests/test_processing.py` e `tests/test_processing_access.py`.
- Este registro de implementação.

Alterados:

- `apps/etl/models.py`, `admin.py`, `forms.py`, `views.py`, `urls.py`.
- `apps/etl/services/imports.py`: confirmação repetida continua buscando a execução de importação.
- `templates/etl/detail.html`, `templates/base.html`, `templates/core/home.html`
  e `static/css/primora.css`.
- `pyproject.toml`, `uv.lock`, `README.md` e `docs/contrato-importacao-arquivos.md`.

## Executar no Windows e experimentar

Com `.env` existente preservado e Docker Desktop iniciado:

```powershell
uv sync --locked
docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:18080
```

Nesta máquina, o uv local também está em `.tools/uv.exe`; o Python do ambiente é
`.venv/Scripts/python.exe`. O PostgreSQL usa a porta 55432 no `.env` privado,
porque 5432 já estava ocupada; 18080 evita a reserva de 8000 pelo Windows.

Entre com seu usuário, abra a importação já confirmada e selecione
**Tratar dados / Consultar tratamento**. A amostra de 47 registros já tem resultado;
para outro arquivo, clique em **Iniciar tratamento**. Escolha uma execução do histórico
para comparar bruto/tratado e expandir a auditoria. **Reprocessar** cria nova rodada.

Alternativa administrativa local, usando o UUID da importação:

```powershell
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --reprocessar
```

O comando usa o proprietário registrado e imprime apenas status/identificação/
indicadores, sem expor os valores cadastrais. A interface web mantém autorização
por proprietário em cada rota.

## Limitações e Etapa 3

- Sem ViaCEP, BrasilAPI, IBGE, DNS, consulta cadastral de empresas ou enriquecimento externo.
- Sem coerência município/UF pelo IBGE; referência municipal cobre apenas grafias
  de capitais. Equivalências geográficas têm contexto e escopo explícitos.
- Telefones com ramal, prefixos de operadora ou sem DDD são preservados com alerta;
  não são completados automaticamente.
- Sem catálogo aprovado de equivalências pessoais de vendedores; nomes novos são aceitos.
- Sem formatos de data inferidos, correção de DV, preenchimento artificial de zeros
  ou redução arbitrária de subdivisões de bairro.
- Leitores da Etapa 1 continuam com os limites e contrato documentados; normalização
  de cabeçalhos e JSON homogêneo obrigatório ainda são pendências específicas.
- Sem filas, edição humana, exportação tratada, gráficos analíticos completos ou hospedagem.

Para a Etapa 3: integrar consultas externas com timeout/cache e mocks, criar sugestões
e revisão humana auditável e definir o dashboard completo com política de identidade
e consolidação. Essas funcionalidades não foram iniciadas nesta entrega.

Referências: [ADR-010](adr-010-hierarquia-bairros-dashboard.md),
[ADR-011 / regras das nove colunas](etl-transformacao-demais-colunas.md),
[contrato](contrato-importacao-arquivos.md),
[documentação phonenumbers](https://github.com/daviddrysdale/python-phonenumbers)
e [email-validator](https://github.com/JoshData/python-email-validator).

## Fontes, código e limites da fundamentação

Revisão bibliográfica em 30/10/2026, sem reexecutar a suíte ou alterar os números
da entrega inicial `2.0.0` e da homologação posterior.

| Assunto | Fonte | Aplicação e decisão interna |
|---|---|---|
| CNPJ | [Manual Receita/SERPRO — CNPJ-01](referencias-bibliograficas.md#cnpj-01) e [composição — CNPJ-02](referencias-bibliograficas.md#cnpj-02) | `calculate_cnpj_digits`/`_cnpj` e vetores oficiais em `test_normalization.py`; estados e preservação de inválidos são políticas locais |
| Tabela e duplicidades | [DataFrame](referencias-bibliograficas.md#pd-01) e [duplicated](referencias-bibliograficas.md#pd-02) | `normalize_records`; nenhuma linha descartada e contagem por execução definidas pelo Primora |
| Contatos | [phonenumbers](referencias-bibliograficas.md#val-01), [email-validator](referencias-bibliograficas.md#val-02) e [idna](referencias-bibliograficas.md#val-03) | `_phone`/`_email`; validação local, sem DNS, titularidade ou entregabilidade comprovada |
| Datas e Unicode | [datetime](referencias-bibliograficas.md#py-05), [re](referencias-bibliograficas.md#py-06), [Unicode](referencias-bibliograficas.md#py-07) e [DATE](referencias-bibliograficas.md#db-02) | Gramáticas, aliases e apresentação são políticas internas documentadas e testadas |
| Auditoria e snapshots | [ORM](referencias-bibliograficas.md#dj-02), [transações](referencias-bibliograficas.md#dj-04) e [JSONB](referencias-bibliograficas.md#db-01) | `processing.py` e novos modelos; reprocessamento e idempotência são desenho interno |
| Testes e análise estática | [pytest](referencias-bibliograficas.md#test-01), [pytest-django](referencias-bibliograficas.md#test-02), [Ruff](referencias-bibliograficas.md#test-03) e [xlwt](referencias-bibliograficas.md#test-04) | Testes sintéticos e regressões; fontes das ferramentas não substituem resultados medidos |

Referências geográficas locais e agrupamentos comerciais são curadoria interna da
ADR-010. [ViaCEP](referencias-bibliograficas.md#geo-01),
[BrasilAPI](referencias-bibliograficas.md#geo-02) e
[IBGE](referencias-bibliograficas.md#geo-03) continuam como integrações planejadas,
sem fundamentar uma alegação de existência postal ou coerência município/UF já verificada.
