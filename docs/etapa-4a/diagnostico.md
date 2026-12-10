# Diagnóstico comprovado da arquitetura atual

**Data:** 04/11/2026. **Apresentação informada:** 01/12/2026.
Este é um levantamento do checkout local; propostas futuras estão separadas em
[arquitetura-alvo](arquitetura-alvo.md). Nenhuma aplicação foi reorganizada.

**Escopo histórico:** o commit, as alterações locais e as verificações abaixo
registram a fotografia inicial da Etapa 4A. Não descrevem automaticamente o Git
da revisão posterior. Consulte o
[diagnóstico posterior](../arquitetura/diagnostico-atual.md) para a atualização
do checkout; a [arquitetura-alvo desta etapa](arquitetura-alvo.md) continua sendo
a referência principal para a evolução. A direção DRF + Angular foi consolidada
na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017),
sem implementação dessas tecnologias nesta revisão documental.

## Método e limites

Foram examinados os arquivos de `config/`, todas as aplicações de `apps/`, os
modelos e as cinco migrations do ETL, os serviços, views, forms, URLs, Admin,
templates, configuração dos testes, documentação, Compose e caminhos de dados.
A leitura de imports e definições Python complementou a inspeção das funções.
Não foram consultados uploads privados, credenciais, conteúdo do banco ou
provedores de CEP. A existência de uma migration no disco não prova sua
aplicação ao banco de desenvolvimento.

As conclusões sobre o funcionamento vêm do código e dos testes disponíveis.
Não se deduz desempenho em produção, cobertura percentual ou capacidade de
carga a partir da quantidade de testes. O estado observado é o commit local
`9dfbc32`, acrescido das mudanças locais descritas abaixo; não é apenas `HEAD`.

## Organização observada

| Local | Conteúdo efetivo | Implicação |
|---|---|---|
| `config/` | Settings únicos, URL raiz, WSGI e ASGI | Ainda não há divisão por ambientes; `config.settings` é o caminho de inicialização |
| `apps/core/` | Home pública e URLs de login/logout nativos | Autenticação por sessão Django; não existe serviço próprio de usuários |
| `apps/etl/` | Oito modelos, migrations, importação, tratamento, CEP e auditoria | Maior parte do domínio está em uma aplicação Django |
| `apps/dashboard/` | AppConfig e inicialização | Reserva, sem dashboard, modelos ou views próprios |
| `templates/` e `static/` | Onze templates HTML, Bootstrap CSS e CSS local | Interface renderizada no servidor; sem Angular ou build de frontend |
| `tests/` | Quinze arquivos `test_*.py`, fixtures sintéticas, testes parametrizados | Regressão substancial que deve acompanhar a evolução |
| `docs/` | Contratos, ADRs, propostas antigas e registros de entregas | Há documentos históricos de planejamento que não descrevem o estado atual |
| `data/` | README, amostra sintética e diretório privado ignorado | Originais não são recursos públicos nem código a mover automaticamente |
| Raiz | `manage.py`, `pyproject.toml`, `uv.lock`, `.python-version`, `.env.example`, `compose.yaml` | Inicialização assume a organização atual da raiz |

O [pyproject](../../pyproject.toml) solicita Python `>=3.12,<3.14`, Django
`>=5.2,<5.3` e pandas `>=2.2,<3`. O lock registra Django `5.2.18`, pandas
`2.3.3`, pytest `9.2.0` e pytest-django `4.14.0`. Essas são versões do checkout,
não uma recomendação para atualizar dependências. Não existem DRF,
`rest_framework` em `INSTALLED_APPS`, serializers REST, `package.json` ou
`angular.json` no código do projeto.

## Componentes atuais e dependências

```mermaid
flowchart TD
    B["Navegador: HTML e CSS"] --> URL["config.urls"]
    URL --> CORE["core: home e autenticação Django"]
    URL --> V["etl.views: upload e tratamento"]
    URL --> AV["etl.audit_views: histórico"]
    URL --> ADM["Django Admin somente leitura para o ETL"]
    V --> F["forms"]
    AV --> F
    F --> AH["audit_history: escopo e consultas"]
    AV --> AH
    V --> IMP["imports: recepção, pré-validação e confirmação"]
    V --> PROC["processing: orquestração transacional"]
    CLI["tratar_importacao: comando local"] --> PROC
    PROC --> N["normalization: pandas e regras locais"]
    N --> RD["readers e reference_data"]
    IMP --> RD
    PROC --> CEP["CEP lookup, clients e enrichment"]
    CEP --> EXT["ViaCEP e BrasilAPI opcionais"]
    IMP --> AU["audit: contexto e eventos"]
    PROC --> AU
    AU --> M["models: app etl"]
    IMP --> M
    PROC --> M
    AH --> M
    ADM --> M
    M --> PG["PostgreSQL"]
    M --> ST["storage privado e settings"]
```

