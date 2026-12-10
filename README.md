<div align="center">

# Primora ETL

### De dados brutos a informações confiáveis, auditáveis e prontas para uso.

**Projeto Integrador · Instituto Federal de Brasília (IFB) · 2026**

**Python 3.12 · Django 5.2 · Django REST Framework · Angular 22 · pandas · PostgreSQL 17 · Docker Compose**

[Conheça o projeto](#sobre-o-projeto) · [Funcionalidades](#funcionalidades) · [Arquitetura](#arquitetura) · [Executar localmente](#executar-localmente) · [Documentação](#documentação)

</div>

---

## Sobre o projeto

O **Primora ETL** é uma aplicação web de importação, validação, tratamento e exportação de dados cadastrais. Recebe arquivos **CSV, XLS, XLSX e JSON**, preserva o conteúdo original e permite acompanhar o processamento até obter registros elegíveis para utilização.

A interface Angular organiza a jornada em **Extração → Validação → Carga**. O backend Django expõe uma **API REST**, executa regras de qualidade em Python/pandas, registra transformações e correções e utiliza PostgreSQL para persistir os dados e o histórico.

O diferencial do projeto é a **rastreabilidade**: um dado não é silenciosamente substituído por uma suposição. As regras são explícitas, ocorrências são registradas e a camada Gold calcula a elegibilidade a partir dos valores efetivos e de evidências de revisão.

> **Escopo:** projeto acadêmico em evolução, executado localmente. Não há implantação pública de produção documentada. A consulta a serviços postais externos é opcional e desabilitada por padrão. A validação de CNPJ é matemática e não consulta a situação cadastral na Receita Federal.

## Funcionalidades

| Área | O que o sistema oferece |
| --- | --- |
| **Extração** | Upload de arquivos CSV, XLS, XLSX e JSON, configuração de delimitador e seleção de aba quando aplicável. |
| **Validação** | Pré-validação estrutural, prévia dos registros originais e identificação de inconsistências antes da confirmação. |
| **Carga** | Processamento ETL, acompanhamento por execução, listagem paginada, correções diretas, histórico e revalidação. |
| **Qualidade de dados** | Normalização e verificação de CNPJ numérico/alfanumérico, CEP, telefone, e-mail, datas, UF, cidade e bairro. |
| **Bairros** | Padronização contextual do DF, preservação de subdivisões e agrupamento para análise. |
| **Auditoria** | Histórico de execuções, alterações por campo e eventos operacionais, com controle de acesso. |
| **Gold** | Projeção lógica em memória com valores efetivos, ocorrências bloqueantes, indicadores e SHA-256 de referência. |
| **Exportação** | Serviço de exportação em CSV, XLSX e JSON; fluxo Angular com download CSV condicionado à elegibilidade do lote. |
| **Segurança** | Sessões Django via DRF, permissões por proprietário, proteção CSRF e armazenamento privado dos uploads. |

### Exemplo de tratamento

| Campo | Valor original | Resultado / comportamento |
| --- | --- | --- |
| CEP | `00123-000` | Normalização para `00123000`, preservando zeros à esquerda. |
| UF | `df` | Padronização para `DF`. |
| Bairro | `taguatinga norte` | Padronização para `Taguatinga Norte`, com agrupamento `Taguatinga`. |
| Valor ambíguo | Data ou endereço sem evidência suficiente | Alerta/erro e revisão, **sem adivinhação**. |

*Exemplos ilustrativos das regras; o resultado final depende do contexto do registro.*

## Arquitetura

```mermaid
flowchart TD
    U["Usuário"] --> FE["Angular 22 · TypeScript · Bootstrap"]
    FE -->|"HTTP / JSON"| API["Django REST Framework · API /api/v1/"]
    API --> ETL["Serviços ETL · Python / pandas"]
    ETL --> B["Bronze · originais preservados"]
    B --> S["Silver · normalização e validação"]
    S --> C["Correções versionadas e revalidação"]
    C --> G["Gold · projeção lógica / elegibilidade"]
    G --> EXP["Exportação CSV / XLSX / JSON"]
    API <--> ORM["Django ORM / psycopg"]
    ETL <--> ORM
    ORM <--> PG[("PostgreSQL 17")]
    DC["Docker Compose"] -.-> PG
    VOL[("Volume postgres_data")] --- PG
```

**Bronze, Silver e Gold são camadas conceituais**, não três bancos de dados, tabelas ou diretórios separados. O arquivo e as linhas originais permanecem preservados. A Silver persiste snapshots tratados e auditoria; a Gold **não cria uma tabela física**: recalcula valores efetivos e elegibilidade em memória.

Na Gold, a lógica central é: **um registro é elegível quando não possui ocorrências bloqueantes**. Alertas específicos podem ser não bloqueantes. A projeção utiliza **SHA-256**, algoritmo de resumo criptográfico, para apoiar a identificação reproduzível do conteúdo; isso não equivale a assinatura digital.

### Organização do repositório

```text
Primora-ETL/
├── apps/
│   ├── api/                      # Endpoints, serializers e autenticação REST
│   ├── core/                     # Funcionalidades gerais do Django
│   └── etl/
│       ├── models.py             # Modelos PostgreSQL via Django ORM
│       └── services/
│           ├── imports.py        # Importação e Bronze
│           ├── normalization.py  # Regras de tratamento
│           ├── processing.py     # Orquestração e persistência da Silver
│           ├── gold.py           # Projeção e elegibilidade Gold
│           ├── exports.py        # Exportação
│           └── review.py         # Revisões e decisões
├── frontend/
│   └── src/app/                  # Telas, componentes e serviços Angular
├── config/                       # Settings e rotas Django
├── data/samples/                 # Arquivos de exemplo sintéticos
├── docs/                         # Contratos e decisões de arquitetura
├── tests/                        # Testes Python
├── compose.yaml                  # PostgreSQL e volume persistente
├── pyproject.toml                # Dependências Python
└── README.md
```

## Tecnologias

| Camada | Tecnologias e finalidade |
| --- | --- |
| Frontend | **Angular 22**, **TypeScript**, **Bootstrap 5**, **RxJS**, HTTP Client |
| Backend/API | **Python 3.12**, **Django 5.2**, **Django REST Framework** |
| Transformação | **pandas** e regras Python; **openpyxl**, **xlrd**, **phonenumbers**, **email-validator** |
| Banco | **PostgreSQL 17**, **Django ORM**, **psycopg 3** |
| Ambiente | **Docker Compose** (banco), **uv**, **npm** |
| Qualidade | **pytest**, **pytest-django**, **Ruff**; **Vitest** para testes Angular |
| API e documentação | **drf-spectacular / OpenAPI**, com disponibilidade configurável |

## Executar localmente

**Pré-requisitos:** Git, Python gerenciado pelo [uv](https://docs.astral.sh/uv/), Node.js/npm compatíveis com Angular 22 e Docker Desktop com Compose v2. Instruções abaixo para **PowerShell no Windows**.

### 1. Clonar e preparar dependências

```powershell
git clone https://github.com/RodrigoDSouza/Primora-ETL.git
cd Primora-ETL
uv sync --locked
```

### 2. Configurar variáveis de ambiente

```powershell
Copy-Item .env.example .env
```

Abra o `.env` e substitua **`DJANGO_SECRET_KEY`** e **`POSTGRES_PASSWORD`** por valores aleatórios locais. Exemplo de geração:

```powershell
uv run python -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64)); print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(32))"
```

Não publique o `.env`, senhas ou dados pessoais.

### 3. Iniciar o banco e o backend

```powershell
docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

O backend estará em **http://127.0.0.1:8000/**. A conexão Django/PostgreSQL é configurada em `config/settings.py`. O Compose publica o PostgreSQL apenas em localhost; o volume nomeado `postgres_data` preserva seus arquivos quando os contêineres são recriados **sem excluir o volume**.

### 4. Iniciar o frontend Angular

Em **outro terminal**, na raiz do repositório:

```powershell
cd frontend
npm ci
npm start
```

Acesse **http://localhost:4200/**.

O proxy de desenvolvimento em `frontend/proxy.conf.json` encaminha chamadas `/api` e `/conta` ao Django na porta 8000. Mantenha o backend e o PostgreSQL em execução.

> **Importante:** `docker compose` neste repositório inicia o **PostgreSQL**; não empacota automaticamente Django e Angular.

### 5. Executar verificações

Com o ambiente de teste e PostgreSQL disponíveis:

```powershell
# Na raiz do projeto
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run pytest

# Na pasta frontend
cd frontend
npm run build
npm test
```

Esses comandos estão documentados como forma de validação; **esta atualização de README não comprova uma execução atual bem-sucedida da suíte**. Os testes de integração do Django usam banco PostgreSQL de teste; não execute contra bases de produção.

## Fluxo de uso

1. **Extração:** selecione um arquivo CSV, XLS, XLSX ou JSON.
2. **Validação:** confira a estrutura, os dados originais e os alertas.
3. **Carga:** confirme a importação, processe o ETL e acompanhe os registros.
4. **Revisão:** corrija valores permitidos, preserve o histórico e solicite revalidação.
5. **Gold:** consulte a elegibilidade e as ocorrências bloqueantes.
6. **Exportação:** obtenha o CSV tratado quando as condições do fluxo estiverem satisfeitas.

Exemplo de arquivo sintético: [`data/samples/clientes_exemplo.csv`](data/samples/clientes_exemplo.csv). Os campos esperados, limites e restrições estão no [contrato de importação](docs/contrato-importacao-arquivos.md).

## Qualidade e demonstração visual

O pipeline [GitHub Actions — CI](.github/workflows/ci.yml) executa verificações do **Django e PostgreSQL** (configuração, migrations, Ruff e pytest) e do **Angular** (compilação e testes) em pull requests e atualizações da `main`.

**Capturas reais das telas:** consulte o [roteiro de captura segura](docs/screenshots/README.md). As imagens serão acrescentadas ao README após reprodução das telas com dados sintéticos. O diagrama acima representa a arquitetura; ele não é uma captura da interface.

## Segurança e limites

- Autenticação por **sessão Django**, integrada ao DRF; operações de escrita protegidas por **CSRF**.
- Controle de acesso por usuário proprietário dos arquivos e execuções; uploads armazenados fora do diretório público.
- Regras determinísticas preservam o bruto; correções humanas e eventos operacionais mantêm rastreabilidade.
- O enriquecimento de CEP é **opcional**, com limites de chamadas e uso de ViaCEP/BrasilAPI mediante configuração.
- Verificação matemática de CNPJ não prova existência, titularidade nem situação cadastral.
- O volume Docker **não substitui backup**.
- Não há IA generativa integrada ao fluxo principal nem hospedagem pública de produção confirmada.

## Documentação

| Tema | Referência |
| --- | --- |
| Fluxo Angular, Extração/Validação/Carga | [Contrato do frontend](docs/contrato-fluxo-etl-frontend.md) |
| Importação e formatos | [Contrato de importação](docs/contrato-importacao-arquivos.md) |
| Regras de CEP e bairro | [Tratamento de CEP e bairro](docs/etl-transformacao-cep-bairro.md) |
| Gold e elegibilidade | [Projeção Gold](docs/etapa-5b-gold.md) |
| Exportação e SHA-256 | [Exportação Gold](docs/etapa-5c-exportacao-gold.md) |
| Autenticação e endpoints | [API REST](docs/etapa-4b-api-rest.md) |
| Arquitetura e justificativas | [Estudo de arquitetura](docs/etapa-4a/README.md) |
| Histórico técnico do README | [Documentação anterior preservada](docs/readme-historico-tecnico-2026.md) |

*Alguns documentos registram decisões e estados históricos de etapas anteriores: consulte o código atual para distinguir o comportamento implementado da proposta original.*

## Evolução do projeto

Próximas melhorias de engenharia e apresentação: automatizar validações no GitHub Actions, publicar capturas reais das telas com dados sintéticos, consolidar a documentação de componentes e registrar resultados reproduzíveis de teste e implantação.

## Equipe e contexto acadêmico

Desenvolvido como **Projeto Integrador do Instituto Federal de Brasília (IFB)** em 2026, em colaboração entre **Rodrigo e Valter**.

O projeto demonstra conceitos de engenharia e qualidade de dados, desenvolvimento web, APIs REST, modelagem relacional, rastreabilidade e testes.

---

<div align="center">
  <sub>Primora ETL · Transformar dados preservando sua história.</sub>
</div>
