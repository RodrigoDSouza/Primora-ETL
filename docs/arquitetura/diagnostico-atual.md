# Diagnóstico atual do Primora ETL

**Revisão:** 04/11/2026. **Apresentação:** 01/12/2026.

**Nota temporal — implementação posterior 4B:** este diagnóstico conserva a
fotografia anterior à API. A [Etapa 4B](../etapa-4b-api-rest.md) acrescenta DRF e
consultas de leitura em `apps/api/`, sem mover o Django, os modelos ou as
migrations. As descrições de ausência de DRF/API e os resultados abaixo pertencem
ao levantamento original; contratos e verificações posteriores estão no registro
de 4B. Angular, filas, IA no produto e deploy continuam futuros.

O projeto já é um monólito Django com serviços de ETL, persistência PostgreSQL,
interface por Templates e auditoria detalhada. A evolução deve envolver esses
serviços com contratos REST e substituir a interface por etapas. API REST,
Angular, processamento em fila e IA no produto ainda não estão implementados.

Este documento complementa o [diagnóstico principal da Etapa 4A](../etapa-4a/diagnostico.md).
A [arquitetura-alvo principal](../etapa-4a/arquitetura-alvo.md) orienta a evolução,
cuja adoção incremental está registrada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
O [detalhamento desta pasta](arquitetura-alvo.md) conserva as análises adicionais.

As verificações, contagens e estados Git abaixo são evidências datadas da
elaboração original destes oito documentos em 04/11/2026. A consolidação
documental posterior preserva esses resultados; não representa nova execução
de check, coleta ou suíte, nem um novo levantamento do checkout.

## Evidências, Git e limites da análise

Foram conferidos `config/`, as três aplicações, modelos, migrations, imports dos
serviços, views/forms/URLs/Admin, templates, testes, Compose, dependências e
documentação. Não foram lidos uploads privados ou credenciais, nem consultados
dados, estado das migrations aplicadas ou provedores de CEP.

