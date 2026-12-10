# Referências e rastreabilidade das decisões

**Revisão:** 04/11/2026. **Uso:** índice complementar de fundamentação técnica da Etapa 4A; nenhuma fonte comprova implementação, desempenho, publicação ou aprovação acadêmica do Primora.

Este é um índice de aplicação das fontes ao detalhamento desta pasta. As fichas bibliográficas canônicas e suas datas históricas continuam no [catálogo técnico existente](../referencias-bibliograficas.md), no [estudo principal da Etapa 4A](../etapa-4a/estudo-e-referencias.md#6-referências-verificadas) e nas [referências de IA](../etapa-4a/ia-e-evidencias.md#referências-e-alcance). Os IDs abaixo remetem ao catálogo indicado em cada tabela; IDs iguais em catálogos antigos não são novas fontes. As seções AUTH e DEP preservam os complementos de autenticação e implantação, sem substituir as fichas canônicas.

A direção estratégica está registrada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017), e a [matriz dos requisitos do professor](../etapa-4a/README.md#matriz-de-rastreabilidade-dos-requisitos-do-professor) permanece no índice principal. As datas de consulta e resultados de acesso abaixo pertencem à elaboração original. A nova [conferência transversal da consolidação](../referencias-bibliograficas.md#conferência-transversal-da-consolidação--04112026) registra acessos e limitações posteriores, sem redatar essas fichas.

A data de consulta não é a data de publicação. Documentação contínua pode diferir da versão instalada: as versões de dependências são evidência de `uv.lock`, não da página web. As novas fontes de autenticação e implantação foram abertas em 04/11/2026; as demais mantêm as datas de suas fichas, com revisitas indicadas. Não foram inventados autores, DOIs, custos ou resultados experimentais.

## Fundamentos reutilizados do estudo anterior

As referências desta tabela já têm ficha em `docs/etapa-4a/estudo-e-referencias.md`. A tabela registra sua aplicação atual e remete à ficha, sem reproduzir a discussão bibliográfica anterior. Foram revisitadas a apresentação, Authentication e Permissions do DRF, as três páginas Angular, o guia de escala pandas e o artigo de Fowler em 04/11/2026; para as demais, reutiliza-se a consulta já registrada nessa data.

| ID e ficha preservada | Título e autor/organização; URL oficial | Decisão sustentada |
|---|---|---|
| [DJ-01](../etapa-4a/estudo-e-referencias.md#dj-01) | Django Software Foundation. [FAQ: General, Django 5.2](https://docs.djangoproject.com/en/5.2/faq/general/) | Responsabilidades de models, views e templates; serviços existentes como base |
| [DJ-02](../etapa-4a/estudo-e-referencias.md#dj-02) | Django Software Foundation. [Applications, Django 5.2](https://docs.djangoproject.com/en/5.2/ref/applications/) | Conservar nomes, labels e registro de apps ao mudar diretórios |
| [DJ-03](../etapa-4a/estudo-e-referencias.md#dj-03) | Django Software Foundation. [Migrations, Django 5.2](https://docs.djangoproject.com/en/5.2/topics/migrations/) | Preservar histórico, referências serializadas e identidade dos modelos |
| [DJ-04](../etapa-4a/estudo-e-referencias.md#dj-04) | Django Software Foundation. [Database transactions, Django 5.2](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) | Respeitar atomicidade e savepoints dos serviços; não desfazer o registro de falha por um novo adaptador |
| [DJ-05](../etapa-4a/estudo-e-referencias.md#dj-05) | Django Software Foundation. [Deployment checklist, Django 5.2](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) | HTTPS, segredos, hosts e configurações de implantação a verificar |
| [DR-01](../etapa-4a/estudo-e-referencias.md#dr-01) | Tom Christie e colaboradores. [Django REST framework](https://www.django-rest-framework.org/) | Acrescentar adaptação REST sobre Django, sem reescrever ORM ou ETL |
| [DR-02](../etapa-4a/estudo-e-referencias.md#dr-02) | Django REST framework. [Authentication](https://www.django-rest-framework.org/api-guide/authentication/) | Sessão na mesma origem; proteção explícita do login contra CSRF |
| [DR-03](../etapa-4a/estudo-e-referencias.md#dr-03) | Django REST framework. [Permissions](https://www.django-rest-framework.org/api-guide/permissions/) | Autorização de objetos e filtragem de listas por proprietário |
| [ANG-01](../etapa-4a/estudo-e-referencias.md#ang-01) | Equipe Angular, Google. [What is Angular?](https://angular.dev/overview) | Interface por componentes; aprendizado e build adicionais |
| [ANG-02](../etapa-4a/estudo-e-referencias.md#ang-02) | Equipe Angular, Google. [Security](https://angular.dev/best-practices/security) | Configuração XSRF do cliente; servidor continua responsável pela validação |
| [ANG-03](../etapa-4a/estudo-e-referencias.md#ang-03) | Equipe Angular, Google. [Version compatibility](https://angular.dev/reference/versions) | Selecionar versões compatíveis de Angular, Node e TypeScript somente na implementação |
| [PG-01](../etapa-4a/estudo-e-referencias.md#pg-01) | PostgreSQL Global Development Group. [JSON Types, PostgreSQL 17](https://www.postgresql.org/docs/17/datatype-json.html) | JSONB para estruturas; preservar arquivo original para os bytes e a formatação |
| [PG-02](../etapa-4a/estudo-e-referencias.md#pg-02) | PostgreSQL Global Development Group. [Transaction Isolation, PostgreSQL 17](https://www.postgresql.org/docs/17/transaction-iso.html) | Preservar consistência e testar concorrência no banco real |
| [PD-01](../etapa-4a/estudo-e-referencias.md#pd-01) | pandas development team. [Scaling to large datasets, pandas 2.3.3](https://pandas.pydata.org/pandas-docs/version/2.3/user_guide/scale.html) | Conservar pandas e medir memória antes de trocar o motor |
| [TS-01](../etapa-4a/estudo-e-referencias.md#ts-01) | Equipe pytest. [How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html) | Reutilizar fixtures e isolar cenários de regressão |
| [TS-02](../etapa-4a/estudo-e-referencias.md#ts-02) | Equipe pytest-django. [Database access](https://pytest-django.readthedocs.io/en/latest/database.html) | Testes de banco/transação com isolamento próprio |
| [DO-01](../etapa-4a/estudo-e-referencias.md#do-01) | Docker. [How Compose works](https://docs.docker.com/compose/intro/compose-application-model/) | Descrever serviços e infraestrutura sem pressupor deploy pronto |
| [DO-02](../etapa-4a/estudo-e-referencias.md#do-02) | Docker. [Specify a project name](https://docs.docker.com/compose/how-tos/project-name/) | Evitar selecionar outro projeto/volume ao mover Compose |
| [DE-01](../etapa-4a/estudo-e-referencias.md#de-01) | Databricks. [What is the medallion lakehouse architecture?](https://docs.databricks.com/aws/en/lakehouse/medallion) | Adaptar o padrão a camadas lógicas Landing/Bronze/Silver, sem contratar a plataforma |

## Livros e artigos reutilizados

| Ficha preservada | Título, autoria e publicação; URL verificável | Aplicação e limite |
|---|---|---|
| [LV-01](../etapa-4a/estudo-e-referencias.md#lv-01) | Harry Percival; Bob Gregory. **Architecture Patterns with Python**. O'Reilly, março de 2020. [Editora](https://www.oreilly.com/library/view/architecture-patterns-with/9781492052197/); [prefácio público](https://www.cosmicpython.com/book/preface) | Separação de domínio, serviços e infraestrutura. Consulta a metadados, sumário e prefácio; não se declara leitura integral nem necessidade de adotar todas as abstrações do livro |
| [LV-02](../etapa-4a/estudo-e-referencias.md#lv-02) | Wes McKinney. **Python for Data Analysis**, 3ª ed. O'Reilly, 2022. [Edição aberta do autor](https://wesmckinney.com/book/) | Preparação e análise tabular. Consulta à apresentação e ao sumário; não certifica regras cadastrais ou resultados do Primora |
| [AR-01](../etapa-4a/estudo-e-referencias.md#ar-01) | Martin Fowler. **Monolith First**, 3 de junho de 2015. [Artigo do autor](https://martinfowler.com/bliki/MonolithFirst.html) | Evitar distribuição prematura diante de prazo e fronteiras ainda em consolidação. Relato técnico de experiência, não comparação experimental universal |
| [AR-02](../etapa-4a/estudo-e-referencias.md#ar-02) | Michael Nygard. **Documenting Architecture Decisions**. Cognitect, 15 de novembro de 2011. [Artigo original](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) | Registrar contexto, estado, decisão e consequências nas ADRs; proposta não equivale a decisão aceita |

## Bibliotecas e integrações existentes

As fichas completas desta tabela pertencem a `docs/referencias-bibliograficas.md`. A consulta nova revisitou os projetos phonenumbers, email-validator, openpyxl, xlrd, defusedxml, psycopg, python-dotenv e a documentação de urllib. Seus metadados de versão e suas datas antigas não foram alterados. Os contratos postais e as demais entradas são reutilizados com os limites de consulta registrados originalmente.

| ID e ficha preservada | Título e autor/organização; URL oficial | Decisão sustentada |
|---|---|---|
| [VAL-01](../referencias-bibliograficas.md#val-01) | Projeto python-phonenumbers. [phonenumbers Python Library](https://github.com/daviddrysdale/python-phonenumbers) | Manter validação e formatos com metadados regionais; não afirmar linha ativa |
| [VAL-02](../referencias-bibliograficas.md#val-02) | Joshua Tauberer. [email-validator: Validate Email Addresses](https://github.com/JoshData/python-email-validator) | Preservar sintaxe/normalização com entregabilidade desativada |
| [IO-01](../referencias-bibliograficas.md#io-01) | Eric Gazoni; Charlie Clark; projeto openpyxl. [openpyxl — A Python library to read/write Excel 2010 xlsx/xlsm files](https://openpyxl.readthedocs.io/en/stable/) | Reusar o leitor XLSX e proteger o XML; página consultada identifica 3.1.3, não a versão 3.1.5 do lock |
| [IO-02](../referencias-bibliograficas.md#io-02) | Projeto xlrd. [xlrd](https://xlrd.readthedocs.io/en/latest/) | Preservar leitura XLS legado; a biblioteca não oferece XLSX nessa linha |
| [IO-03](../referencias-bibliograficas.md#io-03) | Christian Heimes. [defusedxml — defusing XML bombs and other exploits](https://github.com/tiran/defusedxml) | Manter parsing XML protegido junto aos limites próprios do leitor |
| [PY-11](../referencias-bibliograficas.md#py-11) | Python Software Foundation. [urllib.request — Extensible library for opening URLs, Python 3.12](https://docs.python.org/3.12/library/urllib.request.html) | Reusar cliente HTTP com timeout e política explícita de redirecionamento |
| [PY-02](../referencias-bibliograficas.md#py-02), [PY-03](../referencias-bibliograficas.md#py-03) | Python Software Foundation. [csv — CSV File Reading and Writing](https://docs.python.org/3.12/library/csv.html); [json — JSON encoder and decoder](https://docs.python.org/3.12/library/json.html) | Preservar leitura estrutural e validações anteriores à tabularização |
| [DB-03](../referencias-bibliograficas.md#db-03) | Daniele Varrazzo; Psycopg team. [Psycopg 3 — PostgreSQL database adapter for Python](https://www.psycopg.org/psycopg3/docs/) | Manter o driver já usado pelo backend Django |
| [ENV-01](../referencias-bibliograficas.md#env-01) | Saurabh Kumar; projeto python-dotenv. [python-dotenv](https://bbc2.github.io/python-dotenv/) | Configuração local via `.env`, conservando a precedência do ambiente; não é cofre de segredos |
| [OPS-03](../referencias-bibliograficas.md#ops-03) | Docker. [Volumes](https://docs.docker.com/engine/storage/volumes/) | Preservar persistência do PostgreSQL; volume não substitui backup |
| [GEO-01](../referencias-bibliograficas.md#geo-01) | ViaCEP. [ViaCEP — Webservice CEP e IBGE gratuito](https://viacep.com.br/) | Contrato do cliente postal implementado; limites operacionais e ausência de homologação permanecem explícitos |
| [GEO-02](../referencias-bibliograficas.md#geo-02) | Projeto BrasilAPI. [BrasilAPI — Documentação](https://brasilapi.com.br/docs); [OpenAPI CEP V2 usado na análise original](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/cep.json) | Contrato da alternativa postal; disponibilidade real não é comprovada pela leitura do schema |

## Autenticação e contratos

Todas as fontes novas desta seção foram abertas em **04/11/2026**. Complementam DR-02, DR-03 e ANG-02 do catálogo preservado.

| ID | Título e autoria/organização; URL | Decisão sustentada |
|---|---|---|
| DJ-LTS | Django Software Foundation. [Django 5.2 release notes](https://docs.djangoproject.com/en/5.2/releases/5.2/) | Série 5.2 LTS como base existente; não obriga atualização de dependências nesta tarefa |
| AUTH-01 | Django Software Foundation. [How to use sessions, Django 5.2](https://docs.djangoproject.com/en/5.2/topics/http/sessions/) | Sessão em banco e cookie com identificador opaco; reuso do backend de autenticação |
| AUTH-02 | Django Software Foundation. [Cross Site Request Forgery protection, Django 5.2](https://docs.djangoproject.com/en/5.2/ref/csrf/) | Proteção de operações mutáveis e login; GET sem efeitos de negócio |
| AUTH-03 | Michael B. Jones; John Bradley; Nat Sakimura. [RFC 7519: JSON Web Token (JWT)](https://www.rfc-editor.org/rfc/rfc7519). RFC Editor/IETF, maio de 2015 | Distinguir formato JWT, claims e proteção criptográfica de uma solução completa de autenticação |
| AUTH-04 | OWASP Foundation, Cheat Sheet Series. [JSON Web Token Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet) | Avaliar necessidade, assinatura versus confidencialidade e custo de revogar tokens |
| AUTH-05 | OWASP Foundation, Cheat Sheet Series. [Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) | Cookies, HTTPS, HttpOnly, SameSite, expiração e riscos do armazenamento acessível a JavaScript |
| AUTH-06 | OWASP Foundation, Cheat Sheet Series. [REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) | Algoritmo permitido, validação de claims e estado atual de autorização/revogação |

O endereço antigo `JSON_Web_Token_for_Java_Cheat_Sheet.html` retornou 404 nesta consulta. A referência usada é AUTH-04, acessível no catálogo atual; não se atribuiu conteúdo a uma página indisponível. A recomendação local é sessão na mesma origem, e não uma afirmação de que JWT seja sempre inadequado.

## Implantação e integração contínua

Consultas oficiais realizadas em **04/11/2026** para a comparação em [estrategia-testes-deploy.md](estrategia-testes-deploy.md). Preços, cotas e políticas podem mudar; revalidar antes de contratar. Os provedores são alternativas estudadas, não serviços contratados ou publicações realizadas.

| ID | Título e organização; URL | Decisão sustentada |
|---|---|---|
| DEP-01 | Render. [Deploy for Free](https://render.com/docs/free) | Confrontar suspensão, horas gratuitas, filesystem efêmero e expiração do PostgreSQL gratuito com a persistência exigida |
| DEP-02 | Render. [Persistent Disks](https://render.com/docs/disks) | Armazenamento privado persistente em serviço pago e seus limites de operação |
| DEP-03 | Render. [Fully Managed TLS Certificates](https://render.com/docs/tls) | HTTPS gerenciado como capacidade do provedor, sujeito à configuração correta |
| DEP-04 | Render. [Deploy a Django App on Render](https://render.com/docs/deploy-django) | Viabilidade do backend Django; adaptar o guia ao projeto, sem instalar dependências automaticamente |
| DEP-05 | Render. [Pricing](https://render.com/pricing) | Consultar e registrar cotação antes da contratação; não há total fechado confiável extraído dessa tabela nesta auditoria |
| DEP-06 | DigitalOcean. [Droplet Pricing](https://www.digitalocean.com/pricing/droplets) | Referência orçamentária para VPS persistente; preço não demonstra capacidade suficiente para o ETL |
| DEP-07 | PostgreSQL Global Development Group. [Backup and Restore, PostgreSQL 17](https://www.postgresql.org/docs/17/backup.html) | Plano de backup/restauro e ensaio em destino isolado; não tratar redeploy como backup |
| CI-01, complemento | GitHub. [Creating PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers) | Pipeline futuro com PostgreSQL temporário; execução de CI ainda não demonstrada |
| [CI-01, ficha anterior](../etapa-4a/estudo-e-referencias.md#ci-01) | GitHub. [Building and testing Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python) | Base do workflow Python, a adaptar ao lock e aos comandos reais do projeto |

DJ-05 já registra o checklist de deploy Django; não há uma nova decisão de fornecedor por apenas citar uma capacidade. A avaliação de custo inclui manutenção e recuperação, além da mensalidade de computação.

## IA e limites das evidências

As três fontes abaixo já estão nas [fichas de IA preservadas](../etapa-4a/ia-e-evidencias.md#referências-e-alcance), consultadas em 04/11/2026. A aplicação atual está em [estrategia-ia.md](estrategia-ia.md); a documentação de uma ferramenta não comprova que ela tenha sido usada no projeto.

| Fonte preservada | Título e autoria/organização; URL | Decisão sustentada e limite |
|---|---|---|
| IA-01 | OpenAI. [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) | Descrever delegação de subtarefas observada; não inferir modelo, plano ou assinatura |
| IA-02 | NIST. [Artificial Intelligence Risk Management Framework: Generative Artificial Intelligence Profile](https://doi.org/10.6028/NIST.AI.600-1). NIST AI 600-1, julho de 2024 | Verificação de fontes, privacidade e avaliação de alegações; referência voluntária, não certificação |
| IA-03 | Mark Sherman. [Using ChatGPT to Analyze Your Code? Not So Fast](https://doi.org/10.58012/yty8-2b06). Software Engineering Institute, Carnegie Mellon University, 12 de fevereiro de 2024 | Revisão especializada de sugestões; experimento relatado com ChatGPT 3.5 e exemplos C não mede Codex ou Primora |

Os registros locais são a fonte para funcionalidades e verificações efetivas; as fontes externas fundamentam capacidades e alternativas. Nenhuma delas autoriza preencher lacunas com funcionalidades, custos, agentes ou resultados de teste presumidos.
