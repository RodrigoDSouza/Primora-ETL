# Primora ETL

**Projeto integrador — Python, Django, pandas e qualidade de dados**  
**Entrega:** 15/11/2026 | **Situação:** planejamento e documentação | **Equipe:** dupla

## Objetivo

Desenvolver uma aplicação web para importar cadastros de clientes em **CSV, XLS, XLSX e JSON**, identificar inconsistências, limpar e enriquecer informações com **pandas**, armazenar dados e auditoria em **PostgreSQL** e apresentar indicadores e revisões em páginas Django.

> **Atenção:** o sistema ainda não foi implementado. Este repositório contém a análise e as decisões propostas para revisão da equipe.

## Documentação

| Documento | Conteúdo |
|---|---|
| [Análise e validações](docs/analise-validacoes.md) | Regras por coluna, padronização, validação de CEP e bairro, condições de revisão |
| [Contrato de importação CSV, XLS, XLSX e JSON](docs/contrato-importacao-arquivos.md) | Pré-validação, regras de esquema, formatos e tratamento de falhas |
| [ETL: demais nove colunas](docs/etl-transformacao-demais-colunas.md) | Inclui suporte a CNPJ alfanumérico e bases futuras |
| [ETL: transformação de CEP e bairro](docs/etl-transformacao-cep-bairro.md) | Especificação detalhada das regras, integração com APIs, revisão humana e cenários de teste |
| [Arquitetura proposta](docs/arquitetura-proposta.md) | Componentes e camadas lógicas | 
| [Modelagem e fluxo ETL](docs/modelagem-dados-e-fluxo-etl.md) | Seis entidades, relacionamentos, processamento, auditoria e revisão |
| [Decisões técnicas](docs/decisoes-tecnicas.md) | ADRs e justificativas das tecnologias |
| [Hierarquia de bairros no dashboard — ADR-010](docs/adr-010-hierarquia-bairros-dashboard.md) | Bairro detalhado e agrupamento comercial, sem perder Norte/Sul/I/II |
| [Plano de testes](docs/plano-de-testes.md) | Cenários funcionais, de dados, API e segurança |
| [Orientações para dados](data/README.md) | Cuidados com amostras, uploads e versionamento |

## Diretrizes já acordadas

- **Página institucional pública**; upload, ETL, auditoria, exportações e revisão exigem autenticação.
- **Correções seguras automáticas**; conflitos ou ambiguidades passam por aprovação/rejeição.
- **Preservação dos arquivos e valores originais**, com auditoria por alteração.
- **CEP como referência de enriquecimento de bairro**, usando ViaCEP e BrasilAPI como alternativa; conflitos não são sobrescritos silenciosamente.
- **Datas na apresentação brasileira** (`DD/MM/AAAA`), com `DATE` no banco e horário de Brasília na auditoria.
- **Desenvolvimento local primeiro**: Django, pandas e PostgreSQL com Docker; Render + Supabase planejados para etapa posterior.
- **Camadas lógicas Landing/Bronze/Silver/Gold** sem exigir data warehouse/data lake completo.

## Organização do trabalho

A equipe deve revisar a [matriz de validações](docs/analise-validacoes.md) antes de codificar e registrar mudanças de regras por Pull Request. As tarefas futuras poderão ser acompanhadas em GitHub Issues.

## Segurança e responsabilidade

Não versionar `.env`, senhas, bancos locais, arquivos enviados por usuários nem dados reais sem autorização. A amostra do desafio não foi incluída nesta etapa. Os testes de APIs externas devem utilizar mocks para garantir execução local reproduzível.

## Tecnologias

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white) ![Django](https://img.shields.io/badge/Django-092E20?style=for-the-badge&logo=django&logoColor=white) ![uv](https://img.shields.io/badge/uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white) ![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white) ![openpyxl](https://img.shields.io/badge/openpyxl-228B22?style=for-the-badge&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white) ![Chart.js](https://img.shields.io/badge/Chart.js-FF6384?style=for-the-badge&logo=chartdotjs&logoColor=white) ![Bootstrap](https://img.shields.io/badge/Bootstrap-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white) ![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white) ![VS Code](https://img.shields.io/badge/VS%20Code-007ACC?style=for-the-badge&logo=visualstudiocode&logoColor=white) ![Windows](https://img.shields.io/badge/Windows-0078D4?style=for-the-badge&logo=windows11&logoColor=white) ![PowerShell](https://img.shields.io/badge/PowerShell-5391FE?style=for-the-badge&logo=powershell&logoColor=white)

> **Stack planejada:** estas tecnologias integram a arquitetura proposta; a implementação ainda não foi iniciada.

**Ferramentas complementares:** xlrd para arquivos XLS, pytest/pytest-django para testes e JSON/CSV com bibliotecas padrão do Python.