| Verificação de 04/11/2026 | Resultado e alcance |
|---|---|
| `git status --short --branch`, antes destes documentos | Checkout limpo na branch existente `dev-rodrigo`; nenhum arquivo modificado ou não rastreado naquele momento |
| `git log` | `HEAD` em `6d6aaa8`, `feat: implementa auditoria detalhada de operacoes e alteracoes`; o commit anterior `12b8f21` contém planejamento arquitetural |
| `git rev-list --left-right --count HEAD...@{upstream}` | `0 0` em relação à referência **local** `origin/dev-rodrigo`; sem fetch, isso não comprova o estado atual do servidor remoto |
| `manage.py check` | Sem problemas identificados, observado pela coordenação nesta revisão |
| `pytest --collect-only -q` | **591 casos coletados em 0,95 s**, observado pela coordenação; coleta não executa a suíte |
| Suíte completa mais recente documentada | [Auditoria detalhada](../auditoria-detalhada.md#arquivos-e-verificações): 591 passaram em 81,69 s com PostgreSQL 16.15 temporário; resultado anterior desta data, não nova execução nem homologação PostgreSQL 17 |

A menção anterior a 17 arquivos modificados e 15 não rastreados descreve outra
fotografia do checkout; não é o estado inicial desta revisão. Nenhuma operação
de escrita no Git integra esta tarefa. Os documentos antigos são preservados.
A coordenação comparou SHA-256 dos 111 arquivos preexistentes não ignorados e
confirmou que todos permaneceram inalterados, inclusive código, models,
migrations e documentação anterior. Esse controle não audita arquivos ignorados.

## Estrutura real

```text
Primora-ETL/
├── manage.py
├── config/                    settings.py, urls.py, wsgi.py, asgi.py
├── apps/
│   ├── core/                  home e autenticação nativa
│   ├── etl/                   domínio e persistência atuais
│   │   ├── migrations/        0001 a 0005
│   │   ├── services/          readers, imports, normalization, processing,
│   │   │                      audit, audit_history, cep e cep_enrichment
│   │   ├── management/commands/tratar_importacao.py
│   │   ├── templatetags/      apresentação
│   │   └── models.py, views.py, audit_views.py, forms.py, admin.py, storage.py
│   └── dashboard/             AppConfig; sem dashboard implementado
├── templates/                 base, core, registration e etl
├── static/                    CSS local
├── tests/                     15 arquivos test_*.py e fixtures
├── docs/                      contratos, entregas, decisões e planos anteriores
├── data/                      README, samples/clientes_exemplo.csv
│                              e private_uploads/ ignorado pelo Git
├── compose.yaml               somente PostgreSQL
├── pyproject.toml, uv.lock, .python-version
└── .env.example, .gitignore, README.md
```

Há ainda ambiente virtual, caches e ferramentas locais ignorados. O conteúdo
privado de `data/` não foi inventariado. Não há `frontend/`, `backend/` ou
`infra/` implementados, Dockerfile da aplicação, workflow de CI, `package.json`,
`angular.json` ou scripts versionados `.ps1`/`.sh`/`.bat` de inicialização.

## Componentes e dependências atuais

```mermaid
flowchart TD
    B["Navegador: Templates, Bootstrap e CSS"] --> U["config.urls"]
    U --> C["core: home, LoginView e LogoutView"]
    U --> V["etl.views: importação e tratamento"]
    U --> AV["etl.audit_views: histórico e execução"]
    U --> AD["Admin: consulta do ETL"]
    V --> F["forms"]
    AV --> F
    F --> Q["audit_history: escopo e consultas"]
    AV --> Q
    V --> I["imports: recepção, pré-validação, confirmação"]
    V --> P["processing: transações e snapshots"]
    CLI["CLI tratar_importacao"] --> P
    I --> R["readers: CSV, JSON, XLS e XLSX"]
    P --> N["normalization: pandas e validações locais"]
    N --> R
    N --> REF["reference_data"]
    P --> CEP["CEP: lookup, clients e enrichment"]
    CEP --> EX["ViaCEP e BrasilAPI: opcionais"]
    I --> A["audit: contexto e eventos"]
    P --> A
    I --> M["8 modelos, app label etl"]
    P --> M
    A --> M
    Q --> M
    AD --> M
    M --> DB["PostgreSQL"]
    M --> S["storage privado e settings"]
```

As principais fronteiras estão em [imports.py](../../apps/etl/services/imports.py),
[processing.py](../../apps/etl/services/processing.py),
[normalization.py](../../apps/etl/services/normalization.py) e
[audit.py](../../apps/etl/services/audit.py). As regras locais usam pandas,
`phonenumbers`, `email-validator` e referências estáticas. Leitores usam
`openpyxl`, `xlrd` e `defusedxml`; os clientes postais usam `urllib`.

Não foi observado ciclo direto nos imports examinados. Há acoplamentos a
preservar na primeira API: `forms` importa consultas de `audit_history`;
`normalization` obtém constantes de `readers`, cujo pacote carrega adaptadores e
settings; `preview_rows` e `comparison_row` misturam serviços e apresentação.
Normalização não acessa ORM ou HTTP diretamente, mas sua cadeia de imports ainda
não é completamente independente da infraestrutura. Não é necessário reescrever
essas regras para expor os casos de uso existentes.

## Modelos, relacionamentos e migrations

Os oito modelos próprios ficam em [models.py](../../apps/etl/models.py), todos
sob o label `etl`. São **19 ForeignKeys**, todas com `PROTECT`, sete restrições
de unicidade e duas de verificação. O usuário é o padrão Django, referenciado
por `settings.AUTH_USER_MODEL`. `core` e `dashboard` não definem modelos próprios.

| Modelo | Relacionamentos ativos | Responsabilidade |
|---|---|---|
| `ArquivoImportado` | Usuário proprietário | Original privado, hash, formato, pré-validação e metadados |
| `ExecucaoETL` | Arquivo, usuário, execução de origem opcional | Importação/tratamento, estado, versão de regras e métricas |
| `RegistroBruto` | Execução | Linha numerada e valores originais JSONB |
| `ConsultaCEP` | Execução | Evidência postal sanitizada e tentativas por snapshot |
| `ClienteTratado` | Execução, bruto, consulta CEP opcional | Valores tratados e classificação de qualidade |
| `AlteracaoAuditada` | Cliente, execução e bruto | Antes/depois por campo, regra e versão |
| `ResultadoValidacao` | Cliente e execução | Resultado, severidade e detalhes das regras |
| `EventoAuditoria` | Iniciador e decisor, arquivo, execução e evento de origem opcionais | Contexto da operação, causalidade, resultado e metadados técnicos |

A cadeia de migrations é `0001_initial` → `0002_tratamento_auditoria` →
`0003_consultas_cep` → `0004_evento_auditoria` → `0005_detalhes_auditoria`.
`0001`, `0002` e `0004` também dependem de `AUTH_USER_MODEL` via
`swappable_dependency`. As migrations cobrem, respectivamente, Bronze/storage,
Silver/alterações/validações, evidência postal, eventos e detalhamento/permissões
da auditoria. Arquivo existente não comprova migration aplicada no banco.

`0001_initial` serializa `apps.etl.storage.PrivateUploadStorage` e
`private_upload_path`; os testes de migração usam o label `etl`. Renomear apps
ou esses caminhos afeta migrations históricas, tabelas, ContentTypes e permissões.
Os modelos não devem ser distribuídos automaticamente pelos módulos futuros.

## Fluxo implementado e Arquitetura Medalhão

1. `receive_upload` recebe CSV/JSON/XLS/XLSX, guarda original privado, SHA-256 e
   evento. `prevalidate` confere estrutura, limites e aba antes da confirmação.
2. `confirm_import` verifica proprietário e persiste execução de importação e
   `RegistroBruto`, com controle transacional e restrições contra duplicação.
3. `process_import` bloqueia o arquivo, lê Bronze e cria snapshot Silver com
   normalização, validações, alterações, métricas e evidência CEP opcional.
4. Reprocessamento cria outra execução. As telas exibem original/tratado e
   trilha de auditoria sem substituir as evidências anteriores.

| Camada | Implementação comprovada | Limite |
|---|---|---|
| Landing | Arquivo original privado e metadados/hash de `ArquivoImportado` | Bytes originais ficam no storage, não em tabela JSONB |
| Bronze | `RegistroBruto` por execução de importação | JSONB representa valores tabulares, não substitui o original |
| Silver | `ClienteTratado`, `ResultadoValidacao`, `AlteracaoAuditada`, `ConsultaCEP` | Snapshots tratados ligados à origem |
| Gold | Ainda não implementada | Métricas de execução não constituem analytics ou dashboard Gold |
| Transversal | `ExecucaoETL`, `EventoAuditoria`, autenticação e autorização | Auditoria de negócio acompanha as camadas |

São camadas lógicas; não há Spark, Databricks, lakehouse ou microserviços.
O processamento é síncrono. CEP fica desabilitado por padrão e requer opt-in
administrativo; a interface web atual trata localmente. As chamadas externas
limitadas ocorrem durante a transação/lock, um risco de latência a medir depois.

## Rotas, interface e segurança

[config/urls.py](../../config/urls.py) monta `/admin/`, `core.urls` na raiz e
[etl.urls](../../apps/etl/urls.py) em `/importacoes/`.

| Caminho | View/finalidade |
|---|---|
| `/`, `/conta/entrar/`, `/conta/sair/` | Home, `LoginView`, `LogoutView` nativos; logout por POST |
| `/importacoes/` | `upload`: formulário e recepção |
| `/importacoes/<uuid>/` | `detail`: detalhe e escolha de aba |
| `/importacoes/<uuid>/confirmar/` | `confirm`: confirma importação por POST |
| `/importacoes/<uuid>/original/` | `download`: original com autorização |
| `/importacoes/<uuid>/tratar/` | `process`: tratamento/reprocessamento por POST |
| `/importacoes/<uuid>/tratamento/` | `processing`: resultado paginado |
| `/importacoes/auditoria/` | `audit_history`: filtros e histórico |
| `/importacoes/auditoria/execucoes/<uuid>/` | `audit_execution`: evidências da execução |

São onze templates: base, home, login, upload, detalhe, processamento, duas telas
de auditoria e três includes. Forms, redirects, mensagens e HTML ainda não são
contratos REST versionados. A apresentação de telefone é separada do valor
armazenado. O Admin bloqueia alterações no domínio ETL.

Login, sessão, CSRF e escopo do proprietário já existem. Auditoria global exige
`etl.view_all_audit`; isso não libera download/tratamento de arquivo alheio.
Storage não fornece URL pública. O iniciador web vem da sessão do servidor;
a CLI usa contexto de sistema, sem atribuir ao proprietário uma autoria humana
que o terminal não autenticou. Antes/depois continua em `AlteracaoAuditada`;
eventos operacionais não copiam um payload por registro. Ausente, nulo e vazio
históricos precisam manter sua distinção.

Sucesso e evidência confirmam na mesma transação. Falhas parciais usam savepoint
e registram a falha após seu rollback. Isso não garante persistência diante de
rollback externo, crash ou indisponibilidade do banco.

## Infraestrutura, caminhos e testes

[settings.py](../../config/settings.py) usa PostgreSQL via variáveis de ambiente,
`psycopg`, sessão Django e limites configuráveis de arquivos/linhas/células.
Não foi conferido o conteúdo do `.env`. [compose.yaml](../../compose.yaml)
configura **somente** PostgreSQL `17-alpine`, porta publicada em localhost,
healthcheck e volume nomeado `postgres_data`. Não há backend ou frontend no
Compose, proxy HTTPS, publicação ou deploy comprovados.

`manage.py`, WSGI/ASGI e pytest usam `config.settings`. `BASE_DIR` ancora `.env`,
templates, static/staticfiles e o padrão `data/private_uploads`. Mover o Django
muda esses caminhos; mover Compose pode mudar nome do projeto, descoberta de
`.env` e volume selecionado. Os originais guardam nomes relativos `originais/...`:
uma raiz errada torna arquivos existentes inacessíveis. Recomenda-se manter o
Django na raiz até os gates do [plano de migração](plano-migracao.md).

Os 15 arquivos de testes cobrem leitores, upload, normalização, datas, integridade,
processamento, acesso, CEP, migrations, auditoria, vínculos e apresentação de
telefones. Fixtures são sintéticas e redirecionam uploads para diretório temporário.
Há pytest/pytest-django no projeto, mas não CI versionada nem percentual de
cobertura medido nesta revisão. Execução futura e homologação constam na
[estratégia de testes e deploy](estrategia-testes-deploy.md).

## Reaproveitamento e lacunas

| Situação | Componentes |
|---|---|
| Existentes, a preservar | Importação dos quatro formatos, original/hash, pré-validação, Bronze, tratamento Silver, validações, reprocessamento, auditoria detalhada, controles de acesso, templates e testes |
| Existentes, a adaptar gradualmente | Serviços como casos de uso compartilhados por HTML/API; helpers de apresentação; configuração de ambientes, caminhos e integração postal |
| Novos, ainda a implementar | DRF/API `/api/v1/`, contratos e testes REST, Angular, build, container de aplicação, CI e deploy verificado |
| Reservados/futuros | Dashboard/Gold, revisão com aprovação/rejeição, edição manual, exclusão lógica, exportação tratada, IBGE e inteligência |

Download do original não é exportação de Silver. Enumerações futuras de auditoria
não implementam revisão ou IA. Documentos antigos com “não implementado” devem
ser lidos junto aos [registros de implementação](../auditoria-detalhada.md), sem
apagar sua história. A antiga entrega de 15/11 e a apresentação de 01/12 são
marcos a conciliar com a equipe, não autorização para ampliar o escopo.

## Conferência final desta entrega documental

Registro preservado da elaboração original, anterior à consolidação dos documentos:

Foram acrescentados somente os oito documentos solicitados em
`docs/arquitetura/`. A conferência encontrou 125 links locais e âncoras válidos,
seis diagramas Mermaid com blocos encerrados e nenhum erro de espaços finais
ou de fechamento dos blocos de código. Os diagramas foram inspecionados, sem
instalar um renderizador Mermaid. `git diff --check` passou; o estado final do
Git apresenta apenas a nova pasta documental, na branch `dev-rodrigo`.

Não foram executados instalação, movimento de arquivos, alteração de schema,
suíte funcional completa, deploy ou operações de versionamento nesta revisão.
Os resultados de Django check e coleta informados acima são os efetivamente
observados, separados da execução histórica da suíte.
