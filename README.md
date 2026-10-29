# Primora ETL

**Projeto integrador — Python, Django, pandas e qualidade de dados**  
**Entrega:** 15/11/2026 · **Etapa atual:** fundação e importação de dados brutos

Aplicação Django com página pública, autenticação nativa e importação privada de
cadastros em **CSV, XLS, XLSX e JSON**. O usuário recebe a pré-validação das 11
colunas, confirma a importação e consulta uma prévia. O arquivo original, seu hash
SHA-256 e os registros brutos são preservados no disco privado e no PostgreSQL.

Limpeza, validação cadastral de CNPJ, ViaCEP/IBGE, aprovação de correções, dashboard
analítico e hospedagem pertencem às próximas etapas. Não são executados nesta versão.

## Pré-requisitos

- Windows com PowerShell e Git; VS Code recomendado.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), para dependências e Python 3.12.
- Docker Desktop iniciado, com containers Linux e Docker Compose v2.
- Internet na primeira instalação para baixar Python, bibliotecas e PostgreSQL.

Instalação do uv pelo Windows Package Manager, caso necessário:

```powershell
winget install --id astral-sh.uv --exact
```

Reabra o terminal após instalar. `uv sync` baixa o Python indicado em `.python-version`
se necessário e cria `.venv` com as versões de `uv.lock`.

## Executar localmente

Na pasta do repositório, confirme a branch de desenvolvimento:

```powershell
git branch --show-current
# O desenvolvimento desta etapa ocorre exclusivamente em dev-rodrigo.
uv sync --locked
```

Na primeira configuração, copie o exemplo; preserve um `.env` que já exista:

