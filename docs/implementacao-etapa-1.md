# Registro de implementação — etapa 1

> **Registro histórico — entrega de 29/10/2026.** Arquitetura, modelos, resultados e pendências abaixo referem-se à Etapa 1. Evoluções funcionais estão nos registros seguintes, até a [auditoria detalhada](auditoria-detalhada.md). A [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) definem a futura transição DRF/Angular; não substituem os resultados desta entrega.

Implementação local em **29/10/2026**, exclusivamente na branch `dev-rodrigo`.
A árvore inicial estava limpa. Nenhum commit, push, merge ou Pull Request foi feito.

## Resultado entregue

- Django 5.2 LTS com Python 3.12, ambiente uv e lock gerado pela ferramenta.
- PostgreSQL 17 em Docker Compose, exposto somente em localhost, com volume persistente.
- Página pública, login/logout nativos e páginas de importação protegidas por usuário.
- Upload CSV/XLS/XLSX/JSON, pré-validação, confirmação explícita e prévia de até 20 registros.
- Arquivo privado original, SHA-256, metadados, execução e registros brutos em JSONB.
- Migrations e Admin somente leitura para inspeção dos três modelos.
- Limites de upload e leitura, verificações de conteúdo, CSRF e escape HTML.

O `docs/contrato-importacao-arquivos.md` referido no pedido não existia no checkout.
Foi criado com as regras fornecidas e as políticas conservadoras necessárias à leitura.
Os cinco documentos de planejamento e `data/README.md` foram preservados integralmente.

## Estrutura e decisões

MVT: views controlam HTTP e autorização; formulários validam opções e upload;
serviços leem e persistem; models descrevem o banco. As views não manipulam DataFrames.

Os leitores foram agrupados em `base.py` e `dispatch.py`: quatro formatos não
exigem classes/adaptadores separados nesta etapa. `dashboard` contém somente AppConfig.
O Compose executa apenas o banco, conforme o ambiente Windows solicitado.

O upload original é salvo antes da confirmação. A pré-validação guarda somente
metadados do resultado, sem duplicar todos os registros na sessão ou em outro arquivo.
Ao confirmar, o serviço verifica novamente o SHA-256 e relê o original. Um bloqueio
de linha (`select_for_update`) e uma restrição de unicidade impedem confirmações
duplicadas. O lote bruto usa uma transação com savepoint; falhas desfazem todas as
linhas e conservam a execução com mensagem segura para nova tentativa.

## Modelos e relacionamentos

```mermaid
erDiagram
    USUARIO ||--o{ ARQUIVO_IMPORTADO : envia
    USUARIO ||--o{ EXECUCAO_ETL : confirma
    ARQUIVO_IMPORTADO ||--o{ EXECUCAO_ETL : possui
    EXECUCAO_ETL ||--o{ REGISTRO_BRUTO : contem
```

- **ArquivoImportado:** UUID, proprietário, nome original, formato, tamanho, SHA-256,
  FileField privado, upload, resultado estrutural, colunas, contagem, aba e separador.
- **ExecucaoETL:** UUID, arquivo, usuário, início/fim, status, total e erro resumido.
  Nesta etapa o nome ETL identifica a execução de entrada; não há transformações.
- **RegistroBruto:** execução, posição do registro a partir de 1, JSONB e status de leitura.
  Restrição única em `(execucao, numero_linha)` e número positivo.

As relações usam `PROTECT` para evitar exclusões em cascata dos originais. O Admin
não permite criar, editar ou excluir esses modelos. Administradores com permissão
podem inspecionar os dados de todos os usuários; as telas comuns são individuais.

## Arquivos criados e modificados

