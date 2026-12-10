# Referências bibliográficas e técnicas — Primora ETL

**Revisão e acesso:** 30 out. 2026 · **Implementação examinada:** Etapas 1 e 2, regras `2.0.1`.

**Atualização incremental:** 03 nov. 2026, Etapa 3A. GEO-01/GEO-02 foram revisitadas
e PY-11 foi acrescentada para o cliente HTTP implementado. A conferência de versões
e as demais datas abaixo continuam sendo o registro histórico de 30 out. 2026.

**Apresentação de telefones:** 03 nov. 2026. VAL-01 foi revisitada para os formatos
nacional e internacional; a data desta entrada foi atualizada sem alterar as
demais datas ou versões registradas no inventário.

**Revisão das fontes de telefonia:** 03 nov. 2026. Acrescentadas TEL-01 a TEL-03
e VAL-04; VAL-01 foi complementada após leitura do código, templates, testes e
lock. Esta revisão altera somente documentação, sem reexecutar as suítes.

**Auditoria por usuário:** 04 nov. 2026, Etapa 3D. DJ-01 a DJ-04 foram revisitadas;
DJ-08 e SEC-01 acrescentam os controles do Admin e a orientação de logging.
As demais datas e versões históricas são preservadas.

**Consolidação arquitetural:** 04 nov. 2026. A direção DRF + Angular foi registrada
na [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017),
com implementação ainda pendente. Esta revisão não atualiza retroativamente
versões, datas de acesso, fontes normativas pendentes ou resultados de testes.

## Catálogos de referência e arquitetura vigente

Os catálogos existentes têm escopos complementares; referências à mesma fonte
em decisões diferentes não representam novas tecnologias implementadas. Para
evitar cópias, novas citações devem apontar às entradas existentes:

| Catálogo | Responsabilidade |
|---|---|
| Este documento | Fontes das bibliotecas, contratos e regras já examinadas nas etapas de implementação; identificadores PY, DJ, PD, DB, IO, VAL, GEO, TEST e demais entradas preservados |
| [Etapa 4A — estudo e referências](etapa-4a/estudo-e-referencias.md) | Referência principal da arquitetura-alvo: Django/DRF/Angular, comparações, livros e artigos que sustentam a ADR-017 |
| [Arquitetura — índice complementar](arquitetura/referencias.md) | Correspondência com os catálogos anteriores e fontes adicionais de autenticação, segurança, IA e deploy; não substitui a Etapa 4A |

As entradas PLAN-02/PLAN-03 registram candidatos históricos Render/Supabase,
sem contratação ou deploy comprovado. Chart.js continua candidato, não requisito
do Angular; Landing/Bronze/Silver têm correspondência no código, mas Gold completo
permanece planejado. Para os quatro requisitos do professor, utilizar a
[matriz canônica de rastreabilidade](etapa-4a/README.md#matriz-de-rastreabilidade-dos-requisitos-do-professor).

## Critérios de apresentação e escopo

As referências abaixo usam apresentação próxima da ABNT NBR 6023:
responsável, título, edição/data quando confirmada, endereço e data de acesso.
`[s. d.]` indica data de publicação não identificada; data de atualização ou
versão da documentação, quando informada, não é tratada como lançamento do pacote.

As fontes são documentação oficial, projetos mantenedores e instituições públicas.
Cada entrada registra finalidade e estado no Primora. As datas de acesso são
registradas por entrada; a conferência de telefonia consta ao final. O contrato
CEP V2 foi conferido no OpenAPI oficial que alimenta a
documentação da BrasilAPI; a limitação da interface JavaScript e as verificações
ainda pendentes estão registradas em GEO-02 e na seção de conferência. Não foram
atribuídos DOI ou dados editoriais ausentes.

A versão resolvida é a registrada em [uv.lock](../uv.lock); a versão da documentação
consultada pode diferir. Python é solicitado em [.python-version](../.python-version),
PostgreSQL em [compose.yaml](../compose.yaml), e Bootstrap em
[base.html](../templates/base.html). As fontes fundamentam APIs e algoritmos;
não substituem evidências de execução nem certificam todos os dados importados.

## Inventário confirmado no repositório

| Componente | Versão/evidência | Uso |
|---|---|---|
| Python | Linha 3.12 solicitada; 3.12.16 nos registros da entrega | Linguagem e biblioteca padrão |
| Django | 5.2.18 no lock | MVT, autenticação, ORM, Admin e segurança |
| pandas / NumPy | 2.3.3 / 2.5.4 no lock | Tabularização e dependência numérica transitiva |
| PostgreSQL | `postgres:17-alpine` no Compose | Persistência local, JSONB e DATE |
| psycopg / psycopg-binary | 3.3.6 / 3.3.6 no lock | Driver e implementação binária |
| openpyxl / xlrd | 3.1.5 / 2.0.2 no lock | Leitura XLSX / XLS |
| defusedxml / python-dotenv | 0.7.1 / 1.2.4 no lock | Parser XML protegido / configuração local |
| phonenumbers / email-validator | 9.0.42 / 2.3.0 no lock | Telefone e sintaxe de e-mail, sem consultas externas |
| idna | 3.20 no lock | Dependência usada por email-validator |
| pytest / pytest-django | 9.2.0 / 4.14.0 no lock | Testes unitários e integrados |
| Ruff / xlwt | 0.17.3 / 1.3.0 no lock | Qualidade de código / fixtures XLS |
| Bootstrap | CSS 5.3.3 no template, com SRI | Interface; sem JavaScript Bootstrap |
| Docker Desktop, Compose, uv, Git e VS Code | Ferramentas de ambiente/guia; sem versão fixada pelo lock | Desenvolvimento local |

`dnspython==2.9.1` e `python-dateutil==3.0.0` aparecem como dependências transitivas.
Isso não significa consulta DNS ou inferência de datas: o normalizador desativa
entregabilidade de e-mail e usa expressões explícitas com `datetime.date`.
As demais dependências de suporte e seus hashes permanecem identificadas no lock,
sem serem apresentadas como funcionalidades próprias.

## Linguagem Python e biblioteca padrão

### PY-01

PYTHON SOFTWARE FOUNDATION. **Python 3.12 documentation**. Documentação consultada: 3.12.16; projeto solicita Python 3.12 em `.python-version`. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Linguagem e biblioteca padrão, incluindo `pathlib`, `uuid`, `logging`, `dataclasses` e estruturas de apoio. Evidência: `manage.py`, `config/` e `apps/etl/`.

### PY-04

PYTHON SOFTWARE FOUNDATION. **hashlib — Secure hashes and message digests**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/hashlib.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** SHA-256 do original e conferência de integridade em `apps/etl/services/imports.py`; não é algoritmo de validação cadastral.

### PY-06

PYTHON SOFTWARE FOUNDATION. **re — Regular expression operations**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/re.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Correspondência completa e dígitos ASCII nas regras de CNPJ, CEP e datas de `normalization.py`; a gramática aceita é decisão interna.

### PY-07

PYTHON SOFTWARE FOUNDATION. **unicodedata — Unicode Database**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/unicodedata.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Comparação normalizada de nomes e referências locais em `reference_data.py`, sem apagar o original bruto.

### PY-08

PYTHON SOFTWARE FOUNDATION. **zipfile — Work with ZIP archives**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/zipfile.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Inspeção das entradas, métodos de compressão e tamanho do contêiner XLSX em `services/readers/dispatch.py`.

### PY-09

PYTHON SOFTWARE FOUNDATION. **secrets — Generate secure random numbers for managing secrets**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/secrets.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado no guia de instalação. **Finalidade no Primora:** Geração de chave Django e senha PostgreSQL locais no README, sem gravar credenciais no repositório; fictícios são os placeholders de `.env.example`.

### PY-10

PYTHON SOFTWARE FOUNDATION. **hmac — Keyed-Hashing for Message Authentication**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/hmac.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Somente `compare_digest` na comparação do SHA-256 em `services/imports.py`; o projeto não gera uma assinatura HMAC do upload.

### PY-11

PYTHON SOFTWARE FOUNDATION. **urllib.request — Extensible library for opening URLs**.
Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/urllib.request.html).
Acesso em: 03 nov. 2026.