```powershell
Copy-Item .env.example .env
uv run python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Edite `.env`: use a chave gerada em `DJANGO_SECRET_KEY` e defina uma senha local em
`POSTGRES_PASSWORD`. Os valores do exemplo são fictícios. Mantenha `DJANGO_DEBUG=True`
para execução HTTP exclusivamente local. `.env` e uploads estão ignorados no Git.

`POSTGRES_HOST=127.0.0.1` e `POSTGRES_PORT=5432` conectam o Django local ao container.
Se a porta estiver ocupada, altere **somente** `POSTGRES_PORT` no `.env`, por exemplo
para `55432`; Compose e Django usam a mesma variável. O banco é exposto apenas em localhost.

```powershell
docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Abra [http://127.0.0.1:8000/](http://127.0.0.1:8000/). O Admin está em `/admin/`,
e o login em `/conta/entrar/`. Use o superusuário para criar usuários comuns pelo Admin;
não há cadastro público nesta etapa.

Para interromper o banco conservando seus dados:

```powershell
docker compose stop db
```

O volume nomeado `postgres_data` preserva os dados. Alterar a senha no `.env` depois
da inicialização não altera a senha de um banco existente. Guarde o `.env` local
junto à configuração privada. Nenhum reset de volume é necessário para uso normal.

Se o Windows reservar a porta `8000`, use
`uv run python manage.py runserver 127.0.0.1:18080` e abra `http://127.0.0.1:18080/`.

## Utilizar a importação

1. Entre com seu usuário e abra **Importar arquivo**.
2. Selecione CSV, XLS, XLSX ou JSON. Para CSV, selecione `;` (padrão) ou `,`.
3. Envie. Se a planilha tiver várias abas, escolha uma e confira sua estrutura.
4. Confira linhas, colunas e mensagens. Erros estruturais impedem a confirmação.
5. Clique em **Confirmar importação** para persistir os registros brutos.
6. Veja até 20 registros na prévia ou baixe o original pelo link protegido.

Para experimentar, use [data/samples/clientes_exemplo.csv](data/samples/clientes_exemplo.csv),
com dois registros sintéticos. Ele não é a amostra original do desafio.

Cabeçalhos obrigatórios, em qualquer ordem:

```text
id_cliente;razao_social;cnpj;telefone;email;bairro_informado;cep;cidade;uf;data_cadastro;vendedor_responsavel
```

Campos vazios, colunas extras, espaços e CNPJ alfanumérico são preservados. Em Excel/JSON,
`id_cliente`, `cnpj`, `telefone` e `cep` precisam ser texto ou nulos; identificadores
numéricos são recusados para evitar perda silenciosa de zeros. Consulte o
[contrato de importação](docs/contrato-importacao-arquivos.md) para fórmulas, datas,
codificação e limites. Use dados sintéticos nas demonstrações.

Uploads usam nomes aleatórios em `data/private_uploads/` (ou `PRIVATE_UPLOAD_ROOT`),
sem URL pública. Detalhe, confirmação, seleção de aba e download filtram o proprietário.
Administradores autorizados inspecionam metadados, execuções e registros pelo Admin,
sem editá-los ou excluí-los. A prévia usa escape HTML e o download é um anexo binário.

## Testes e verificações

Com PostgreSQL iniciado e `.env` configurado:

```powershell
uv run pytest
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
```

Os testes usam dados sintéticos e um banco temporário `test_<POSTGRES_DB>`, criado
e removido pelo pytest-django. O usuário de banco precisa de `CREATEDB`; o usuário
criado pelo container local já permite isso. Uploads usam pasta temporária.
Não aponte os testes para produção.

Os leitores podem ser verificados sem PostgreSQL:

```powershell
uv run pytest tests/test_readers.py --noconftest
```

Os testes integrados verificam os quatro formatos, confirmação, preservação,
autorização, CSRF, escape HTML, erros, rollback e JSONB físico no PostgreSQL.
Resultados executados constam no [registro da etapa](docs/implementacao-etapa-1.md).

## Organização e bibliotecas

```text
apps/core/                 Página pública, login/logout e layout
apps/etl/                  Models, formulários e views de importação
apps/etl/services/         Pré-validação e persistência transacional
apps/etl/services/readers/ CSV, JSON e Excel limitados e pré-validados
apps/dashboard/            App reservada para as próximas etapas
config/                   Settings, URLs, WSGI e ASGI
templates/ e static/       HTML5, Bootstrap 5 e CSS local
tests/                    Testes sintéticos unitários e integrados
docs/                     Contrato, registro da etapa e planejamento preservado
```

| Biblioteca/ferramenta | Uso nesta etapa |
|---|---|
| Django 5.2 LTS | MVT, ORM, migrations, autenticação, CSRF e Admin |
| pandas | Representação tabular `dtype=object`, sem limpeza ou inferência de IDs |
| psycopg 3 | Conexão PostgreSQL e JSONB via `models.JSONField` |
| openpyxl / xlrd | Leitura XLSX / XLS sem execução de fórmulas |
| `csv` / `json` / `hashlib` | Estrutura CSV/JSON e SHA-256, biblioteca padrão |
| defusedxml | Proteção do parser XML das planilhas |
| python-dotenv | Configuração por `.env` sem versionar segredos |
| pytest / pytest-django | Testes unitários e integrados |
| xlwt (desenvolvimento) | Geração de XLS sintético para testes |
| Ruff (desenvolvimento) | Análise estática e formatação |
| uv / Docker Compose | Ambiente reprodutível e PostgreSQL 17 local |
| Bootstrap 5 / CSS local | Interface responsiva, com CSS local para uso sem CDN |

Relacionamento inicial: **usuário → ArquivoImportado → ExecucaoETL → RegistroBruto**.
Arquivos e execuções também registram o usuário responsável. O original usa
`FileField` privado; os valores brutos usam JSONB. Não há tabelas de clientes tratados
nem auditoria de alterações nesta etapa.

## Documentação técnica e planejamento

O contrato distingue o comportamento implementado na Etapa 1 dos requisitos
aprovados ainda pendentes. O registro da etapa reúne as evidências da entrega;
os demais documentos descrevem o sistema completo e suas próximas etapas.

| Documento | Conteúdo |
|---|---|
| [Registro da Etapa 1](docs/implementacao-etapa-1.md) | Arquivos entregues, modelos, decisões, testes executados e limitações |
| [Contrato de importação CSV, XLS, XLSX e JSON](docs/contrato-importacao-arquivos.md) | Pré-validação, formatos, segurança e diferenças entre implementação atual e regras aprovadas |
| [Análise e validações](docs/analise-validacoes.md) | Regras planejadas por coluna, padronização, CEP/bairro e condições de revisão |
| [ETL: demais nove colunas](docs/etl-transformacao-demais-colunas.md) | Transformações planejadas, CNPJ alfanumérico e bases futuras |
| [ETL: transformação de CEP e bairro](docs/etl-transformacao-cep-bairro.md) | Regras planejadas, APIs, revisão humana e cenários de teste |
| [Arquitetura proposta](docs/arquitetura-proposta.md) | Componentes e camadas lógicas do sistema completo |
| [Modelagem e fluxo ETL](docs/modelagem-dados-e-fluxo-etl.md) | Modelo completo de seis entidades; três implementadas nesta etapa |
| [Decisões técnicas](docs/decisoes-tecnicas.md) | ADRs e justificativas das tecnologias e regras aprovadas |
| [Hierarquia de bairros no dashboard — ADR-010](docs/adr-010-hierarquia-bairros-dashboard.md) | Bairro detalhado e agrupamento comercial planejados, preservando Norte/Sul/I/II |
| [Plano de testes](docs/plano-de-testes.md) | Cenários funcionais, de dados, APIs e segurança do sistema completo |
| [Orientações para dados](data/README.md) | Cuidados com amostras, uploads e versionamento |

## Diretrizes aprovadas para as próximas etapas

- Correções determinísticas terão auditoria por campo; conflitos e ambiguidades
  dependerão de aprovação/rejeição, preservando os originais.
- CEP usará ViaCEP como referência e BrasilAPI como alternativa; divergências de
  bairro não serão sobrescritas silenciosamente. O agrupamento comercial preservará
  o bairro detalhado, inclusive Norte/Sul/I/II.
- O tratamento de CNPJ seguirá a ADR-011 para formatos numérico e alfanumérico;
  nesta etapa, o conteúdo recebido é apenas preservado como texto.
- Datas tratadas serão armazenadas em `DATE` e apresentadas em `DD/MM/AAAA`, com
  horários de auditoria em `America/Sao_Paulo`.
- Landing/Bronze/Silver/Gold serão camadas lógicas, sem exigir um data warehouse
  ou data lake completo. Render/Supabase ficam para hospedagem posterior.
- As futuras telas de ETL, auditoria, exportação e revisão exigirão autenticação.
  Consultas externas terão testes com mocks para execução local reproduzível.

A equipe deve revisar as regras e registrar suas mudanças em Pull Requests.
Limpeza, enriquecimento, revisão e indicadores exigem implementação e validação
próprias; os documentos de planejamento não significam que já estejam disponíveis.