Não foi observado ciclo direto nos imports internos examinados. Há acoplamentos
reais a considerar: `forms` consulta `audit_history`; `processing.comparison_row`
e `imports.preview_rows` fazem apresentação; `normalization` importa constantes
de `readers`, cujo `__init__` também carrega adaptadores de leitura e configuração.
Portanto, o núcleo de normalização não usa ORM/HTTP diretamente, mas sua cadeia
de imports ainda não é completamente independente da infraestrutura. Isso pode
ser reduzido depois, com testes, sem reescrever as regras para criar a API.

## Fluxo e fronteiras do domínio

`receive_upload` grava o original privado, metadados e evento de recebimento;
`prevalidate` verifica estrutura e seleção de aba; `confirm_import` persiste a
execução de importação e suas linhas brutas. `process_import` lê a importação
concluída e cria um snapshot tratado, com métricas, validações, alterações e
consulta postal opcional. Reprocessar cria outra execução, preservando as antigas.

| Camada lógica | Evidência atual | Estado |
|---|---|---|
| Landing | Original privado, hash e metadados de `ArquivoImportado` | Implementada |
| Bronze | `RegistroBruto` ligado à execução de importação | Implementada |
| Silver | `ClienteTratado`, `ResultadoValidacao`, `AlteracaoAuditada` e evidências de `ConsultaCEP` | Implementada |
| Gold | Agregações analíticas com política de seleção de snapshots | Futura; métricas operacionais não equivalem a um dashboard Gold completo |
| Transversal | `ExecucaoETL`, `EventoAuditoria`, autenticação e autorização | Implementada |

São camadas lógicas inspiradas no padrão Medalhão; o repositório não contém
Databricks, Spark, data lake ou data warehouse físico. O arquivo original
preserva bytes; o JSONB bruto preserva os valores tabulares usados pelo ETL.

## Modelos, migrations e integridade

Todos os modelos próprios estão em [models.py](../../apps/etl/models.py), com
label Django `etl`. Há 19 FKs, todas com `PROTECT`, sete `UniqueConstraint`,
duas `CheckConstraint` e dois índices explícitos para eventos de auditoria,
além de índices de campos/FKs. A autenticação usa o usuário padrão do Django,
referenciado por `settings.AUTH_USER_MODEL`; não há usuário customizado definido.

| Modelo | Relações ativas no código |
|---|---|
| `ArquivoImportado` | Usuário proprietário |
| `ExecucaoETL` | Arquivo, usuário e execução de origem opcional |
| `RegistroBruto` | Execução de importação |
| `ConsultaCEP` | Execução de tratamento |
| `ClienteTratado` | Execução, registro bruto, consulta CEP opcional |
| `AlteracaoAuditada` | Cliente, execução e bruto; antes/depois, regra e versão |
| `ResultadoValidacao` | Cliente e execução; severidade, resultado e detalhes |
| `EventoAuditoria` | Iniciador, decisor, arquivo, execução e evento de origem opcionais |

| Migration | Papel observado |
|---|---|
| `0001_initial` | Arquivo, execução, bruto e storage privado serializado |
| `0002_tratamento_auditoria` | Tipos/origem das execuções, snapshots, validações e alterações |
| `0003_consultas_cep` | Evidências postais e vínculos adicionais |
| `0004_evento_auditoria` | Eventos operacionais centralizados |
| `0005_detalhes_auditoria` | Causalidade, permissão global e contratos futuros de operação |

Renomear uma aplicação de domínio não é uma simples troca de pasta: labels,
tabelas, ContentTypes, permissões e referências de migrations precisam conservar
sua identidade. `0001_initial` importa `apps.etl.storage.PrivateUploadStorage`
e `private_upload_path`; os testes de migração usam `get_model("etl", ...)`.
Uma mudança física futura deve preservar esses caminhos e os nomes das migrations.

## Interface e segurança implementadas

