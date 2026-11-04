# Estudo das tecnologias e fundamentação

**Consulta das fontes:** 04/11/2026. **Estado:** fundamentação da direção adotada;
detalhes de implementação para revisão, conforme a
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
Os benefícios abaixo são capacidades documentadas ou avaliações de engenharia,
não benchmarks do Primora. Versões de páginas atuais não autorizam atualizar o
lock. Os links desta seção complementam, sem substituir, a
[bibliografia histórica](../referencias-bibliograficas.md).

Este estudo é a base da [arquitetura-alvo principal](arquitetura-alvo.md).
As [comparações complementares](../arquitetura/estudo-tecnologias.md) ampliam
alternativas específicas; o [índice complementar de referências](../arquitetura/referencias.md)
remete aos registros bibliográficos, sem substituir este catálogo ou reescrever
fontes e resultados das etapas anteriores.

## 1. Arquitetura Django e estratégia de utilização

O fluxo atual é requisição → middleware/autenticação → URL → view → serviço/ORM
→ template ou download. Models representam persistência e integridade; views
coordenam o transporte; templates apresentam dados. O Django descreve a relação
entre seus models, views e templates na [FAQ oficial](#dj-01). A divisão real do
Primora está comprovada no [diagnóstico](diagnostico.md), não apenas deduzida do
framework utilizado.

A aplicação é um monólito com serviços separados dentro de `etl`; ainda não tem
todos os limites de um monólito modular estabelecidos. A recomendação é explicitar
contratos entre pacotes, manter os serviços de negócio no backend e acrescentar
adaptadores HTTP. Não é necessário substituir o ORM por repositories próprios,
adotar um barramento de eventos ou criar nove aplicações para atingir essa
separação. A identidade dos modelos e a cadeia de migrations devem permanecer.
O registro de apps e as referências históricas são tratados em [DJ-02](#dj-02)
e [DJ-03](#dj-03).

**Benefícios:** reuso da autenticação, ORM, validação de entrada, proteção de
requisições e Admin; as transações já sustentam os snapshots. **Desvantagens:**
imports e configuração podem acoplar módulos; o ORM e os processos web precisam
de fronteiras claras; a escolha do framework não elimina a necessidade de
autorizar consultas por proprietário. **Uso proposto:** serviços e consultas
existentes como fonte das regras, views legadas e DRF como adaptadores.

## 2. Django Templates versus Angular

Esta comparação avalia o checkout e o alvo solicitado; não afirma superioridade
universal ou desempenho medido. Fontes de capacidades: [Django](#dj-01),
[Angular](#ang-01) e [segurança Angular](#ang-02).

| Critério | Django Templates existente | Angular + API propostos | Consequência para o Primora |
|---|---|---|---|
| Reuso imediato | Telas e testes já disponíveis | Componentes e transporte precisam ser desenvolvidos | Preservar o Django durante a transição |
| Experiência de interação | Navegação, forms e detalhes HTML já atendem ao fluxo | Estado no cliente, componentes e navegação podem enriquecer os fluxos | Ganho potencial, a validar com a equipe e usuários |
| Regras do ETL | Permanecem nos serviços Python | Devem continuar nos mesmos serviços | Não portar CNPJ, CEP, telefone ou datas para TypeScript |
| Contrato de dados | Contextos de template ligados às views | JSON, erros, paginação e tipos explícitos | API cria um contrato adicional a manter e testar |
| Autenticação | Sessão e CSRF já integrados | Exige configurar transporte, token, expiração e guards | Guards não substituem autorização no backend |
| Build e operação | Python e estáticos atuais | Toolchain Angular/Node/TypeScript e build separado | Mais etapas, dependências e aprendizado |
| Testes | HTTP Django e HTML já cobertos | Acrescenta testes de componentes, HTTP e integração ponta a ponta | Maior esforço de QA no período de coexistência |
| Reutilização por outros clientes | Views HTML não são API de dados | API pode atender outras interfaces autorizadas | Benefício arquitetural, sem cliente adicional implementado hoje |
| Manutenção | Uma interface conhecida | Duas interfaces temporárias e contratos entre camadas | Evitar mudanças paralelas de regra nas duas telas |
| Tempo até a apresentação | Menor mudança a partir do estado atual | Exige implementação e integração novas | Entregar uma fatia Angular completa antes de ampliar telas |

**Direção consolidada na ADR-017:** avançar para Angular conforme o alvo solicitado, por
fluxos, após o contrato REST. Templates continuam como compatibilidade e
contingência até a paridade comprovada. Não se considera uma conversão automática
de HTML em Angular nem se justifica a mudança com uma economia de tempo ainda
não medida. A justificativa é separar apresentação/contratos e atender ao estudo
e à evolução definidos para o projeto, aceitando seu custo adicional.

## 3. Estudo das bibliotecas e da infraestrutura

| Tecnologia | Benefício aplicável | Desvantagem ou limite | Estratégia de uso no projeto |
|---|---|---|---|
| Django REST Framework | Serialização, transporte HTTP, autenticação, permissões e paginação com integração Django | Não garante sozinho escopo por proprietário; adiciona dependência e contrato | Adaptadores `/api/v1/` sobre os serviços; escrita por comandos explícitos, sem CRUD genérico dos brutos/eventos ([DR-01](#dr-01)) |
| PostgreSQL | Relações, constraints, transações e JSONB já adequados ao ETL | Operação, backup, locks e capacidade precisam ser geridos | Preservar IDs/tabelas/FKs; testar no PostgreSQL real; controlar concorrência e snapshots ([PG-01](#pg-01), [PG-02](#pg-02)) |
| pandas | Estruturas tabulares e regras já implementadas/testadas | Processamento em memória e cópias podem limitar tamanho; não é motor distribuído | Reutilizar regras e limites atuais; medir com dados sintéticos antes de escolher otimizações ([PD-01](#pd-01)) |
| pytest e pytest-django | Fixtures, parametrização e isolamento de testes de banco | Testes de banco/transação são mais custosos; quantidade não demonstra cobertura completa | Preservar a regressão, usar mocks postais e banco temporário; acrescentar testes de contrato e segurança ([TS-01](#ts-01), [TS-02](#ts-02)) |
| Docker/Compose | Descrição reproduzível de serviços, redes e volumes | Exige operação e cuidado com persistência; container não é backup nem deploy seguro automático | Manter PostgreSQL atual e planejar containers/proxy separadamente; preservar identidade do volume ao mover Compose ([DO-01](#do-01), [DO-02](#do-02)) |

### Pontos que exigem decisões específicas

No DRF, permissão de objeto não filtra automaticamente cada item de uma lista;
os QuerySets devem conservar o escopo. `SessionAuthentication` protege por CSRF
requisições autenticadas mutáveis, mas o login anônimo precisa de proteção
explícita. São limitações documentadas em [autenticação](#dr-02) e
[permissões](#dr-03), detalhadas nos contratos da arquitetura-alvo.

No PostgreSQL, JSONB não preserva a formatação original do arquivo. O original
privado continua necessário. A transação não desfaz uma chamada HTTP já enviada;
o código trata savepoints e registra falhas, com os limites descritos em
[DJ-04](#dj-04). Não se presume imutabilidade absoluta ou ausência de contenção.

No pandas, o estudo de memória orienta um futuro ensaio com tamanhos e formatos
definidos, registrando ambiente, duração e pico de memória. Não há benchmark
novo nesta etapa, portanto não são prometidos throughput ou tempo máximo de
resposta. A introdução de Spark ou fila não se justifica apenas por usar o nome
Medalhão.

Versões de DRF/Angular/Node/TypeScript serão escolhidas na implementação depois
da matriz de compatibilidade, sem atualização desnecessária do Python/Django
existentes. O Node será ferramenta do frontend; o ETL e suas decisões permanecem
em Python. Referência: [compatibilidade Angular](#ang-03).

## 4. Livros e artigos: contribuição e limites

| Fonte consultada | Contribuição ao estudo | Aplicação proposta e limite |
|---|---|---|
| Percival e Gregory, *Architecture Patterns with Python* ([LV-01](#lv-01)) | Separação entre domínio, serviços e infraestrutura; custo das abstrações | Acrescentar adaptadores sem reescrever serviços; não importar todo o desenho do livro ou afirmar leitura integral a partir dos trechos consultados |
| McKinney, *Python for Data Analysis*, 3ª edição ([LV-02](#lv-02)) | Organização tabular, leitura e preparação de dados | Fundamentar o reuso de pandas; conteúdo do livro não certifica as regras de CNPJ ou o resultado dos arquivos do Primora |
| Fowler, *Monolith First* ([AR-01](#ar-01)) | Discussão do custo de serviços distribuídos e da descoberta de fronteiras | Manter monólito modular para a equipe/prazo; artigo de experiência, não prova experimental de que toda arquitetura monolítica é melhor |
| Nygard, *Documenting Architecture Decisions* ([AR-02](#ar-02)) | Registro de contexto, decisão, estado e consequências | Novas ADRs propostas, preservando as antigas; não apresentar proposta como decisão aceita |

Foram consultados os trechos públicos e metadados indicados nas referências,
não se declara leitura integral de livros pagos. Os artigos acima são textos
técnicos dos próprios autores, não experimentos revisados por pares. Para IA,
o [estudo de evidências](ia-e-evidencias.md) acrescenta NIST e SEI e explicita o
alcance das conclusões. A fonte fornece fundamentos; a decisão e sua avaliação
continuam sendo responsabilidade da equipe.

O padrão [Medalhão](#de-01) orienta qualidade crescente entre camadas. No Primora,
a adoção é lógica, com conservação do bruto e snapshots. Exemplos de ferramentas
ou políticas de limpeza de uma fonte não obrigam o projeto a descartar linhas,
adotar Databricks ou criar cópias físicas de cada camada.

## 5. Mudanças no desafio: justificativas a revisar

| Mudança ou adiamento proposto | Benefício esperado | Custo/risco e justificativa de tempo |
|---|---|---|
| Templates → coexistência com Angular | Permite aprender e demonstrar a arquitetura-alvo sem perder o fluxo pronto | Novas telas/contratos/QA; reduzir o corte de telas se a capacidade não comportar, mantendo regras e segurança |
| Views HTML → adaptadores DRF | Contrato versionado e reutilizável | Implementar serializers/permissões; evitar reescrever o ETL ou gerar operações destrutivas genéricas |
| Organização física em etapa separada | Clareza futura de backend/frontend/infra | Riscos de imports, storage e volumes; pode ser adiada sem impedir a demonstração API + Angular |
| Nove módulos como mapa, não nove apps imediatos | Limites claros para evoluir | Criar módulos vazios e transferir models aumenta custo sem entregar fluxo; desenvolver somente a fatia necessária |
| Manter regras, PostgreSQL e pandas | Preserva comportamento e investimento validado | Exige reconhecer limites de memória/locks e medir depois; não há ganho comprovado em substituir agora |
| Adiar IA no produto, revisão humana e Gold completo | Reduz o conjunto de requisitos novos antes de 01/12 | São funcionalidades ausentes, não removidas; dependem de critérios próprios e nova priorização |
| Priorizar CI, persistência e restauro | Diminui risco da apresentação e de perda de dados | Consome esforço operacional; não trocar por uma promessa de hospedagem gratuita ou uso de filesystem efêmero |

Os valores estimados, premissas de disponibilidade, fórmulas de custo e gatilhos
de corte estão em [migração e equipe](migracao-e-equipe.md). Não se calcula
economia monetária ou ganho de produtividade de IA sem faturas e medição.

## 6. Referências verificadas

Todas as URLs abaixo foram abertas para esta análise em 04/11/2026. As datas
de livros/artigos são as confirmadas nas páginas; páginas técnicas sem data
editorial identificada são citadas pela versão/organização. Não foram atribuídos
DOIs, números de página ou resultados experimentais inexistentes.

### DJ-01
DJANGO SOFTWARE FOUNDATION. **FAQ: General**, documentação 5.2.
[Página oficial](https://docs.djangoproject.com/en/5.2/faq/general/).
Uso: terminologia e responsabilidades de models/views/templates.

### DJ-02
DJANGO SOFTWARE FOUNDATION. **Applications**, documentação 5.2.
[Página oficial](https://docs.djangoproject.com/en/5.2/ref/applications/).
Uso: registro de aplicações, nomes e labels; não trocar identidade por layout.

### DJ-03
DJANGO SOFTWARE FOUNDATION. **Migrations**, documentação 5.2.
[Página oficial](https://docs.djangoproject.com/en/5.2/topics/migrations/).
Uso: histórico de esquema e referências preservadas.

### DJ-04
DJANGO SOFTWARE FOUNDATION. **Database transactions**, documentação 5.2.
[Página oficial](https://docs.djangoproject.com/en/5.2/topics/db/transactions/).
Uso: atomicidade e savepoints; política de falhas do Primora é uma decisão local.

### DJ-05
DJANGO SOFTWARE FOUNDATION. **Deployment checklist**, documentação 5.2.
[Página oficial](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).
Uso: configuração de implantação; não comprova deploy do projeto.

### DR-01
TOM CHRISTIE; COLABORADORES. **Django REST framework**.
[Documentação oficial](https://www.django-rest-framework.org/).
Uso: capacidades de adaptação HTTP; DRF ainda não instalado no projeto.

### DR-02
DJANGO REST FRAMEWORK. **Authentication**.
[Página oficial](https://www.django-rest-framework.org/api-guide/authentication/).
Uso: sessão e responsabilidade de CSRF no login.

### DR-03
DJANGO REST FRAMEWORK. **Permissions**.
[Página oficial](https://www.django-rest-framework.org/api-guide/permissions/).
Uso: diferença entre autorização de objetos e filtragem de listas.

### ANG-01
EQUIPE ANGULAR. **What is Angular?**
[Página oficial](https://angular.dev/overview). Uso: componentes e plataforma de frontend.

### ANG-02
EQUIPE ANGULAR. **Security**.
[Página oficial](https://angular.dev/best-practices/security). Uso: proteção do cliente e integração XSRF.

### ANG-03
EQUIPE ANGULAR. **Version compatibility**.
[Página oficial](https://angular.dev/reference/versions). Uso: escolher versões compatíveis na etapa de implementação.

### PG-01
THE POSTGRESQL GLOBAL DEVELOPMENT GROUP. **JSON Types**, documentação 17.
[Página oficial](https://www.postgresql.org/docs/17/datatype-json.html).
Uso: JSONB e seus limites de preservação textual.

### PG-02
THE POSTGRESQL GLOBAL DEVELOPMENT GROUP. **Transaction Isolation**, documentação 17.
[Página oficial](https://www.postgresql.org/docs/17/transaction-iso.html).
Uso: concorrência; testes e medições continuam necessários no projeto.

### PD-01
PANDAS DEVELOPMENT TEAM. **Scaling to large datasets**, documentação 2.3.3.
[Página da série usada no projeto](https://pandas.pydata.org/pandas-docs/version/2.3/user_guide/scale.html).
Uso: limites de memória; não implica adoção da documentação 3.x nem upgrade.

### TS-01
EQUIPE PYTEST. **How to use fixtures**.
[Documentação oficial](https://docs.pytest.org/en/stable/how-to/fixtures.html).
Uso: preparação e isolamento de cenários de teste.

### TS-02
EQUIPE PYTEST-DJANGO. **Database access**.
[Documentação do projeto](https://pytest-django.readthedocs.io/en/latest/database.html).
Uso: banco de testes, transações e isolamento, sem tocar dados de produção.

### DO-01
DOCKER. **How Compose works**.
[Página oficial](https://docs.docker.com/compose/intro/compose-application-model/).
Uso: definição de serviços e organização de infraestrutura.

### DO-02
DOCKER. **Specify a project name**.
[Página oficial](https://docs.docker.com/compose/how-tos/project-name/).
Uso: risco de trocar o projeto ao mover Compose.

### CI-01
GITHUB. **Building and testing Python**; **Creating PostgreSQL service containers**.
[Workflow Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python),
[serviço PostgreSQL](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
Uso: fundamentar pipeline futuro, não registrar CI já executada.

### LV-01
PERCIVAL, Harry; GREGORY, Bob. **Architecture Patterns with Python**.
O'Reilly Media, março de 2020.
[Metadados da editora](https://www.oreilly.com/library/view/architecture-patterns-with/9781492052197/),
[prefácio público dos autores](https://www.cosmicpython.com/book/preface).
Consulta: metadados, sumário e prefácio; separação de domínio e infraestrutura.

### LV-02
MCKINNEY, Wes. **Python for Data Analysis**, 3ª edição. O'Reilly, 2022.
[Edição aberta do autor](https://wesmckinney.com/book/).
Consulta: apresentação da edição e sumário de carregamento/limpeza; não alegada leitura integral.

### AR-01
FOWLER, Martin. **Monolith First**. 3 jun. 2015.
[Artigo do autor](https://martinfowler.com/bliki/MonolithFirst.html).
Uso: discussão de fronteiras e custo de sistemas distribuídos, aplicada com limites.

### AR-02
NYGARD, Michael. **Documenting Architecture Decisions**. Cognitect, 15 nov. 2011.
[Artigo original](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions).
Uso: formato e estado das ADRs propostas.

### DE-01
DATABRICKS. **What is the medallion lakehouse architecture?**
[Documentação oficial](https://docs.databricks.com/aws/en/lakehouse/medallion).
Uso: inspiração de camadas lógicas; não é tecnologia contratada ou implantada.