| Área | Arquivos |
|---|---|
| Modificados | `README.md`, `.gitignore` |
| Ambiente (novos) | `.env.example`, `.python-version`, `pyproject.toml`, `uv.lock`, `compose.yaml`, `manage.py` |
| Configuração | `config/__init__.py`, `settings.py`, `urls.py`, `wsgi.py`, `asgi.py` |
| Aplicações | `apps/__init__.py`; `apps/core/{__init__,apps,views,urls}.py`; `apps/dashboard/{__init__,apps}.py` |
| Importação | `apps/etl/{__init__,apps,models,forms,views,urls,admin,storage,upload_handlers}.py` |
| Serviços | `apps/etl/services/{__init__,imports}.py`; `readers/{__init__,base,dispatch}.py` |
| Banco | `apps/etl/migrations/__init__.py`, `0001_initial.py` |
| Interface | `templates/base.html`, `core/home.html`, `registration/login.html`, `etl/upload.html`, `etl/detail.html`; `static/css/primora.css` |
| Testes | `tests/{__init__,conftest,test_readers,test_upload_flow,test_integrity}.py` |
| Documentação e exemplo | Este registro, `docs/contrato-importacao-arquivos.md`, `data/samples/clientes_exemplo.csv` |

Os caminhos abreviados nas linhas de configuração, serviços, banco e interface
continuam relativos ao primeiro diretório da respectiva linha.

Artefatos locais ignorados: `.env` com chave e senha geradas, `.venv`, uv/Python/cache
em `.tools`, capturas de revisão visual e uploads temporários dos testes. O banco
fica em volume Docker. Nenhuma credencial local foi adicionada a arquivos versionáveis.

## Bibliotecas

| Biblioteca | Finalidade |
|---|---|
| Django 5.2 LTS | HTTP, MVT, autenticação, ORM, CSRF, migrations e Admin |
| pandas | DataFrame com `dtype=object`, sem inferir/limpar valores cadastrais |
| psycopg 3 | Driver PostgreSQL e JSONB pelo JSONField Django |
| openpyxl / xlrd | Leitura XLSX / XLS sem executar fórmulas ou macros |
| defusedxml | Parser XML protegido para XLSX |
| python-dotenv | Configuração local ignorada no Git |
| `csv`, `json`, `hashlib`, `zipfile` | Estrutura tabular, JSON, integridade e inspeção ZIP |
| pytest / pytest-django | Testes sem dados pessoais reais |
| xlwt | Criar XLS sintético durante os testes |
| Ruff | Análise estática e formatação |
| Bootstrap 5.3.3 e CSS local | Interface responsiva, sem dependência de JavaScript |

Dependências e faixas estão em `pyproject.toml`; versões exatas e hashes em `uv.lock`.
O Bootstrap usa CDN com SRI; o CSS próprio mantém a apresentação básica sem internet.

## Verificações executadas

Ambiente efetivo: Python **3.12.16**, Django **5.2.18**, uv **0.13.6**, PostgreSQL **17**.

**97 testes passaram em 21,11 segundos; zero falhas, zero ignorados.**

| Grupo | Resultado |
|---|---:|
| Leitores: formatos, colunas, valores, limites, ZIP/XML e corrupção | 49 passaram |
| Fluxo HTTP: autenticação, upload, confirmação, prévia, download, CSRF e JSONB | 37 passaram |
| Integridade: hash, rollback/retry, aba, Admin, isolamento e unicidade | 11 passaram |

A suíte integrada utilizou PostgreSQL real, incluindo verificação de
`information_schema.columns` para confirmar `dados_originais` como **jsonb**.
O teste de falha parcial insere uma linha antes de simular erro, comprova rollback
completo e confirma que a nova tentativa conclui uma única vez.

Comando completo usado nesta sessão:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .tools/pytest-full
```

Também passaram:

- `manage.py migrate --noinput`: todas as migrations aplicadas.
- `manage.py check`: nenhum problema.
- `manage.py makemigrations --check --dry-run`: nenhuma migration pendente.
- `ruff check .` e `ruff format --check .`.
- `uv lock --check` e `uv sync --locked --offline` com cache local configurado.
- `git diff --check`; `.env`, `.tools` e uploads confirmados como ignorados.
- HTTP real: home, login e CSS retornaram **200**; home conferida visualmente no Edge.

As permissões do sandbox exigiram execução autorizada dos testes que criam pastas
temporárias e acessam o Docker. Todos esses testes foram executados; nenhum ficou
pendente de infraestrutura. Não foram usados serviços de banco externos.

## Execução nesta máquina

O uv foi instalado localmente em `.tools/uv.exe`, sem alterar o PATH global. O
PostgreSQL está preparado, com migrations aplicadas. Nenhum usuário persistente de
aplicação foi criado: escolha suas credenciais no comando interativo de superusuário.

A porta 5432 já estava ocupada; apenas o `.env` privado deste projeto usa **55432**.
O Windows reserva a porta 8000; a verificação HTTP usou **18080**. Para iniciar:

```powershell
docker compose up -d --wait db
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:18080
```

Abra `http://127.0.0.1:18080/`. O arquivo sintético
`data/samples/clientes_exemplo.csv` permite experimentar o fluxo. Para outra máquina,
siga a instalação com uv descrita no README; as alternativas de portas são opcionais.

