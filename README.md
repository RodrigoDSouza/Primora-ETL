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
| [Arquitetura proposta](docs/arquitetura-proposta.md) | Componentes, fluxo ETL, camadas lógicas e modelo conceitual |
| [Decisões técnicas](docs/decisoes-tecnicas.md) | ADRs e justificativas das tecnologias |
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

## Tecnologias propostas

Python, Django, pandas, PostgreSQL, Docker Compose, openpyxl (XLSX), xlrd (XLS), pytest e frontend com Bootstrap/Chart.js. São escolhas de planejamento, sujeitas à validação pela dupla e pelo enunciado.