**Estado:** Utilizado na Etapa 3A. **Finalidade no Primora:** GET HTTPS por cliente
Python injetável, timeout e tratamento de erros HTTP/rede em
`apps/etl/services/cep/clients.py`. A validação TLS padrão é mantida; bloqueio de
redirecionamento, resposta de até 32 KiB, ausência de retries e limites por execução
são decisões internas. O timeout cobre operações bloqueantes e não garante um
prazo total rígido, inclusive DNS. Não foi acrescentada dependência ao lock.

## Django, autenticação, ORM e segurança

### DJ-01

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Using the Django authentication system**. Documentação 5.2; pacote resolvido: 5.2.18. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/auth/default/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Login/logout nativos, `request.user` nas views protegidas e permissões de consulta da auditoria. A CLI não identifica um operador autenticado.

### DJ-02

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Making queries**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/db/queries/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** ORM, filtros de proprietário/execução e seleção de registros em `apps/etl/views.py` e serviços.

### DJ-03

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Model field reference**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/ref/models/fields/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `JSONField`, `DateField`, `FileField` e relações de `apps/etl/models.py`; JSONField usa JSONB no PostgreSQL.

### DJ-04

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Database transactions**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/db/transactions/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Transações `atomic`, savepoints e rollback em `services/imports.py` e `processing.py`; política de snapshots é interna.

### DJ-05

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Security in Django**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/security/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** CSRF e escape HTML nas operações autenticadas. Armazenamento privado e autorização por objeto são implementados explicitamente pelo projeto.

### DJ-06

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **File Uploads**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/http/file-uploads/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `request.FILES` e upload handlers em formulários, `upload_handlers.py` e armazenamento privado.

### DJ-07

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Time zones**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/i18n/timezones/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `USE_TZ=True`, `TIME_ZONE=America/Sao_Paulo`, instantes conscientes de fuso e apresentação local em settings, serviços e templates.

### DJ-08

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **The Django admin site**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/ref/contrib/admin/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado na Etapa 3D. **Finalidade no Primora:** `ModelAdmin`, permissões de visualização e bloqueio das operações de escrita na consulta dos eventos. A política somente leitura é configurada pelo projeto.

### DJ-09