## Limitações e próximas atividades

- Processamento síncrono com limites: 10 MiB, 50 mil registros, 200 colunas,
  2 milhões de células e 50 MiB descompactados para XLSX.
- Identificadores numéricos em JSON/Excel são recusados; a origem deve fornecê-los como texto.
- Datas/horas nativas Excel viram ISO no JSONB. Fórmulas XLSX permanecem texto;
  XLS preserva o valor armazenado, e o original conserva a expressão.
- JSONB não é uma cópia dos bytes: detalhes de formatação permanecem no original.
- Sem cadastro público, filas, retenção automática de arquivos ou configuração de hospedagem.
- Limpeza, CNPJ, APIs de CEP/IBGE, clientes tratados, auditoria por alteração, revisão
  humana e dashboard continuam reservados às etapas seguintes.

Próximas atividades: revisar as regras planejadas em equipe, definir o contrato dos
dados tratados e implementar transformações com auditoria em uma etapa separada.

Referências técnicas consultadas: [segurança no Django 5.2](https://docs.djangoproject.com/en/5.2/topics/security/),
[PostgreSQL e psycopg no Django 5.2](https://docs.djangoproject.com/en/5.2/ref/databases/#postgresql-notes)
e [instalação do uv](https://docs.astral.sh/uv/getting-started/installation/).

## Fundamentação técnica e decisões do projeto

Revisão de fontes em 30/10/2026; os resultados e comandos históricos acima foram preservados.

| Entrega | Fonte e finalidade | Evidência no código |
|---|---|---|
| Autenticação e segurança | [Django auth](referencias-bibliograficas.md#dj-01), [segurança](referencias-bibliograficas.md#dj-05) e [uploads](referencias-bibliograficas.md#dj-06) | `apps/core/urls.py`, views protegidas e upload handlers |
| Original e integridade | [hashlib](referencias-bibliograficas.md#py-04) e [compare_digest](referencias-bibliograficas.md#py-10) | `services/imports.py`; armazenamento privado e propriedade são escolhas explícitas locais |
| Quatro formatos | [csv](referencias-bibliograficas.md#py-02), [json](referencias-bibliograficas.md#py-03), [openpyxl](referencias-bibliograficas.md#io-01), [xlrd](referencias-bibliograficas.md#io-02) e [XML protegido](referencias-bibliograficas.md#io-03) | `services/readers/dispatch.py` |
| Persistência | [JSONField/DateField](referencias-bibliograficas.md#dj-03), [JSONB](referencias-bibliograficas.md#db-01), [psycopg](referencias-bibliograficas.md#db-03) e [transações](referencias-bibliograficas.md#dj-04) | `models.py` e serviços de importação |
| Ambiente local | [uv](referencias-bibliograficas.md#uv-02), [Compose](referencias-bibliograficas.md#ops-01), [volumes](referencias-bibliograficas.md#ops-03) e [dotenv](referencias-bibliograficas.md#env-01) | `pyproject.toml`, `uv.lock`, `compose.yaml`, `config/settings.py` |
| Interface e testes | [Bootstrap](referencias-bibliograficas.md#web-01), [HTML](referencias-bibliograficas.md#web-02), [pytest](referencias-bibliograficas.md#test-01) e [pytest-django](referencias-bibliograficas.md#test-02) | Templates e `tests/` |

As bibliotecas fundamentam os mecanismos; onze colunas, limite de 10 MiB,
separadores, confirmação, autorização por proprietário e prévia de 20 registros
são decisões internas do [contrato](contrato-importacao-arquivos.md).
As fontes não demonstram, por si, sucesso de testes nem validação cadastral.
Metadados e diferenças entre edição consultada e versão do lock estão na
[bibliografia consolidada](referencias-bibliograficas.md).
