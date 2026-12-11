<div align="center">

# Primora ETL

**Importação, qualidade e rastreabilidade de dados cadastrais**

**Projeto Integrador · Instituto Federal de Brasília (IFB) · 2026**

[![CI · Backend e Frontend](https://github.com/RodrigoDSouza/Primora-ETL/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/RodrigoDSouza/Primora-ETL/actions/workflows/ci.yml)

[Conheça o projeto](#sobre-o-projeto) · [Demonstração](#demonstração) · [Arquitetura](#arquitetura) · [Executar localmente](#executar-localmente) · [Documentação](#documentação)

</div>

---

## Sobre o projeto

Planilhas cadastrais de fontes diferentes podem trazer formatos inconsistentes, campos ausentes e valores ambíguos. O **Primora ETL** é uma aplicação web de importação, validação, tratamento e exportação de dados cadastrais. Recebe arquivos **CSV, XLS, XLSX e JSON**, preserva o conteúdo original e permite acompanhar o processamento até obter registros elegíveis para utilização.

A interface Angular organiza a jornada em **Extração → Validação → Carga**. O backend Django expõe uma **API REST**, executa regras de qualidade em Python/pandas, registra transformações e correções e utiliza PostgreSQL para persistir os dados e o histórico.

As regras registram ocorrências por campo. A camada Gold usa os valores efetivos e as evidências de revisão para calcular a elegibilidade dos registros.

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
graph TD;
    U["Usuário"] --> FE["Angular 22 · TypeScript · Bootstrap"];
    FE -->|"HTTP / JSON"| API["Django REST Framework · API /api/v1/"];
    API --> ETL["Serviços ETL · Python / pandas"];
    ETL --> B["Bronze · originais preservados"];
    B --> S["Silver · normalização e validação"];
    S --> C["Correções versionadas e revalidação"];
    C --> G["Gold · projeção lógica / elegibilidade"];
    G --> EXP["Exportação CSV / XLSX / JSON"];
    API <--> ORM["Django ORM / psycopg"];
    ETL <--> ORM;
    ORM <--> PG[("PostgreSQL 17")];
    DC["Docker Compose"] -.-> PG;
    VOL[("Volume postgres_data")] --- PG;
```

### Camadas de dados

| Camada | O que registra |
| --- | --- |
| **Bronze** | Arquivo recebido e linhas de origem, preservados para rastrear e reproduzir a importação. |
| **Silver** | Dados tratados, resultados de validação e alterações auditadas. Correções versionadas passam por revalidação. |
| **Gold** | Projeção em memória dos valores efetivos, indicadores e elegibilidade. A exportação usa uma referência SHA-256 da projeção. |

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

### Stack em destaque

**Frontend**

![Angular 22](https://img.shields.io/badge/Angular%2022-DD0031?style=flat-square&logo=angular&logoColor=white) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white) ![Bootstrap 5](https://img.shields.io/badge/Bootstrap%205-7952B3?style=flat-square&logo=bootstrap&logoColor=white) ![RxJS](https://img.shields.io/badge/RxJS-B7178C?style=flat-square&logo=reactivex&logoColor=white)

**Backend e dados**

![Python 3.12](https://img.shields.io/badge/Python%203.12-3776AB?style=flat-square&logo=python&logoColor=white) ![Django 5.2](https://img.shields.io/badge/Django%205.2-092E20?style=flat-square&logo=django&logoColor=white) ![Django REST Framework](https://img.shields.io/badge/Django%20REST%20Framework-A30000?style=flat-square&logo=django&logoColor=white) ![pandas](https://img.shields.io/badge/pandas-150458?style=flat-square&logo=pandas&logoColor=white) ![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL%2017-4169E1?style=flat-square&logo=postgresql&logoColor=white)

**Ambiente e qualidade**

![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white) ![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white) ![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white) ![Ruff](https://img.shields.io/badge/Ruff-D7FF64?style=flat-square&logo=ruff&logoColor=white) ![Vitest](https://img.shields.io/badge/Vitest-6E9F18?style=flat-square&logo=vitest&logoColor=white)

Os ícones destacam as ferramentas principais confirmadas nas dependências e no CI. A tabela abaixo apresenta outras bibliotecas e a finalidade de cada camada.

### Detalhamento técnico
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

**Pré-requisitos:** Git, Python gerenciado pelo [uv](https://docs.astral.sh/uv/), Node.js 22 e npm compatíveis com Angular 22 e Docker Desktop com Compose v2. Instruções abaixo para **PowerShell no Windows**.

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
uv run ruff format --check .
uv run pytest

# Na pasta frontend
cd frontend
npm run build
npm test -- --watch=false
```

Configure o PostgreSQL local com um usuário que possa criar o banco de testes do Django.

## Fluxo de uso

1. **Extração:** selecione um arquivo CSV, XLS, XLSX ou JSON.
2. **Validação:** confira a estrutura, os dados originais e os alertas.
3. **Carga:** confirme a importação, processe o ETL e acompanhe os registros.
4. **Revisão:** corrija valores permitidos, preserve o histórico e solicite revalidação.
5. **Gold:** consulte a elegibilidade e as ocorrências bloqueantes.
6. **Exportação:** obtenha o CSV tratado quando as condições do fluxo estiverem satisfeitas.

Exemplo de arquivo sintético: [`data/samples/clientes_exemplo.csv`](data/samples/clientes_exemplo.csv). Os campos esperados, limites e restrições estão no [contrato de importação](docs/contrato-importacao-arquivos.md).

## Testes e integração contínua

O pipeline [GitHub Actions — CI](.github/workflows/ci.yml) executa verificações do **Django e PostgreSQL** (configuração, migrations, Ruff e pytest) e do **Angular** (compilação e testes) em pull requests e atualizações da `main`.

## Demonstração

Capturas da aplicação Angular em execução local com Django e PostgreSQL, usando exclusivamente dados sintéticos. [Reproduzir a demonstração](docs/screenshots/README.md)

![Página inicial do Primora ETL com a apresentação do fluxo](docs/screenshots/01-inicio.png)
*Início. Visão geral do percurso do arquivo de origem até a carga.*

| Extração | Validação |
| --- | --- |
| ![Seleção do arquivo CSV sintético e do delimitador](docs/screenshots/02-extracao.png) | ![Resumo da validação estrutural e prévia da linha original](docs/screenshots/03-validacao.png) |
| Arquivo selecionado para envio e validação oficial. | Estrutura reconhecida, alertas e prévia dos dados originais. |

| Carga | Correção de registro |
| --- | --- |
| ![Indicadores da carga e registro com pendência bloqueante](docs/screenshots/04-carga.png) | ![Editor de CNPJ no painel de detalhe do registro](docs/screenshots/05-correcao.png) |
| O lote processado mostra a pendência que bloqueia a exportação. | A interface exibe a ocorrência e o campo para corrigir o valor. |

![Painel de exportação após a geração e o download do CSV tratado](docs/screenshots/06-exportacao.png)
*Exportação. O CSV tratado foi baixado após a correção e a revalidação do lote.*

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
| Portfólio e roteiro de apresentação | [Apresentação profissional](docs/apresentacao-profissional.md) |
| Fluxo Angular, Extração/Validação/Carga | [Contrato do frontend](docs/contrato-fluxo-etl-frontend.md) |
| Importação e formatos | [Contrato de importação](docs/contrato-importacao-arquivos.md) |
| Regras de CEP e bairro | [Tratamento de CEP e bairro](docs/etl-transformacao-cep-bairro.md) |
| Gold e elegibilidade | [Projeção Gold](docs/etapa-5b-gold.md) |
| Exportação e SHA-256 | [Exportação Gold](docs/etapa-5c-exportacao-gold.md) |
| Autenticação e endpoints | [API REST](docs/etapa-4b-api-rest.md) |
| Arquitetura e justificativas | [Estudo de arquitetura](docs/etapa-4a/README.md) |
| Histórico técnico do README | [Documentação anterior preservada](docs/readme-historico-tecnico-2026.md) |

*Alguns documentos registram decisões e estados históricos de etapas anteriores: consulte o código atual para distinguir o comportamento implementado da proposta original.*

## Contribuições para Engenharia de Dados

- **Linhagem.** Relaciona registros tratados ao arquivo, à linha original e à execução de processamento.
- **Qualidade verificável.** Regras de normalização e validação geram ocorrências por campo. Correções versionadas e revalidação documentam a revisão.
- **Reprodutibilidade.** Snapshots e referências SHA-256 permitem identificar o conjunto projetado para exportação.

## Equipe e contexto acadêmico

Desenvolvido como **Projeto Integrador do Instituto Federal de Brasília (IFB)** em 2026, em colaboração entre **Rodrigo e Valter**.

<table align="center">
  <tr>
    <td align="center" width="260">
      <img src="docs/equipe/rodrigo.jpg" width="100" height="100" alt="Foto de Rodrigo Duarte de Souza" />
      <p><strong>Rodrigo Duarte de Souza</strong></p>
      <a href="https://www.linkedin.com/in/rodrigo-duarte-souza">
        <img src="https://img.shields.io/badge/LinkedIn-Ver%20perfil-0A66C2?style=flat-square&logo=linkedin&logoColor=white" alt="Abrir LinkedIn de Rodrigo" />
      </a>
    </td>
    <td align="center" width="260">
      <img src="docs/equipe/valter.jpg" width="100" height="100" alt="Foto de Valter Júnio Pereira Silva" />
      <p><strong>Valter Júnio Pereira Silva</strong></p>
      <a href="https://www.linkedin.com/in/valter-jps/">
        <img src="https://img.shields.io/badge/LinkedIn-Ver%20perfil-0A66C2?style=flat-square&logo=linkedin&logoColor=white" alt="Abrir LinkedIn de Valter" />
      </a>
    </td>
  </tr>
</table>

O projeto demonstra conceitos de engenharia e qualidade de dados, desenvolvimento web, APIs REST, modelagem relacional, rastreabilidade e testes.