DJANGO SOFTWARE FOUNDATION; COLABORADORES. **Pagination**. Documentação 5.2. [s. d.].
Disponível em: [fonte oficial](https://docs.djangoproject.com/en/5.2/topics/pagination/). Acesso em: 04 nov. 2026.

**Estado:** Utilizado no Histórico de Auditoria. **Finalidade no Primora:** `Paginator` aplicado aos QuerySets de eventos, execuções e registros, com 25 itens por página. O escopo por proprietário e os filtros são políticas do projeto.

## Auditoria e logging

### SEC-01

OWASP FOUNDATION; COLABORADORES. **Logging Cheat Sheet**. OWASP Cheat Sheet Series. [s. d.].
Disponível em: [fonte oficial](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html). Acesso em: 04 nov. 2026.

**Estado:** Orientação aplicada na Etapa 3D. **Finalidade no Primora:** Seleção de eventos relevantes, identificação de contexto, minimização de dados e proteção de acesso à trilha. Campos permitidos, tipos de evento e limites transacionais são decisões internas; esta referência não certifica imutabilidade ou conformidade integral da aplicação.

## pandas e tratamento de dados

### PD-01

PROJETO PANDAS. **pandas.DataFrame**. Documentação 2.3.3; pacote resolvido: 2.3.3. [s. d.].
Disponível em: [fonte oficial](https://pandas.pydata.org/pandas-docs/version/2.3/reference/api/pandas.DataFrame.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Tabela com `dtype=object` nos leitores e normalizadores, preservando identificadores e nulos sem conversão automática para inteiros.

### PD-02

PROJETO PANDAS. **pandas.Series.duplicated**. Documentação 2.3.3. [s. d.].
Disponível em: [fonte oficial](https://pandas.pydata.org/pandas-docs/version/2.3/reference/api/pandas.Series.duplicated.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Detecção de IDs/e-mails repetidos em `normalize_records`, com alertas e preservação de todas as linhas.

### PD-03

NUMPY DEVELOPERS. **NumPy documentation**. Documentação consultada: linha 2.5; dependência resolvida: 2.5.4. [s. d.].
Disponível em: [fonte oficial](https://numpy.org/doc/stable/). Acesso em: 30 out. 2026.

**Estado:** Utilizado indiretamente. **Finalidade no Primora:** Dependência numérica de pandas; o Primora não importa nem define uma API NumPy própria.

## PostgreSQL e JSONB

### DB-01

THE POSTGRESQL GLOBAL DEVELOPMENT GROUP. **PostgreSQL 17 Documentation: JSON Types**. Documentação PostgreSQL 17. [s. d.].
Disponível em: [fonte oficial](https://www.postgresql.org/docs/17/datatype-json.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** JSONB para valores brutos, auditoria e métricas; preservação de bytes exige o arquivo original, pois JSONB não conserva a formatação JSON.

### DB-02

THE POSTGRESQL GLOBAL DEVELOPMENT GROUP. **PostgreSQL 17 Documentation: Date/Time Types**. Documentação PostgreSQL 17. [s. d.].
Disponível em: [fonte oficial](https://www.postgresql.org/docs/17/datatype-datetime.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `DATE` para cadastro tratado e timestamps de execução; apresentação DD/MM/AAAA é política da interface.

### DB-03

VARRAZZO, Daniele; THE PSYCOPG TEAM. **Psycopg 3 — PostgreSQL database adapter for Python**. Documentação consultada anuncia 3.3.7.dev1; pacotes psycopg e psycopg-binary resolvidos: 3.3.6. [s. d.].
Disponível em: [fonte oficial](https://www.psycopg.org/psycopg3/docs/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Driver PostgreSQL do backend Django, com extra binário; não confundir a edição dinâmica consultada com a versão do lock.

### DB-04

THE POSTGRESQL GLOBAL DEVELOPMENT GROUP. **PostgreSQL 17 Documentation: Privileges**. Documentação PostgreSQL 17. [s. d.].
Disponível em: [fonte oficial](https://www.postgresql.org/docs/17/ddl-priv.html). Acesso em: 04 nov. 2026.

**Estado:** Referência para os limites da auditoria. **Finalidade no Primora:** distinguir permissões da aplicação dos privilégios de banco e dos poderes do proprietário/superusuário. A entrega não configura novas roles nem instala proteção absoluta contra alterações por administradores do banco.

## Docker e Docker Compose

### OPS-01

DOCKER INC. **Docker Compose**. Documentação contínua; Compose v2 adotado no guia. [s. d.].
Disponível em: [fonte oficial](https://docs.docker.com/compose/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Serviço local `db`, imagem `postgres:17-alpine`, healthcheck e porta de localhost em `compose.yaml`.

### OPS-02

DOCKER INC. **Install Docker Desktop on Windows**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.docker.com/desktop/setup/install/windows-install/). Acesso em: 30 out. 2026.

**Estado:** Utilizado no ambiente de desenvolvimento. **Finalidade no Primora:** Preparação do Docker Desktop para containers Linux no Windows; o Django roda no ambiente Python local.

### OPS-03

DOCKER INC. **Volumes**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.docker.com/engine/storage/volumes/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Volume nomeado `postgres_data` e persistência do banco ao parar/reiniciar o container.

### OPS-04

DOCKER INC. **Set, use, and manage variables in a Compose file with interpolation**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Variáveis do `.env`, campos obrigatórios e porta configurável do banco.

### OPS-05

DOCKER INC. **docker compose stop**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.docker.com/reference/cli/docker/compose/stop/). Acesso em: 30 out. 2026.

**Estado:** Utilizado no guia de instalação. **Finalidade no Primora:** Parar o banco sem remover o container ou excluir o volume de dados.

## uv e gerenciamento de dependências

### UV-01

ASTRAL. **Installation**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.astral.sh/uv/getting-started/installation/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Instalação e verificação do uv no Windows; comandos do início rápido.

### UV-02

ASTRAL. **Locking and syncing**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.astral.sh/uv/concepts/projects/sync/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `pyproject.toml`, `uv.lock`, grupo de desenvolvimento e `uv sync --locked` para ambiente reprodutível.

### UV-03

ASTRAL. **Python versions**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.astral.sh/uv/concepts/python-versions/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Seleção de Python 3.12 por `.python-version` e instalação gerenciada pelo uv.

### ENV-01

KUMAR, Saurabh; PROJETO PYTHON-DOTENV. **python-dotenv**. Documentação contínua; pacote resolvido: 1.2.4. [s. d.].
Disponível em: [fonte oficial](https://bbc2.github.io/python-dotenv/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `load_dotenv` em `config/settings.py`; por padrão, variáveis já definidas no ambiente não são sobrescritas.

## Leitura de CSV, XLS, XLSX e JSON

### PY-02

PYTHON SOFTWARE FOUNDATION. **csv — CSV File Reading and Writing**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/csv.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `csv.reader` com separador escolhido pelo usuário e inspeção de cabeçalhos antes da tabularização em pandas.

### PY-03

PYTHON SOFTWARE FOUNDATION. **json — JSON encoder and decoder**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/json.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Leitura estrutural e serialização; callbacks de `json.loads` rejeitam chaves duplicadas e números não finitos.

### IO-01

GAZONI, Eric; CLARK, Charlie; PROJETO OPENPYXL. **openpyxl — A Python library to read/write Excel 2010 xlsx/xlsm files**. Documentação consultada: 3.1.3, gerada em 29 maio 2024; pacote resolvido: 3.1.5. [s. d.].
Disponível em: [fonte oficial](https://openpyxl.readthedocs.io/en/stable/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Leitura XLSX em modo read-only, sem calcular fórmulas, e geração de planilhas sintéticas; a edição consultada não é rotulada como 3.1.5.

### IO-02

PROJETO XLRD. **xlrd**. Documentação consultada: 2.0.1; pacote resolvido: 2.0.2. [s. d.].
Disponível em: [fonte oficial](https://xlrd.readthedocs.io/en/latest/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Leitura de XLS legado e de valores armazenados na origem, sem executar macros ou calcular fórmulas.

### IO-03

HEIMES, Christian. **defusedxml — defusing XML bombs and other exploits**. README contínuo; pacote resolvido: 0.7.1. [s. d.].
Disponível em: [fonte oficial](https://github.com/tiran/defusedxml). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `iterparse` protegido na inspeção XML do XLSX; limites de tamanho e coordenadas são definidos adicionalmente pelo projeto.

## Numeração telefônica brasileira e internacional

### TEL-01

BRASIL. Agência Nacional de Telecomunicações. **Plano de Numeração Brasileiro**.
Publicado em: 3 mar. 2015. Atualizado em: 28 ago. 2026.
Disponível em: [página oficial](https://www.gov.br/anatel/pt-br/regulado/numeracao/plano-de-numeracao-brasileiro).
Acesso em: 03 nov. 2026.

**Estado:** Referência institucional brasileira. **Finalidade no Primora:**
Fundamenta código de país 55, código de área/DDD com dois dígitos, assinante
STFC com oito e SMP com nove. A soma DDD + assinante corresponde a 10/11 dígitos
nesses serviços convencionais; não descreve todos os serviços especiais.
`_phone` usa os metadados de VAL-01, sem consultar a Anatel em cada validação.
A política de interpretar entradas nacionais como brasileiras é do Primora.

### TEL-02

BRASIL. Agência Nacional de Telecomunicações. **Nono Dígito**.
Publicado em: 2 mar. 2015. Atualizado em: 8 dez. 2020.
Disponível em: [página oficial](https://www.gov.br/anatel/pt-br/regulado/numeracao/codigos-nacionais/nono-digito).
Acesso em: 03 nov. 2026.

**Estado:** Referência institucional sobre a migração do SMP. **Finalidade no
Primora:** Fundamenta o formato móvel `9XXXX-XXXX` e a conclusão nacional da
migração em 14 fev. 2017. Não autoriza inferir o telefone pretendido de um registro
incompleto: não acrescentar nono dígito ou DDD é política conservadora de `_phone`.

### TEL-03

INTERNATIONAL TELECOMMUNICATION UNION (ITU). **The international public
telecommunication numbering plan**. Recommendation ITU-T E.164 (02/2026),
edição 7.0, aprovada em 13 fev. 2026. 2026.
Disponível em: [registro oficial da edição](https://www.itu.int/rec/T-REC-E.164-202602-I/en)
e [texto integral oficial](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-E.164-202602-I!!PDF-E&lang=e&type=items).
Acesso em: 03 nov. 2026.

**Estado:** Padrão internacional; edição indicada como vigente no catálogo
consultado. **Finalidade no Primora:** As seções 6.1 e 6.2.2 fundamentam o limite
de 15 dígitos e a composição código de país + número nacional significativo.
A seção 7.3 distingue prefixos de discagem do número. O projeto persiste a
representação textual produzida por `PhoneNumberFormat.E164`; máscaras visuais
são geradas pela biblioteca, sem serem atribuídas à E.164 ou à Anatel como
regras de correção. Não é comprovação de linha ativa ou titularidade.

## Bibliotecas de telefone e e-mail

### VAL-01

PROJETO PYTHON-PHONENUMBERS. **phonenumbers Python Library**. README contínuo; pacote resolvido: 9.0.42. [s. d.].
Disponível em: [fonte oficial](https://github.com/daviddrysdale/python-phonenumbers#example-usage) e [documentação da API](https://daviddrysdale.github.io/python-phonenumbers/). Acesso em: 03 nov. 2026.

**Estado:** Dependência Python utilizada; port de libphonenumber, mantido pelo
projeto Python. **Finalidade no Primora:** `parse()` interpreta o candidato;
`is_valid_number()` verifica padrões nos metadados regionais; `format_number()`
gera `E164` para `_phone`. `format_phone` usa `NATIONAL` para região `BR` e
`INTERNATIONAL` para os demais números válidos. Ambos exigem retorno E.164 exato
para impedir correções implícitas. O parse isolado não é prova de validade.
Metadados são locais e atualizáveis; não substituem a regulamentação da Anatel
nem comprovam ativação ou titularidade. `pyproject.toml` declara `>=9,<10`;
`uv.lock` resolve `9.0.42`. A API publicada identifica-se como `8.13.17`, sem
substituir a versão resolvida. Ver [contrato e mapeamento](apresentacao-telefones.md).

### VAL-02

TAUBERER, Joshua. **email-validator: Validate Email Addresses**. README contínuo; pacote resolvido: 2.3.0. [s. d.].
Disponível em: [fonte oficial](https://github.com/JoshData/python-email-validator). Acesso em: 30 out. 2026.

**Estado:** Utilizado sem DNS. **Finalidade no Primora:** Sintaxe e normalização de domínio internacionalizado; `_email` usa `check_deliverability=False`, sem comprovação de entregabilidade.

### VAL-03

DAVIES, Kim. **Internationalized Domain Names for Python (IDNA 2008 and UTS #46)**. README contínuo; dependência resolvida: 3.20. [s. d.].
Disponível em: [fonte oficial](https://github.com/kjd/idna). Acesso em: 30 out. 2026.

**Estado:** Utilizado indiretamente. **Finalidade no Primora:** Suporte IDNA de email-validator; não há chamada direta a esse pacote no normalizador do Primora.

### VAL-04

GOOGLE. **libphonenumber**; **Frequently Asked Questions (FAQ)**.
README e FAQ contínuos, sem edição fixada nesta revisão. [s. d.].
Disponível em: [repositório oficial](https://github.com/google/libphonenumber)
e [FAQ oficial](https://github.com/google/libphonenumber/blob/master/FAQ.md).
Acesso em: 03 nov. 2026.

**Estado:** Base tecnológica de VAL-01; não é dependência Google instalada ou
importada diretamente no Primora. **Finalidade no Primora:** Fundamenta análise,
formatos e padrões regionais. A FAQ distingue faixas atribuíveis de atribuição
efetiva e contato possível, descreve a origem dos metadados e seu possível atraso.
`isPossibleNumber` considera comprimento; `isValidNumber` considera também
padrões/prefixos. O código usa `is_valid_number`, sem chamar
`is_possible_number`. Parser permissivo e prefixos dependentes do país justificam
documentar separadamente as restrições internas de entrada e retorno exato.

## Validação do CNPJ numérico e alfanumérico

### CNPJ-01

SERVIÇO FEDERAL DE PROCESSAMENTO DE DADOS (SERPRO); BRASIL. RECEITA FEDERAL DO BRASIL. **Cálculo dos dígitos verificadores de CNPJ alfanumérico**. Manual técnico; data editorial não identificada no PDF. [s. d.].
Disponível em: [fonte oficial](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/cnpj/manual-dv-cnpj.pdf). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Fundamenta as 12 posições alfanuméricas, 2 DVs numéricos, ASCII menos 48 e módulo 11 de `calculate_cnpj_digits`; exemplo oficial `12ABC34501DE35` nos testes.

### CNPJ-02

BRASIL. RECEITA FEDERAL DO BRASIL. **Novo CNPJ alfanumérico — Perguntas & Respostas**. Documento institucional; data editorial não identificada no PDF. [s. d.].
Disponível em: [fonte oficial](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf). Acesso em: 30 out. 2026.

**Estado:** Utilizado como fundamento. **Finalidade no Primora:** Composição de 14 posições, coexistência com o legado e distinção entre verificação matemática e identificação cadastral.

### CNPJ-03

BRASIL. RECEITA FEDERAL DO BRASIL. **Receita Federal gera o primeiro CNPJ em formato alfanumérico**. 31 jul. 2026.
Disponível em: [fonte oficial](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/julho/receita-federal-gera-o-primeiro-cnpj-em-formato-alfanumerico). Acesso em: 30 out. 2026.

**Estado:** Utilizado na contextualização da ADR-011. **Finalidade no Primora:** Fundamento da data histórica já citada na especificação; o algoritmo é fundamentado pelo manual, não pela notícia.

## Datas e formatos brasileiros

### PY-05

PYTHON SOFTWARE FOUNDATION. **datetime — Basic date and time types**. Documentação Python 3.12. [s. d.].
Disponível em: [fonte oficial](https://docs.python.org/3.12/library/datetime.html). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** `datetime.date`, validação de calendário, conversão ISO e apresentação em `normalization.py`/`processing.py`; DD/MM/AAAA e meses EN/PT são políticas internas explícitas.

### TZ-01

INTERNET ASSIGNED NUMBERS AUTHORITY (IANA). **Time Zones**. Página anuncia base 2026f, lançada em 27 out. 2026; isso não identifica automaticamente a edição do pacote Python. [s. d.].
Disponível em: [fonte oficial](https://www.iana.org/time-zones). Acesso em: 30 out. 2026.

**Estado:** Utilizado indiretamente. **Finalidade no Primora:** Referência dos identificadores e regras de fuso usados por zoneinfo/Django. `tzdata==2026.6` aparece no lock; a equivalência de edição não é inferida pelo número do pacote.

## Testes automatizados e qualidade de código

### TEST-01

KREKEL, Holger; PYTEST-DEV TEAM. **pytest documentation**. Documentação stable; pacote resolvido: 9.2.0. [s. d.].
Disponível em: [fonte oficial](https://docs.pytest.org/en/stable/). Acesso em: 30 out. 2026.

**Estado:** Utilizado no desenvolvimento. **Finalidade no Primora:** Fixtures, parametrização e assertions nos testes unitários e integrados.

### TEST-02

PROJETO PYTEST-DJANGO. **pytest-django Documentation**. Documentação latest; pacote resolvido: 4.14.0. [s. d.].
Disponível em: [fonte oficial](https://pytest-django.readthedocs.io/en/latest/). Acesso em: 30 out. 2026.

**Estado:** Utilizado no desenvolvimento. **Finalidade no Primora:** Configuração do Django e banco de testes separado, incluindo cenários transacionais.

### TEST-03

ASTRAL. **Ruff**. Documentação contínua; pacote resolvido: 0.17.3. [s. d.].
Disponível em: [fonte oficial](https://docs.astral.sh/ruff/). Acesso em: 30 out. 2026.

**Estado:** Utilizado no desenvolvimento. **Finalidade no Primora:** Análise estática e formatação configuradas em `pyproject.toml`.

### TEST-04

MACHIN, John; PROJETO PYTHON-EXCEL. **xlwt documentation**. Documentação e pacote resolvido: 1.3.0. [s. d.].
Disponível em: [fonte oficial](https://xlwt.readthedocs.io/en/latest/). Acesso em: 30 out. 2026.

**Estado:** Utilizado apenas nos testes. **Finalidade no Primora:** Criação de arquivos XLS sintéticos; não é leitor de produção.

## Interface com HTML, CSS e Bootstrap

### WEB-01

BOOTSTRAP TEAM. **Bootstrap 5.3.3**. 20 fev. 2024; versão 5.3.3.
Disponível em: [fonte oficial](https://blog.getbootstrap.com/2024/02/20/bootstrap-5-3-3/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** CSS por CDN com SRI em `templates/base.html`, complementado por CSS próprio; sem JavaScript Bootstrap.

### WEB-02

WHATWG. **HTML Standard**. Living Standard; atualização observada: 30 out. 2026. [s. d.].
Disponível em: [fonte oficial](https://html.spec.whatwg.org/multipage/). Acesso em: 30 out. 2026.

**Estado:** Utilizado. **Finalidade no Primora:** Formulários, tabelas e semântica HTML nos templates Django.

### WEB-03

WORLD WIDE WEB CONSORTIUM (W3C); CSS WORKING GROUP. **CSS Snapshot 2026**. W3C Group Note, 22 jun. 2026.
Disponível em: [fonte oficial](https://www.w3.org/TR/2026/NOTE-css-2026-20260622/). Acesso em: 30 out. 2026.

**Estado:** Utilizado como referência técnica. **Finalidade no Primora:** Fundamenta CSS de apresentação e responsividade; não significa implementação de todos os módulos do snapshot.

## APIs geográficas e postais

### GEO-01

VIACEP. **ViaCEP — Webservice CEP e IBGE gratuito**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://viacep.com.br/). Acesso em: 30 out. e 03 nov. 2026.

**Estado:** Cliente implementado na Etapa 3A, desabilitado por padrão e exercitado
com mocks. **Finalidade no Primora:** Fonte postal principal; contrato de oito
dígitos e indicação `erro: true` de não encontrado. O aviso oficial sobre bloqueio
por uso massivo fundamenta a cautela operacional; os tetos são política interna.
Homologação real do endpoint e validação em produção permanecem pendentes.

### GEO-02

PROJETO BRASILAPI. **BrasilAPI — Documentação**. Documentação interativa; CEP v2 é a integração prevista. [s. d.].
Disponível em: [fonte oficial](https://brasilapi.com.br/docs). Acesso em: 30 out. 2026.

**Estado:** Cliente CEP V2 implementado na Etapa 3A, desabilitado por padrão e
exercitado com mocks. **Finalidade no Primora:** Alternativa postal e cotejo
controlado. A interface depende de JavaScript; o contrato foi conferido no
[OpenAPI oficial CEP V2](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/cep.json)
e no [schema de erros](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/error.json),
com o [handler oficial](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/api/cep/v2/%5Bcep%5D.js)
como complemento em 30 out. 2026. OpenAPI e
[handler atual](https://github.com/BrasilAPI/BrasilAPI/blob/master/pages/api/cep/v2/%5Bcep%5D.js)
foram revisitados em 03 nov. 2026. O
[contrato esperado](etl-transformacao-cep-bairro.md#21-contrato-esperado-da-brasilapi-cep-v2--conferência-documental)
registra campos e nulabilidade. O erro agregado HTTP 404 é interpretado
conservadoramente como indisponibilidade; essa classificação é política interna.
Não houve homologação real do endpoint nem validação em produção.

### GEO-03

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de localidades**. Documentação identifica versão 1.0.0. [s. d.].
Disponível em: [fonte oficial](https://servicodados.ibge.gov.br/api/docs/localidades). Acesso em: 30 out. 2026.

**Estado:** Planejado para integração externa. **Finalidade no Primora:** Referência pública para UFs/municípios. O código atual usa lista local de UFs e grafias conhecidas; não consulta o IBGE nem comprova coerência município/UF.

## Ferramentas do guia de desenvolvimento

### DEV-01

MICROSOFT. **Installing Visual Studio Code on Windows**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://code.visualstudio.com/docs/setup/windows). Acesso em: 30 out. 2026.

**Estado:** Utilizado no ambiente e no guia. **Finalidade no Primora:** VS Code no Windows e abertura da pasta com `code .`; sem fixar versão do editor inexistente no repositório.

### DEV-02

GITHUB. **Cloning a repository**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.github.com/en/repositories/creating-and-managing-repositories/cloning-a-repository). Acesso em: 30 out. 2026.

**Estado:** Utilizado no guia. **Finalidade no Primora:** Clone do repositório por Git; não publica alterações.

### DEV-03

GITHUB. **About authentication to GitHub**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github). Acesso em: 30 out. 2026.

**Estado:** Utilizado no guia. **Finalidade no Primora:** Autenticação com acesso autorizado ao repositório privado, sem incorporar tokens aos exemplos.

## Outras tecnologias e conceitos planejados

### PLAN-01

PROJETO CHART.JS. **Chart.js**. Documentação contínua; sem versão adotada pelo projeto. [s. d.].
Disponível em: [fonte oficial](https://www.chartjs.org/docs/latest/). Acesso em: 30 out. 2026.

**Estado:** Planejado. **Finalidade no Primora:** Gráficos do dashboard completo. Não há dependência/importação Chart.js na interface atual.

### PLAN-02

RENDER. **Deploy a Django App on Render**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://render.com/docs/deploy-django). Acesso em: 30 out. 2026.

**Estado:** Planejado. **Finalidade no Primora:** Hospedagem futura; não descreve o ambiente local como já publicado nem adiciona dependências de implantação.

### PLAN-03

SUPABASE. **Database**. Documentação contínua. [s. d.].
Disponível em: [fonte oficial](https://supabase.com/docs/guides/database/overview). Acesso em: 30 out. 2026.

**Estado:** Planejado. **Finalidade no Primora:** PostgreSQL hospedado em etapa futura. O banco efetivamente usado é o container local.

### PLAN-04

DATABRICKS. **What is the medallion lakehouse architecture?**. Atualização observada: 29 out. 2026. [s. d.].
Disponível em: [fonte oficial](https://docs.databricks.com/aws/en/lakehouse/medallion). Acesso em: 30 out. 2026.

**Estado:** Referência conceitual; camadas completas planejadas. **Finalidade no Primora:** Inspiração para organização lógica Bronze/Silver/Gold. O Primora adapta a ideia sem Databricks, lakehouse ou data warehouse implantado.

## Relação entre fontes e decisões internas

| Assunto | Fundamentação externa | Decisão ou evidência interna |
|---|---|---|
| CNPJ | CNPJ-01 e CNPJ-02: estrutura e algoritmo oficial | `calculate_cnpj_digits`, `_cnpj` e testes com vetor oficial; estados de qualidade, tratamento de ausências e proibição de inventar DV são políticas do projeto |
| Telefones | TEL-01/TEL-02: plano brasileiro e nono dígito; TEL-03: E.164; VAL-01/VAL-04: APIs, metadados e limites | `_phone` valida sem completar dígitos; `format_phone` só apresenta; separadores, prefixo `00`, região presumida, retorno exato, preservação e auditoria são políticas internas |
| Datas | PY-05, PY-06, PY-07 e DB-02: calendário, expressões, Unicode e DATE | Gramáticas EN/PT, vírgula obrigatória, ordem DD/MM, rejeição de ano ambíguo e códigos DATA_* estão em `normalization.py` e nos testes |
| CEP | GEO-01/GEO-02 descrevem o contrato postal; PY-06 sustenta a regex e PY-11 o transporte | Normalização local não prova existência; clientes da Etapa 3A têm mocks e habilitação explícita, com homologação real pendente |
| Bairro e vendedor | Mecanismos Unicode em PY-07; nenhuma fonte externa aprova o agrupamento comercial | ADR-010, dicionário local, preservação Norte/Sul/I/II e aliases pessoais são decisões internas; não atribuídas ao IBGE |
| Integridade e privacidade | PY-04, PY-10, DJ-05 e DJ-06 | Nomes aleatórios, proprietário, armazenamento privado e limites definidos pelo projeto |
| Auditoria por usuário | DJ-01 a DJ-04, DJ-08 e SEC-01: autenticação, persistência, transações e orientação de logging | `EventoAuditoria`, distinção iniciador/decisor/origem, metadados permitidos, ausência de backfill e Admin somente leitura são políticas internas da ADR-015 |
| Reprocessamento | DJ-02 e DJ-04 fornecem ORM e transações | Snapshots, versão de regras, formulário idempotente e indicadores por execução são política interna testada |
| Leitura tabular | PY-02, PY-03, PD-01, IO-01 a IO-03 | Onze cabeçalhos, separadores aceitos, uma aba por importação, rejeições e limites são contrato interno |
| Resultados dos testes | TEST-01 a TEST-04 descrevem as ferramentas | Números 97, 267 e 303 são registros históricos de execuções, não resultados dedutíveis das fontes |

Mapeamento direto: [normalização](../apps/etl/services/normalization.py),
[referências locais](../apps/etl/services/reference_data.py),
[leitores](../apps/etl/services/readers/dispatch.py),
[persistência do tratamento](../apps/etl/services/processing.py),
[modelos](../apps/etl/models.py),
[testes unitários](../tests/test_normalization.py) e
[testes de datas e histórico](../tests/test_month_first_dates.py).
Para telefones: [apresentação](../apps/etl/presentation.py),
[filtro Django](../apps/etl/templatetags/etl_display.py),
[template](../templates/etl/processing.html) e
[testes de apresentação/persistência](../tests/test_phone_presentation.py).

## Conferência histórica de 30/10/2026, diferenças de edição e pendências

Os estados da tabela abaixo foram registrados antes da Etapa 3A. Para a situação
atual da integração, consulte GEO-01/GEO-02 e o
[registro da Etapa 3A](implementacao-etapa-3a.md); os testes novos não transformam
a leitura documental histórica em homologação de produção.

### Versões do lock, do ambiente e das referências

Conferência em 30/10/2026 com `importlib.metadata.version` pelo Python da
`.venv`, sem importar as bibliotecas-alvo, instalar ou atualizar pacotes.
Os quatro pacotes examinados coincidem com `uv.lock`; isso não significa que as
URLs dinâmicas de documentação exibam a mesma edição.

| Tecnologia | Versão utilizada | Referência consultada | Status da verificação |
|---|---|---|---|
| BrasilAPI CEP V2 | V2 planejada; sem cliente implementado no Primora | [OpenAPI oficial](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/cep.json) e [handler](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/api/cep/v2/%5Bcep%5D.js) | Contrato conferido por leitura; sem chamadas reais ou testes de integração; implantação em produção não validada |
| openpyxl | Lock `3.1.5`; instalado `3.1.5` | [Manual stable](https://openpyxl.readthedocs.io/en/stable/) declara `3.1.3`; [distribuição 3.1.5](https://pypi.org/project/openpyxl/3.1.5/) | Pacote coincide com o lock; diferença editorial preservada explicitamente |
| xlrd | Lock `2.0.2`; instalado `2.0.2` | [Manual latest](https://xlrd.readthedocs.io/en/latest/) declara `2.0.1`; [distribuição 2.0.2](https://pypi.org/project/xlrd/2.0.2/) | Pacote coincide com o lock; manual consultado não é rotulado como edição 2.0.2 |
| psycopg / psycopg-binary | Lock `3.3.6` / `3.3.6`; instalados `3.3.6` / `3.3.6` | [Manual](https://www.psycopg.org/psycopg3/docs/) anuncia `3.3.7.dev1`; [notas oficiais](https://www.psycopg.org/psycopg3/docs/news.html) identificam 3.3.6 como release corrente | Lock e ambiente coerentes; cabeçalho de desenvolvimento não indica pacote instalado divergente |

As páginas de distribuição comprovam a versão publicada, não a edição de cada
manual. A conferência de versões é leitura de metadados, não execução de testes
funcionais. Não houve alteração de bibliotecas, configurações ou lock.

- **URLs:** as fontes desta lista foram acessadas em 30 out. 2026; redirecionamentos
  para páginas oficiais foram aceitos. Isso não equivale a validar APIs de produção.
- **BrasilAPI:** a ressalva sobre a interface JavaScript permanece. A descrição
  do contrato deixou de depender da renderização interativa: foi lido o OpenAPI
  oficial no commit `0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b`. Continua pendente
  verificar a implantação real, diferenças entre provedores e compatibilidade
  do futuro cliente; leitura de fonte não comprova testes ou disponibilidade.
  Há diferença entre o schema `AddressV2` e o retorno do handler quanto a `service`.
- **Edições:** openpyxl consultado mostra 3.1.3, xlrd mostra 2.0.1 e psycopg anuncia
  3.3.7.dev1; o lock fixa, respectivamente, 3.1.5, 2.0.2 e 3.3.6. A edição específica
  openpyxl `/en/3.1.5/` não foi acessível nesta revisão; também não foi possível
  confirmar os caminhos tentados de documentação xlrd `/en/2.0.2/` e psycopg
  `/psycopg3/docs/3.3.6/`. Foram mantidas as fontes acessíveis e as diferenças de
  edição. A limitação da ferramenta não é tratada como prova de URL inexistente
  ou HTTP 404. Não se atribuiu à documentação uma edição não confirmada.
- **Metadados editoriais:** onde não houve data de publicação verificável, foi
  usado `[s. d.]`. A data de acesso é conhecida; versões de serviços planejados
  não foram fixadas no projeto por esta revisão.
- **Limite da revisão:** somente documentação foi alterada. As suítes não foram
  reexecutadas; os resultados já registrados nas etapas e na homologação foram preservados.

### Atualização da Etapa 3A — 03/11/2026

ViaCEP e BrasilAPI passaram de planejamento para clientes Python implementados
e exercitados com mocks. O uso de `urllib` foi registrado em PY-11, sem mudança
de dependências. Campos não utilizados da resposta, mensagens arbitrárias e
payload integral não são persistidos. Política de fallback, especificidade de
bairro, divergências, cache e limites são decisões internas descritas na
[especificação CEP/bairro](etl-transformacao-cep-bairro.md) e na ADR-014.
Homologação HTTP real, disponibilidade dos provedores e validação em produção
continuam pendentes; resultados de execução estão no registro da nova etapa.

### Conferência de telefonia — 03/11/2026

TEL-01, TEL-02, TEL-03, VAL-01 e VAL-04 tiveram suas URLs oficiais e conteúdos
verificados nesta revisão. Na ITU, foram consultados o catálogo, a edição
02/2026 e seu PDF. As versões de dependência foram conferidas por leitura de
`pyproject.toml` e `uv.lock`, sem instalar ou atualizar pacotes. As referências
da biblioteca e sua API permanecem centralizadas em VAL-01, sem nova entrada
duplicada; outras páginas remetem a estes identificadores.

**Pendência de fonte normativa:** TEL-01 aponta a
[Resolução nº 749, de 15 de março de 2022](https://informacoes.anatel.gov.br/legislacao/resolucoes/2022/1641-resolucao-749).
O portal de legislação redirecionou para manutenção; alternativas de acesso ao
DOU também falharam. O teor e a vigência consolidada desse ato não foram
conferidos diretamente. Nenhum artigo ou obrigação específica é atribuído a
ele nesta revisão; as afirmações sobre numeração usam as páginas institucionais
efetivamente lidas em TEL-01/TEL-02. Essa pendência não implica inexistência do ato.

Esta é uma revisão bibliográfica, sem consultas de números pessoais, verificação
de linhas ou nova execução da suíte. O comportamento foi confrontado com o código
e os testes existentes; os resultados de execução anteriores foram preservados.
Nos cinco arquivos revisados, foram conferidos 149 links internos, incluindo
âncoras, sem falhas. O catálogo contém 64 identificadores bibliográficos únicos.
`git diff --check` passou; arquivos fora da documentação foram comparados por
SHA-256 antes e depois desta tarefa para conferir a ausência de alterações.

### Atualização da Etapa 3D — 04/11/2026

As referências oficiais de autenticação, ORM, campos e transações do Django 5.2
foram revisitadas; os controles do Admin e a OWASP Logging Cheat Sheet foram
acrescentados. A implementação usa eventos operacionais e evidências detalhadas
distintas, conserva a origem automática das transformações e registra apenas o
iniciador conhecido. Minimizam-se metadados e restringe-se a consulta administrativa.

A [ADR-015](decisoes-tecnicas.md#auditoria-de-operações-e-solicitantes--adr-015)
e o [registro da Etapa 3D](implementacao-etapa-3d.md) especificam as decisões do
projeto e os limites de rollback, disponibilidade e autoria histórica. A leitura
das fontes não comprova execução dos testes; os resultados desta entrega são
registrados separadamente no documento de implementação. Não houve atualização
de dependências por esta revisão.

### Conferência transversal da consolidação — 04/11/2026

O README e os 32 documentos de `docs/` foram inventariados nesta consolidação.
Foram verificadas **127 URLs públicas únicas**, normalizando fragmentos. Foram
excluídos quatro endereços locais, a URL privada de clone e dois endpoints
ilustrativos com `{cep}`; não houve consulta de CEP ou de dados pessoais.
**120 URLs forneceram conteúdo útil e sete tiveram limitações**, listadas abaixo.
Nenhum HTTP 404 foi confirmado. Acesso ao documento não equivale a homologação
do serviço, leitura integral do livro, conferência normativa completa ou teste
funcional do Primora.

| Fonte já catalogada | Limitação observada nesta conferência |
|---|---|
| [BrasilAPI — documentação](https://brasilapi.com.br/docs) (GEO-02) | Conteúdo somente “Loading”; a leitura atual não confirmou a interface interativa |
| [Anatel — Plano de Numeração Brasileiro](https://www.gov.br/anatel/pt-br/regulado/numeracao/plano-de-numeracao-brasileiro) (TEL-01) | Desafio JavaScript impediu leitura do conteúdo nesta rodada |
| [Anatel — Nono Dígito](https://www.gov.br/anatel/pt-br/regulado/numeracao/codigos-nacionais/nono-digito) (TEL-02) | Desafio JavaScript impediu leitura do conteúdo nesta rodada |
| [Anatel — Resolução nº 749](https://informacoes.anatel.gov.br/legislacao/resolucoes/2022/1641-resolucao-749) | Redirecionamento para manutenção; permanece a pendência normativa registrada anteriormente |
| [BrasilAPI — schema de erros no commit citado](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/error.json) (GEO-02) | `Cache miss` na ferramenta de navegação |
| [BrasilAPI — handler no commit citado](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/api/cep/v2/%5Bcep%5D.js) (GEO-02) | `Cache miss` na ferramenta de navegação |
| [BrasilAPI — handler master](https://github.com/BrasilAPI/BrasilAPI/blob/master/pages/api/cep/v2/%5Bcep%5D.js) (GEO-02) | `Cache miss` no endereço GitHub; a alternativa em texto cru atual respondeu, sem substituir o endereço histórico |

Bloqueio de acesso e falha de cache não comprovam link inexistente. As leituras
anteriores de TEL-01/TEL-02 e GEO-02 continuam registradas com suas datas; não se
reescreveu seu histórico. Redirecionamentos também ocorreram no DOI do SEI,
RFC 7519 e endereço do PDF ITU, com conteúdo final acessível.

Foram conferidos os títulos e as autorias de DRF, Angular, dos livros de Percival/
Gregory e McKinney, dos artigos de Fowler/Nygard e do SEI. O artigo do SEI mantém
Mark Sherman e a data de 12/02/2024. Openpyxl e xlrd continuam apresentando
3.1.3 e 2.0.1 em seus manuais. O [manual Psycopg](https://www.psycopg.org/psycopg3/docs/)
e suas [notas](https://www.psycopg.org/psycopg3/docs/news.html) agora identificam
3.3.8; a descrição de 3.3.7.dev1 consultada em 30/10 permanece histórica em DB-03,
e o lock do Primora continua 3.3.6. Não houve instalação ou atualização de pacote.

As citações repetidas nos três catálogos foram conciliadas por escopo e remissões,
sem apagar fichas, IDs, URLs ou resultados históricos. A relação das fontes com
a arquitetura-alvo permanece no estudo principal da Etapa 4A; o catálogo
complementar preserva as entradas adicionais de autenticação e deploy.

