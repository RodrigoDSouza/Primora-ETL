# Primora ETL — apresentação profissional

Projeto Integrador do Instituto Federal de Brasília (IFB), desenvolvido por Rodrigo e Valter.

**Equipe e contatos profissionais**

[![LinkedIn de Rodrigo](https://img.shields.io/badge/LinkedIn-Rodrigo%20Duarte-0A66C2?style=flat-square&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/rodrigo-duarte-souza) [![LinkedIn do Valter](https://img.shields.io/badge/LinkedIn-Valter-0A66C2?style=flat-square&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/valter-jps/)

## Resumo executivo

O Primora ETL é uma aplicação web que importa arquivos cadastrais, aplica regras de qualidade, permite revisar inconsistências e exporta dados tratados. A equipe que utiliza o sistema pode acompanhar cada registro desde a linha de origem até o valor usado na exportação.

## Problema de negócio

Dados cadastrais chegam em formatos diferentes e podem trazer campos ausentes, identificadores inválidos, endereços ambíguos e valores com formatação inconsistente. Antes de reutilizar esses dados, é preciso saber quais registros exigem revisão, quais valores mudaram e de onde vieram. O Primora ETL põe essas decisões no mesmo fluxo de trabalho.

## Solução e arquitetura

A interface Angular se comunica por HTTP com a API Django REST Framework. O backend coordena a importação, o tratamento, a revisão e a exportação. O Django ORM conecta a aplicação ao PostgreSQL. Os uploads ficam em armazenamento privado.

| Componente | Responsabilidade |
| --- | --- |
| **Angular, TypeScript e Bootstrap** | Seleção de arquivo, prévia, acompanhamento da carga, correção de registros e download do CSV. |
| **Django e Django REST Framework** | API, sessões, permissões, coordenação das operações e auditoria. |
| **Python e pandas** | Leitura e transformação dos dados com regras explícitas por campo. |
| **PostgreSQL e Django ORM** | Persistência de registros, execuções, revisões e eventos. |
| **Docker Compose, uv e npm** | Banco local e instalação reproduzível das dependências a partir dos lockfiles. |
| **GitHub Actions, pytest, Ruff e Vitest** | Verificações automatizadas do backend e do frontend. |

O pipeline tem três camadas conceituais.

- **Bronze.** Preserva o arquivo recebido e as linhas originais, que servem de referência para o tratamento e a auditoria.
- **Silver.** Normaliza os campos, registra resultados de validação e persiste os dados tratados. A revisão registra correções versionadas e permite revalidar o lote.
- **Gold.** Calcula em memória os valores efetivos, os indicadores e a elegibilidade. Uma referência SHA-256 identifica o conteúdo projetado para a exportação.

[Diagrama de arquitetura](../README.md#arquitetura) · [Projeção Gold](etapa-5b-gold.md) · [Exportação](etapa-5c-exportacao-gold.md)

## Fluxo de uso

1. **Extração.** Selecione um CSV, XLS, XLSX ou JSON. Configure o delimitador ou a aba quando o formato exigir.
2. **Validação.** Confira a estrutura, a prévia das linhas originais e as ocorrências antes de confirmar o processamento.
3. **Carga.** Acompanhe o lote, abra os registros com pendências, corrija os campos permitidos e aguarde a revalidação. A interface libera o CSV tratado quando todos os registros do lote estão elegíveis. A API oferece também XLSX e JSON.

[Contrato de importação](contrato-importacao-arquivos.md) · [Fluxo Angular](contrato-fluxo-etl-frontend.md) · [Roteiro com dados sintéticos](screenshots/README.md)

## Regras de qualidade de dados

A aplicação trata CNPJ numérico e alfanumérico, CEP, telefone, e-mail, datas, UF, cidade e bairro. Um CEP como `00123-000`, por exemplo, é normalizado para `00123000`, preservando os zeros à esquerda. A verificação de CNPJ é matemática. O enriquecimento externo de CEP é opcional e fica desabilitado por padrão.

As ocorrências indicam quais campos exigem atenção. Alertas informativos e pendências bloqueantes têm efeitos diferentes sobre a elegibilidade. A revisão permite incorporar uma correção quando há evidência suficiente e acompanhar o resultado da revalidação.

[Tratamento de CEP e bairro](etl-transformacao-cep-bairro.md)

## Auditoria, rastreabilidade e segurança

A execução vincula o arquivo de origem aos registros tratados. O histórico associa correções aos campos e às revisões correspondentes. A auditoria registra eventos operacionais, incluindo a geração de exportações. Sessões Django, proteção CSRF, permissões por proprietário e armazenamento privado de uploads sustentam o controle de acesso ao fluxo.

[API REST e autenticação](etapa-4b-api-rest.md) · [Auditoria](auditoria-detalhada.md)

## Testes automatizados e integração contínua

O GitHub Actions verifica a configuração Django, a consistência das migrations, a análise estática e a formatação Ruff, além de executar pytest com PostgreSQL. O job Angular instala as dependências travadas, compila o frontend e roda os testes com Vitest. A proteção da `main` exige pull request e aprovação dos dois jobs.

Como referência verificável, a execução abaixo aprovou **1.561 testes Python** no commit `1ee9027`. O workflow mostra as execuções atuais.

[Execução de referência](https://github.com/RodrigoDSouza/Primora-ETL/actions/runs/48628634545) · [Workflow](../.github/workflows/ci.yml)

## Desafios e decisões de engenharia

| Desafio | Decisão |
| --- | --- |
| Heterogeneidade dos arquivos de entrada | Validar a estrutura antes de iniciar a carga e apresentar a prévia dos valores originais para inspeção. |
| Correção humana com histórico verificável | Preservar o dado bruto, versionar correções e usar a revalidação para refletir o novo estado. |
| Consistência entre revisão e exportação | Derivar a Gold dos valores efetivos e vincular a exportação à referência da projeção. |
| Evolução segura de uma aplicação full stack | Cobrir backend e frontend no CI e exigir verificações aprovadas na branch principal. |

## Competências demonstradas

- Engenharia de dados aplicada a ingestão tabular, normalização, validação e linhagem.
- Desenvolvimento full stack com API REST, interface Angular e persistência relacional.
- Modelagem de processos de revisão, auditoria e controle de acesso.
- Testes automatizados, integração contínua e documentação técnica reproduzível.

## Resumo para currículo

**Primora ETL | Projeto Integrador, IFB.** Desenvolvimento colaborativo de uma aplicação web de ETL e qualidade de dados com Python, Django, Angular e PostgreSQL. O projeto implementa ingestão tabular, validação, correções auditadas e exportação por elegibilidade, com testes automatizados no GitHub Actions.

## Texto para LinkedIn

O Primora ETL é um Projeto Integrador do IFB desenvolvido em colaboração entre Rodrigo e Valter. A aplicação importa arquivos cadastrais, aplica regras de qualidade e permite revisar os dados antes da exportação. O pipeline Bronze, Silver e Gold preserva a origem, documenta as correções e calcula quais registros estão elegíveis para uso. O repositório inclui uma demonstração com dados sintéticos e evidências de CI para Django e Angular.

[Repositório Primora ETL](https://github.com/RodrigoDSouza/Primora-ETL)

## Roteiro de apresentação de quatro minutos

| Tempo | O que mostrar e dizer |
| --- | --- |
| **0:00–0:40** | Abra o README. Explique o problema de reunir bases cadastrais com formatos e qualidade diferentes e a necessidade de rastrear correções. |
| **0:40–1:25** | Mostre o diagrama. Apresente Angular, a API Django e PostgreSQL. Explique como Bronze preserva a origem, Silver trata e registra ocorrências, e Gold calcula elegibilidade. |
| **1:25–2:40** | Use o roteiro sintético ou as capturas publicadas. Mostre a validação estrutural, a pendência de CNPJ e a correção com revalidação. Mostre o CSV liberado e o valor corrigido. |
| **2:40–3:30** | Destaque a decisão de versionar correções e a referência da projeção Gold. Relacione essas decisões à rastreabilidade de um lote exportado. |
| **3:30–4:00** | Abra o CI, indique onde conferir os testes e encerre com o link do repositório e do roteiro de reprodução. |