Há três rotas de `core` (`/`, `/conta/entrar/`, `/conta/sair/`) e oito de `etl`,
montadas em `/importacoes/`: upload, detalhe, confirmação, original, comando web
de tratamento, resultados, histórico e detalhe de auditoria. `/admin/` é montado
separadamente. O código usa forms, redirects, mensagens e templates; essas
respostas ainda não constituem um contrato JSON REST.

As views protegem login e proprietário. A auditoria autoriza visão global somente
por `etl.view_all_audit`; essa permissão não libera o download ou processamento
de arquivos alheios. O storage rejeita URL pública e o download exige autorização.
Os eventos usam contexto confiável do servidor. A CLI não autentica operador
Django: usa o proprietário na autorização legada e mantém o iniciador humano
desconhecido. A API deverá preservar essas distinções, inclusive nulo, vazio e
campo/métrica histórica não registrada.

O lote usa transação externa e savepoint: falha parcial é desfeita e a falha
auditada é gravada após esse rollback; sucesso e evidência confirmam juntos.
Rollback externo, crash ou indisponibilidade do banco ainda podem impedir a
persistência. Consultas CEP limitadas ocorrem durante o tratamento síncrono e
seu lock. Não há fila de tarefas ou API assíncrona implementada.

## Infraestrutura e operação

[compose.yaml](../../compose.yaml) configura somente PostgreSQL `17-alpine`,
porta exposta em localhost, healthcheck e volume `postgres_data`. Não existe
container da aplicação, proxy, pipeline CI ou deploy público comprovado.
`manage.py` e os entrypoints WSGI/ASGI são os pontos de inicialização; os comandos
operacionais estão no README. Não há Dockerfile ou scripts de inicialização
versionados `.ps1`, `.sh` ou `.bat` neste projeto.

`BASE_DIR` em [settings.py](../../config/settings.py) determina `.env`, templates,
static, staticfiles e o padrão `data/private_uploads`. Mover `config/` para
`backend/` muda esse cálculo. Os arquivos guardados têm nomes relativos
`originais/...`; mudar a raiz física do storage pode tornar originais existentes
inacessíveis. Mover Compose para `infra/` também pode mudar o projeto, o volume
selecionado e a descoberta do `.env`. Os riscos e gates estão no
[plano de migração](migracao-e-equipe.md).

## Mudanças locais e documentação histórica

No início desta auditoria havia **17 arquivos rastreados modificados e 15 não
rastreados**, incluindo a auditoria detalhada, as migrations `0004`/`0005` e seus
testes. Não foram revertidos, movidos ou incorporados por commits. A referência
local `origin/dev-rodrigo` coincidia com `HEAD`, mas não foi feito fetch nem
consultada a publicação remota; isso não comprova o estado atual do GitHub.

Os documentos [arquitetura-proposta](../arquitetura-proposta.md),
[modelagem](../modelagem-dados-e-fluxo-etl.md) e [plano de testes](../plano-de-testes.md)
contêm propostas anteriores ou estados como “não implementado”. Devem ser lidos
como históricos junto aos registros de implementação recentes. O marco antigo
de entrega em 15/11 não foi apagado; a apresentação atual informada é 01/12 e a
conciliação dos marcos faz parte da revisão. A ADR-013 registra a diretriz
histórica de Templates. Na consolidação, a
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017)
substitui parcialmente essa diretriz para adotar DRF + Angular como alvo,
preservando Python/Django, regras no backend e Templates durante a transição.
Não houve instalação nem substituição de telas nesta revisão.

## Verificações desta etapa documental

- `manage.py check`: sem problemas identificados.
- `pytest --collect-only -q`: **591 casos coletados**, em 1,18 s; coleta não é execução.
- Última suíte completa registrada em [auditoria-detalhada](../auditoria-detalhada.md#arquivos-e-verificações): 591 passaram em 81,69 s, com PostgreSQL 16.15 temporário, na entrega anterior de 04/11/2026.
- A suíte funcional não foi reexecutada nesta tarefa; não há cobertura, benchmark, SLA ou deploy novo medido.

A checagem final de integridade desta entrega comparou SHA-256 dos 87 arquivos
não documentais acompanhados no início e confirmou que todos permaneceram
inalterados, incluindo fontes e arquivos locais novos anteriores a esta etapa.
Esse controle verifica preservação do checkout; não substitui testes do sistema
ou uma auditoria de todos os arquivos ignorados. Não foi consultado o estado das
migrations aplicadas no banco de desenvolvimento.
