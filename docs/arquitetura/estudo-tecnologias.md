# Estudo das tecnologias e alternativas

**Revisão:** 04/11/2026. **Apresentação:** 01/12/2026. **Estado:** estudo complementar da direção DRF e Angular adotada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017); detalhes técnicos para revisão, sem aprovação do professor ou implementação de API/Angular declaradas.

Este documento complementa o [estudo principal da Etapa 4A](../etapa-4a/estudo-e-referencias.md), preservado, com as cinco comparações solicitadas e o inventário das bibliotecas existentes. [Referências desta pasta](referencias.md) funciona como índice aplicado dos catálogos canônicos, com complementos de autenticação e implantação. As vantagens abaixo são capacidades documentadas ou avaliações de engenharia; não são resultados de benchmarks do Primora.

## 1. Base existente e critério de escolha

O código já utiliza Django com views HTML, templates, autenticação por sessão, ORM PostgreSQL e serviços Python/pandas. A importação, o processamento, os snapshots e a auditoria detalhada devem ser reaproveitados. DRF e Angular ainda são componentes a desenvolver, conforme o [diagnóstico atual](diagnostico-atual.md). Separar transporte e apresentação não exige reescrever as regras de normalização.

As versões abaixo vêm de [pyproject.toml](../../pyproject.toml) e [uv.lock](../../uv.lock); um lock não prova a versão de um processo em execução. A linha Python permitida é `>=3.12,<3.14`. O projeto restringe Django à série 5.2 e pandas à série anterior à 3. Nenhuma dependência foi instalada ou atualizada neste estudo.

O critério é entregar uma fatia completa e verificável da arquitetura-alvo, conservando o investimento já validado e a capacidade de retornar aos templates. Menor complexidade operacional e preservação dos dados têm prioridade sobre criar módulos vazios ou serviços distribuídos.

## 2. Comparações arquiteturais

### 2.1 Django Templates versus Angular

| Critério | Templates existentes | Angular na arquitetura-alvo | Consequência para o Primora |
|---|---|---|---|
| Investimento | Telas, formulários e testes disponíveis | Componentes, estado e cliente HTTP novos | Reaproveitar o fluxo Django durante a substituição |
| Interação | Navegação e renderização no servidor | Componentes e navegação no cliente | Ganho de experiência possível, a validar; não há ganho de desempenho medido |
| Contratos | Contexto HTML ligado à view | JSON, tipos, erros e paginação explícitos | Desenvolver e testar o contrato antes de ampliar telas |
| Regras | Serviços Python existentes | Interface consome serviços pela API | CNPJ, telefone, CEP, datas e auditoria continuam no backend |
| Operação | Python e arquivos estáticos atuais | Build Angular/Node/TypeScript e artefatos próprios | Aumenta aprendizado, manutenção e testes durante a coexistência |

**Recomendação:** Angular por fluxos, começando por uma tela de consulta útil e autorizada. Manter os templates até comprovar paridade, inclusive no acesso ao original e à auditoria. A justificativa é atender à separação de apresentação e ao alvo acadêmico informado; não se promete economia de tempo. Alternativa de menor esforço até a apresentação: manter mais telas Django e demonstrar uma fatia Angular completa. Capacidades: [Django MVT](https://docs.djangoproject.com/en/5.2/faq/general/) e [Angular](https://angular.dev/overview); comparação ampliada no [estudo anterior](../etapa-4a/estudo-e-referencias.md#2-django-templates-versus-angular).

### 2.2 Django tradicional versus Django REST Framework

DRF é uma biblioteca sobre Django, não um framework que substitui o ORM, as migrations ou os serviços. Django pode retornar JSON sem DRF; DRF reúne recursos para APIs, como serializers, autenticação, permissões e paginação. [Django REST framework](https://www.django-rest-framework.org/).

| Opção | Benefício | Custo ou limite | Aplicação proposta |
|---|---|---|---|
| Views Django HTML | Reuso imediato e integração com forms/sessão | Clientes precisam receber HTML | Conservar as telas e o Admin |
| Views Django com JSON manual | Menos uma dependência | Equipe mantém convenções de validação, erros e paginação | Alternativa viável, menos adequada à expansão solicitada |
| Adaptadores DRF | Recursos comuns de API integrados ao Django | Nova dependência, contratos e testes; não transfere regras automaticamente | `/api/v1/` sobre os serviços existentes |

Serializers validarão a entrada do contrato; as regras do ETL permanecerão nos serviços. Não oferecer CRUD genérico para alterar brutos, snapshots ou eventos. A API deve exigir autenticação e filtrar consultas por proprietário: a checagem de permissão de objeto do DRF não filtra automaticamente todos os itens de uma lista. [Permissions](https://www.django-rest-framework.org/api-guide/permissions/). Os contratos e limites transacionais estão em [arquitetura-alvo.md](arquitetura-alvo.md).

### 2.3 Monólito modular versus microserviços

| Critério | Monólito modular | Microserviços | Avaliação local |
|---|---|---|---|
| Entrega | Um backend, contratos internos e banco atual | Deploys, comunicação e contratos de rede por serviço | O primeiro exige menos componentes novos para três desenvolvedores |
| Consistência | Transações PostgreSQL existentes | Dados distribuídos exigem outra estratégia de consistência | Preservar a transação e a auditoria atuais |
| Escala | Escala o backend como unidade; limites por pacote precisam ser mantidos | Pode escalar partes independentemente | Não há medição que justifique distribuição agora |
| Operação | Menos unidades de monitoramento e implantação | Mais pontos de falha, observabilidade e coordenação | Custo adicional pouco compatível com o prazo disponível |

**Recomendação:** consolidar limites lógicos dentro do Django e manter um deploy do backend. Os nove módulos-alvo são um mapa de responsabilidades, não uma ordem para criar nove apps ou mover seus models. Módulos não devem importar suas próprias views para acessar regras. A direção proposta é adaptadores → serviços → persistência/integrações. É uma conclusão de engenharia para este contexto, apoiada no artigo de experiência de Fowler, [Monolith First](https://martinfowler.com/bliki/MonolithFirst.html), e na separação de domínio/infraestrutura discutida por Percival e Gregory; não é uma prova universal de superioridade. As fontes e limites de leitura estão no [catálogo anterior](../etapa-4a/estudo-e-referencias.md#4-livros-e-artigos-contribuição-e-limites).

### 2.4 Sessão versus JWT

JWT é um formato de token; não define sozinho login, transporte, renovação ou autorização. Comparar apenas sessão com JWT em `localStorage` omite alternativas e riscos. O Primora já tem sessão Django e não tem cliente externo independente que imponha JWT. [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519), [How to use sessions](https://docs.djangoproject.com/en/5.2/topics/http/sessions/).

| Critério | Sessão Django em banco, proposta inicial | JWT, alternativa futura |
|---|---|---|
| Reuso | Preserva usuários, login e logout existentes | Exige emissão, validação, chaves e integração adicionais |
| Estado e revogação | Identificador opaco; servidor controla a sessão e sua expiração | Validar assinatura não verifica revogação; logout imediato exige mecanismo adicional, como denylist ou consulta de estado |
| Ciclo de vida | Definir expiração, encerramento e renovação da sessão | Definir validade curta, renovação/rotação e reação a comprometimento; isso aumenta manutenção |
| Uso no navegador | Cookie de sessão `Secure`, `HttpOnly`, `SameSite`, com CSRF nas operações mutáveis | Header `Authorization` e armazenamento pelo cliente, ou cookie; os riscos dependem dessas escolhas |
| Clientes externos | Exige compartilhar um contexto de sessão apropriado | Pode ser útil a clientes independentes ou identidade federada, se houver requisito concreto |

Um JWT assinado usual não cifra seu conteúdo. Uma adoção futura precisaria validar algoritmo permitido, assinatura e as claims exigidas pelo perfil, incluindo emissor, audiência e expiração; o RFC não torna todas essas claims obrigatórias em todo uso. Revogar tokens ou acompanhar renovação introduz estado, mesmo quando o token é verificável sem consultar uma sessão. [OWASP JSON Web Token](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet), [OWASP REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).

Com token em armazenamento acessível a JavaScript, XSS pode permitir sua leitura; mantê-lo somente em memória reduz persistência, mas não neutraliza XSS. Com cookie `HttpOnly`, JavaScript não lê a credencial, porém o navegador a envia automaticamente: CSRF continua exigindo tratamento, inclusive para JWT em cookie. `SameSite` e HTTPS complementam os controles; `HttpOnly` não impede que um script malicioso realize operações na sessão da vítima. [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

**Recomendação:** sessão na mesma origem, com Angular em `/app/` e chamadas relativas a `/api/v1/`. Usar a proteção CSRF Django, inclusive no login anônimo; `SessionAuthentication` do DRF verifica CSRF de requisições autenticadas e não basta para proteger um endpoint de login. Configurar o cliente Angular para cookie `csrftoken` e header `X-CSRFToken`, pois seus nomes padrão diferem dos do Django. O cookie de sessão continua `HttpOnly`; o cookie CSRF pode ser lido pelo cliente nesse desenho. Não desativar CSRF para facilitar a integração. [DRF Authentication](https://www.django-rest-framework.org/api-guide/authentication/), [Django CSRF](https://docs.djangoproject.com/en/5.2/ref/csrf/), [Angular Security](https://angular.dev/best-practices/security).

A política de dados continua no servidor: usuário comum acessa seus objetos; `etl.view_all_audit` permite a consulta global de auditoria, sem ampliar automaticamente processamento ou downloads. Guards Angular apenas orientam a navegação. A comparação não autoriza migrar o modelo de usuário nem instalar uma biblioteca JWT agora.

### 2.5 Django na raiz versus `backend/`

| Opção | Benefício | Custo ou risco | Recomendação |
|---|---|---|---|
| Django na raiz durante a migração | Preserva comandos, imports, caminhos e configuração atuais | Organização temporariamente assimétrica com `frontend/` | Adotar até a fatia API/Angular estar homologada |
| Mover imediatamente para `backend/` | Separação visual rápida | Acumula riscos de paths, storage, migrations, Compose e testes com uma mudança funcional nova | Adiar |
| Mover em etapa exclusiva posterior | Estrutura final clara com verificação própria | Exige inventário, backup, adaptação de comandos e ensaio de retorno | Fazer somente após critérios do plano; pode ficar depois da apresentação |

A recomendação final é `backend/`, `frontend/`, `docs/`, `infra/` e `data/`, mas a pasta não determina o grau de modularidade. Mover o Django não deve renomear `apps.etl` para `backend.apps.etl`, trocar o label `etl` nem transferir modelos entre apps. Referências serializadas nas migrations devem continuar importáveis. [Applications](https://docs.djangoproject.com/en/5.2/ref/applications/), [Migrations](https://docs.djangoproject.com/en/5.2/topics/migrations/).

No código atual, `BASE_DIR` também ancora `.env`, templates, estáticos e o diretório padrão de originais privados. Mover Compose pode alterar o nome do projeto e selecionar outro volume. São riscos comprovados pela configuração e pelas regras de [nome de projeto do Compose](https://docs.docker.com/compose/how-tos/project-name/), não razões para reimportar dados. Árvore, inventário de impactos e gates estão em [arquitetura-alvo.md](arquitetura-alvo.md) e [plano-migracao.md](plano-migracao.md).

## 3. Seleção da plataforma principal

| Tecnologia e estado | Benefícios aplicáveis | Limites e alternativas avaliadas | Uso recomendado e fundamento |
|---|---|---|---|
| **Django 5.2.18 no lock** | ORM, autenticação, Admin e transações já usados; série 5.2 é LTS | Acoplamento ao framework; migrar para outro backend consumiria reescrita e regressão | Manter a série e revisar segurança/compatibilidade na implementação, sem upgrade nesta etapa. [Release notes 5.2](https://docs.djangoproject.com/en/5.2/releases/5.2/), [transações](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) |
| **DRF, ausente** | Serialização e políticas HTTP integradas ao Django | JSON manual é alternativa; DRF também exige escopo de acesso e contratos próprios | Adaptadores versionados que chamam os serviços; escolher versão compatível antes de instalar. [DRF](https://www.django-rest-framework.org/) |
| **Angular, ausente** | Componentes e cliente HTTP para a interface-alvo | Mais build, testes e aprendizado; manter Templates é a alternativa de menor alteração | Introduzir uma fatia completa. Escolher Angular, Node e TypeScript pela [matriz oficial](https://angular.dev/reference/versions); Node será ferramenta de build, sem substituir o backend Python |
| **PostgreSQL, imagem 17 no Compose** | Relações, constraints, transações e JSONB existentes | Requer backup, restauro e gestão de locks; SQLite ou outra migração de banco exigiriam revalidar semântica e testes | Preservar tabelas, FKs e dados; serviço gerenciado é alternativa operacional do mesmo motor. [JSON Types](https://www.postgresql.org/docs/17/datatype-json.html), [Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html) |
| **pandas 2.3.3 no lock** | Estruturas tabulares e regras já integradas | Processamento em memória e cópias intermediárias; SQL ou outros motores seriam alternativas para problemas medidos | Conservar limites dos leitores; medir duração e memória com dados sintéticos antes de otimizar. [Scaling to large datasets](https://pandas.pydata.org/pandas-docs/version/2.3/user_guide/scale.html) |
| **pytest 9.2.0 / pytest-django 4.14.0 no lock** | Parametrização, fixtures e testes de banco da suíte atual | Banco/transações aumentam tempo de execução; `unittest`/Django TestCase são alternativas, sem motivo para portar a suíte | Preservar testes e ampliar contratos, isolamento entre usuários e implantação. [Fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html), [Database access](https://pytest-django.readthedocs.io/en/latest/database.html) |
| **Docker Compose, apenas banco atualmente** | Descrição de serviço, healthcheck e volume local | Não é backup nem configura HTTPS/produção sozinho; execução local ou plataforma gerenciada são alternativas | Reusar o banco atual e planejar app/proxy em etapa futura; não introduzir Kubernetes sem necessidade. [How Compose works](https://docs.docker.com/compose/intro/compose-application-model/), [Volumes](https://docs.docker.com/engine/storage/volumes/) |

JSONB não conserva a representação textual original, e uma transação de banco não desfaz uma chamada HTTP enviada. Por isso, conservar originais privados e separar as decisões de integração da falsa expectativa de rollback externo. As camadas Landing/Bronze/Silver são uma adaptação lógica da [arquitetura Medalhão](https://docs.databricks.com/aws/en/lakehouse/medallion); não implicam contratar um lakehouse, adotar Spark ou afirmar Gold implementada.

## 4. Bibliotecas de validação, leitura e integração existentes

| Biblioteca; versão no lock | Evidência e benefício | Limite, alternativa e decisão | Fonte canônica preservada |
|---|---|---|---|
| `phonenumbers` **9.0.42** | `normalization.py` e `presentation.py`: metadados regionais, E.164 e máscaras | Não prova linha ativa/titularidade; metadados mudam. Regex própria perderia regras regionais; manter validação conservadora e testes | [VAL-01/VAL-04](../referencias-bibliograficas.md#val-01) |
| `email-validator` **2.3.0** | `_email` normaliza e valida sintaxe com `check_deliverability=False` | Não consulta DNS nem comprova entrega. `EmailValidator` Django ou regex exigiriam rever o contrato; manter o comportamento atual | [VAL-02](../referencias-bibliograficas.md#val-02) |
| `openpyxl` **3.1.5** e `xlrd` **2.0.2** | Leitor XLSX protegido e leitor XLS legado | Dois leitores para manter; não executar fórmulas/macros nem reduzir formatos aceitos sem decisão. CSV como único formato retiraria suporte existente | [IO-01/IO-02](../referencias-bibliograficas.md#io-01) |
| `defusedxml` **0.7.1** | `iterparse` na inspeção XML do XLSX | Complementa limites de ZIP, conteúdo e coordenadas; não garante proteção contra todo arquivo malicioso. Não trocar por parsing XML desprotegido | [IO-03](../referencias-bibliograficas.md#io-03) |
| `urllib.request`, biblioteca padrão Python | Clientes CEP com timeout, limite de resposta e bloqueio de redirecionamento | API de nível mais baixo; Requests/HTTPX são alternativas futuras somente se reduzirem complexidade comprovada. Preservar o adaptador e mocks atuais | [PY-11](../referencias-bibliograficas.md#py-11) |
| `psycopg` / `psycopg-binary` **3.3.6** | Driver PostgreSQL usado pelo Django | Driver não faz a política de autorização; uma troca exigiria testes de conexão, transações e tipos. Manter o extra binário já declarado | [DB-03](../referencias-bibliograficas.md#db-03) |
| `python-dotenv` **1.2.4** | `load_dotenv(BASE_DIR / ".env")` na configuração | Facilita desenvolvimento, mas não é cofre de segredos. Em deploy, preferir variáveis protegidas da plataforma; valores do ambiente prevalecem por padrão | [ENV-01](../referencias-bibliograficas.md#env-01) |
| `csv` / `json`, biblioteca padrão Python | Inspeção estrutural antes da tabularização | Aceitar qualquer inferência do leitor pandas alteraria os contratos. Manter delimitadores e rejeições explícitas | [PY-02/PY-03](../referencias-bibliograficas.md#py-02) |

`xlwt==1.3.0` é dependência de desenvolvimento para fixtures XLS; isso não comprova exportação de dados tratados. `ruff==0.17.3` apoia lint e organização de imports. Dependências transitivas, como `dnspython`, não significam integrações habilitadas. [Inventário histórico](../referencias-bibliograficas.md#inventário-confirmado-no-repositório).

Os clientes ViaCEP e BrasilAPI estão implementados e desabilitados por padrão; o caminho opcional de enriquecimento está exposto pela CLI, não por um fluxo web completo. Reutilizar seus contratos e testes; não há homologação externa ou SLA comprovados. As fontes canônicas [GEO-01/GEO-02](../referencias-bibliograficas.md#geo-01) distinguem os contratos publicados das políticas locais. A API de localidades IBGE é referência planejada, não integração atual.

## 5. Consequências para prazo, custo e estudo acadêmico

Adotar DRF/Angular acrescenta contratos, frontend, segurança e testes; não reduz automaticamente o esforço. Manter Django, PostgreSQL, pandas, leitores e auditoria evita uma reescrita sem benefício demonstrado. Postergar a movimentação física e microserviços reduz mudanças simultâneas; não dispensa CI, backup e restauro.

As estimativas por atividade, disponibilidade dos três desenvolvedores e pontos de corte estão no [plano de migração](plano-migracao.md). Valores de hospedagem, limites gratuitos e manutenção estão em [estrategia-testes-deploy.md](estrategia-testes-deploy.md), com cotação datada e lacunas explícitas. Não há medição de produtividade, benchmark nem economia monetária atribuída à IA.

O estudo bibliográfico principal conserva *Architecture Patterns with Python* (Percival e Gregory, 2020), *Python for Data Analysis*, 3ª ed. (McKinney, 2022), Fowler e Nygard. Foram consultados metadados e trechos públicos indicados, sem alegar leitura integral. Esses textos fundamentam separação de responsabilidades, preparação de dados e registros de decisão; não certificam os dados ou resultados do Primora. A adoção estratégica consta da ADR-017; os [desdobramentos técnicos](decisoes-arquiteturais.md) permanecem sujeitos aos critérios de revisão e aceite.
