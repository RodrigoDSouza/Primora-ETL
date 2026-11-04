# Etapa 4A — Arquitetura-alvo

**Data:** 04/11/2026 · **Apresentação prevista:** 01/12/2026.
**Estado consolidado:** direção DRF + Angular adotada pelo usuário, conforme a
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
Este é o desenho principal do alvo; contratos, versões e detalhes operacionais
continuam sujeitos à revisão. A decisão não implementa mudanças: diretórios,
módulos e endpoints propostos não são recursos disponíveis hoje. Os
[complementos de revisão](../arquitetura/arquitetura-alvo.md) remetem a este desenho.

**Incremento posterior — Etapa 4B:** a [API de leitura implementada](../etapa-4b-api-rest.md)
entrega health e consultas autenticadas de importações/execuções. O catálogo
mais amplo abaixo permanece planejamento: `/importacoes/` é o recurso REST
efetivamente escolhido para 4B, e Angular e comandos de escrita ainda são futuros.

## 1. Direção adotada e base reaproveitada

Evoluir o backend para um monólito modular Python/Django 5.2, com uma API REST
versionada em Django REST Framework (DRF), consumida por Angular/TypeScript.
Continuar usando PostgreSQL e pandas. Manter o ETL e sua auditoria como núcleo
funcional, acrescentando adaptadores HTTP e uma nova interface gradualmente.

| Situação observada no código | Destino proposto | Natureza da mudança |
|---|---|---|
| Django Templates, views, forms e login/logout nativos | Manter durante a transição; Angular assume telas após paridade | Interface Angular nova; comportamento e identidade reaproveitados |
| `receive_upload`, `prevalidate`, `confirm_import` | Serviços de aplicação do módulo importacao, chamados também pela API | Reaproveitar sem reescrever leitores, hash ou contrato das onze colunas |
| `process_import`, `normalize_records`, regras e referências locais | Módulo processamento, preservando os serviços atuais na primeira fatia | Reuso; separação física posterior e independente de mudança de regra |
| `CepLookup`, clientes HTTP e `cep_enrichment` | Integrações postais e decisões do processamento | Reuso de limites, cache por execução, opt-in e versões |
| `EventoAuditoria`, `AlteracaoAuditada`, consultas e página detalhada | API e tela de auditoria, mantendo fontes e permissões existentes | Adaptadores novos; evidências e autoria reaproveitadas |
| Oito modelos de negócio concentrados em `apps.etl` e migrations `0001` a `0005` | Manter identidade Django e tabelas na transição | Preservar; não distribuir modelos entre nove apps automaticamente |
| `apps.dashboard` reservado, sem implementação analítica | Futuro módulo analytics | Desenvolvimento novo, quando houver requisito e capacidade |
| Tipos de evento futuros de revisão e IA, sem workflows | Futuras revisao e inteligencia | Desenvolvimento novo; tipos reservados não demonstram funcionalidade |
| Download autenticado do original | Preservar; exportação de tratados é outro caso de uso | Reuso do download; exportações novas posteriormente |

Há dependências internas a organizar sem modificar as regras: `normalization.py`
importa o esquema por `.readers`, cujo pacote também carrega adaptadores de
arquivo; helpers de apresentação como `comparison_row` e `preview_rows` estão
nos serviços. Extração de esquema e apresentação será uma tarefa pequena e
testada, posterior à primeira API, com reexportações de compatibilidade quando
necessárias. Não se propõe reescrever esses serviços como pré-requisito.

## 2. Organização recomendada do repositório

A árvore representa o destino possível após revisão e migração. Nesta Etapa 4A
somente documentação é produzida. Os módulos marcados como futuros serão criados
apenas ao iniciar seu caso de uso; não haverá nove apps Django vazias.

```text
Primora-ETL/
├── README.md                          # guia geral: separar operação atual de arquitetura futura
├── .env.example                       # configuração de referência, sem segredos
├── .gitignore                         # ampliar para artefatos Angular antes da instalação
├── backend/                           # movimento físico futuro, em etapa isolada
│   ├── manage.py
│   ├── README.md                      # guia do backend para acompanhar o pyproject movido
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── .python-version
│   ├── config/
│   │   ├── settings.py                 # separar settings somente se necessário
│   │   ├── urls.py                     # monta /api/v1/ e rotas de compatibilidade
│   │   ├── asgi.py
│   │   └── wsgi.py
│   ├── api/v1/urls.py                  # composição dos adaptadores versionados
│   ├── apps/
│   │   ├── core/                      # páginas e autenticação legadas na transição
│   │   ├── etl/
│   │   │   ├── models.py               # identidade dos modelos preservada
│   │   │   ├── migrations/             # cadeia histórica intacta
│   │   │   ├── storage.py              # caminho importável usado por migrations
│   │   │   └── services/               # implementação atual/compatibilidade inicial
│   │   └── dashboard/                 # reservado; não equivale a analytics pronto
│   ├── modules/                       # pacotes lógicos; não apps Django por padrão
│   │   ├── usuarios/                  # adaptador sobre Django Authentication
│   │   ├── importacao/                # API, serializers e fachada dos serviços
│   │   ├── processamento/             # API e fachada do ETL existente
│   │   ├── auditoria/                 # consulta e escrita com dependências separadas
│   │   ├── revisao/                   # futuro; não criar antecipadamente
│   │   ├── analytics/                 # futuro
│   │   ├── integracoes/               # adoção inicial somente do CEP existente
│   │   ├── exportacao/                # futuro
│   │   └── inteligencia/              # futuro
│   ├── tests/                         # suíte atual preservada; testes API adicionados
│   ├── templates/                     # compatibilidade até paridade da SPA
│   └── static/                        # CSS legado até retirada planejada
├── frontend/                          # criação futura do workspace Angular
│   ├── package.json
│   ├── <lockfile escolhido>
│   ├── angular.json
│   └── src/
│       ├── app/
│       │   ├── core/                  # sessão, cliente HTTP, guards, shell
│       │   ├── shared/                # componentes de apresentação reutilizáveis
│       │   └── features/
│       │       ├── importacoes/
│       │       ├── processamento/
│       │       └── auditoria/         # outras features somente quando implementadas
│       └── environments/              # URLs/configuração pública; nenhum segredo
├── docs/                              # arquitetura, contratos, ADRs e evidências
├── infra/                             # configuração de execução futura
│   └── compose.yaml                   # movimento condicionado à preservação do volume
└── data/
    ├── samples/                       # apenas amostras sintéticas versionadas
    └── private_uploads/               # ignorado no Git; caminho/volume privado preservado
```

Mover arquivos para `backend/` não implica trocar imports para `backend.apps`:
o processo deverá iniciar com `backend/` na raiz importável, conservando
`apps.etl`, `config.settings` e o label `etl`. A migration `0001`
referencia `apps.etl.storage`; esse caminho precisa continuar importável.
Identidade de app, modelo, tabela, permissões e `AUTH_USER_MODEL` não serão
alteradas para acompanhar nomes de pastas. O Django documenta que mudar o label
de uma app já migrada quebra referências de migrations e tabelas.
[Fonte: aplicações Django 5.2](https://docs.djangoproject.com/en/5.2/ref/applications/).

As fronteiras propostas serão introduzidas primeiro no layout existente. Cada
fachada delegará para uma implementação canônica, sem duplicar normalizadores
ou eventos. Uma futura extração do corpo do serviço deve retirar a implementação
anterior e conservar adaptadores compatíveis quando exigidos pelo histórico.
O movimento físico e eventual redistribuição de modelos são decisões distintas;
a segunda não faz parte da janela mínima para a apresentação.

**Sequência recomendada:** manter Django, `manage.py` e Compose na raiz durante
a primeira API e a integração Angular. A árvore acima é o destino de organização,
não uma condição para essas entregas. Mover para `backend/` e `infra/` somente
em etapa isolada que cumpra os [gates de migração](migracao-e-equipe.md#3-viabilidade-e-riscos-de-mover-o-backend),
podendo adiar esse movimento para depois de 01/12/2026.

## 3. Responsabilidades e limites dos módulos

| Módulo-alvo | Responsabilidade | Reuso concreto | Dependências permitidas / limite |
|---|---|---|---|
| usuarios | Sessão, identidade autenticada e exposição das capacidades da conta | Django Authentication, `LoginView`, `LogoutView`, usuários e grupos nativos | Não criar um novo modelo User nesta migração; não decide propriedade por campos enviados pelo cliente |
| importacao | Receber original, validar estrutura, selecionar aba, confirmar Bronze e permitir download autorizado | `imports.py`, `readers/`, armazenamento privado, hash, `ArquivoImportado` e `RegistroBruto` | Chama escrita de auditoria; não aplica normalizações de negócio |
| processamento | Orquestrar regras pandas, snapshots, qualidade, reprocessamento e persistência transacional | `processing.py`, `normalization.py`, referências, `ExecucaoETL`, `ClienteTratado` e validações | Consome consulta da importação, porta postal e escrita de auditoria; não conhece Angular ou requests HTTP de tela |
| auditoria | Registrar operações e consultar eventos/evidências com autorização e paginação | `audit.py`, `audit_history.py`, modelos e interface detalhada existentes | Escrita recebe contexto/objetos; não importa serviços de importacao/processamento de volta; consultas ficam em outra camada |
| revisao | Proposta, decisão, justificativa e aplicação autorizada de correção | Evidências/propostas em `ResultadoValidacao` e tipos de evento reservados | Novo workflow e eventual modelo próprio somente após definição; depende de consultas do tratado e auditoria, preservando snapshots |
| analytics | Agregações Gold por execução selecionada e indicadores documentados | Métricas existentes como insumo, sem somar snapshots duplicados | Consulta Silver por contrato de leitura; não reprocessa ou altera cadastros para produzir gráfico |
| integracoes | Adaptadores externos, contratos sanitizados, limites e tratamento de falhas | Clientes ViaCEP/BrasilAPI e política CEP | Cliente de provedor não importa orquestrador; preenchimento de bairro continua uma decisão do processamento |
| exportacao | Gerar saída autorizada de um snapshot/formato definido | Consultas do tratado, identidade e auditoria | Exportação de tratados é nova; download do original permanece em importacao; não publica caminhos privados |
| inteligencia | Futuras solicitações e sugestões de IA, com proveniência e restrição de dados | Somente contratos/eventos reservados existentes | Nenhum agente de IA do produto existe; sugestão não modifica cadastro nem simula aprovação humana |

Os quatro primeiros módulos e a integração postal existente atendem à primeira
fatia funcional. Os demais são limites de evolução, não compromissos de entrega
completa até 01/12. Regras de CNPJ, CEP, telefone, datas e autorização continuam no
backend. Angular pode validar formato para usabilidade, mas a resposta e a decisão
do servidor são definitivas.

## 4. Componentes e dependências propostas

Setas representam chamadas/dependências. Não representam processos distribuídos
ou aplicações Django já criadas. A persistência `etl` é a fronteira de
compatibilidade para os modelos atuais enquanto os serviços são modularizados.

```mermaid
flowchart TD
    Angular[Angular: core, shared, features] --> API[Adaptadores REST /api/v1]
    Legacy[Django Templates e views existentes] --> Services[Serviços atuais / fachadas]
    API --> Services
    API --> Auth[Django Authentication e política de acesso]
    Services --> Import[importacao]
    Services --> Process[processamento]
    Services --> AuditRead[auditoria: consultas]
    Process --> ImportRead[Consulta pública da importação]
    Process --> Rules[Regras locais pandas]
    Process --> Postal[Porta postal / integracoes]
    Postal --> Providers[ViaCEP e BrasilAPI: opt-in]
    Import --> AuditWrite[auditoria: escrita]
    Process --> AuditWrite
    Import --> Persistence[Modelos e migrations apps.etl]
    Process --> Persistence
    AuditRead --> Persistence
    AuditWrite --> Persistence
    Persistence --> DB[(PostgreSQL)]
    Import --> Files[Armazenamento privado]
    Review[revisao: futuro] -.-> ProcessRead[Consulta pública do tratado]
    Analytics[analytics: futuro] -.-> ProcessRead
    Export[exportacao: futuro] -.-> ProcessRead
    ProcessRead --> Persistence
    Review -.-> AuditWrite
    Export -.-> AuditWrite
    Intelligence[inteligencia: futuro] -.-> Proposals[Contrato de sugestões para revisão]
```

Regras para evitar ciclos:

1. Adaptadores REST/Templates chamam serviços; serviços não importam views,
   serializers ou componentes Angular.
2. `auditoria.write` não chama o processamento que a chamou. Recebe contexto e
   relações já identificados; consultas de auditoria acessam a persistência,
   sem importar o orquestrador de execução.
3. Clientes externos retornam evidência sanitizada. O orquestrador decide e
   persiste; o cliente não importa o serviço de processamento.
4. Um esquema compartilhado pequeno pode conter DTOs, constantes e protocolos;
   não será um pacote genérico com todos os modelos e regras.
5. Analytics/exportação consomem contratos de leitura. Processamento não depende
   deles. Revisão/IA não entram no fluxo obrigatório da normalização já pronta.

## 5. Fluxo de dados e Arquitetura Medalhão

As camadas são lógicas. Não se propõe data lake, Spark, cópia completa em novos
diretórios, banco por camada ou produto Databricks para denominar o fluxo.

```mermaid
flowchart LR
    Upload[Arquivo autenticado] --> Landing[Landing: original privado e metadados]
    Landing --> Confirm[Confirmação explícita]
    Confirm --> Bronze[Bronze: RegistroBruto preservado]
    Bronze --> Local[Normalização e validação pandas]
    Cep[CEP externo opcional e limitado] --> Local
    Local --> Silver[Silver: ClienteTratado por execução]
    Local --> Changes[AlteracaoAuditada e ResultadoValidacao]
    Local --> PostalEvidence[ConsultaCEP sanitizada]
    Landing --> Events[EventoAuditoria: operação, autoria e causa]
    Confirm --> Events
    Local --> Events
    Silver -.-> Gold[Gold futuro: consultas e agregações por snapshot]
    Silver -.-> Review[Revisão humana futura, com decisão real]
    Review -.-> Next[Operação ou versão nova, sem reescrever o bruto]
    Gold -.-> Outputs[Dashboard e exportação futuros]
```

Landing corresponde ao arquivo privado e seu hash. Bronze é o JSON preservado
em `RegistroBruto`; Silver é o snapshot tratado com qualidade e evidências.
Há métricas de execução, mas uma camada analítica Gold completa ainda não existe.
Auditoria atravessa o fluxo e não é uma cópia adicional do cadastro. Alterações
antes/depois continuam em `AlteracaoAuditada`, ligadas à execução e ao bruto.

Reprocessar cria nova execução, não substitui a anterior. Uma consulta API não
gera tratamento; um alerta não equivale a uma exclusão; uma sugestão não é uma
alteração aplicada. Preservam-se nulo, vazio, ausência de valor histórico, autoria
desconhecida e versão da regra utilizada.

## 6. Contratos REST propostos

Usar prefixo `/api/v1/`, com uma estratégia de versionamento por URL documentada
no contrato. O DRF oferece mecanismos de versionamento; a escolha de `v1` é
política do Primora. Versão de API não substitui `ExecucaoETL.versao_regras`:
alterar apresentação HTTP não muda a regra `2.0.1` ou o perfil CEP existente.
[Fonte: versionamento DRF](https://www.django-rest-framework.org/api-guide/versioning/).

| Método / recurso proposto | Serviço ou consulta reaproveitado | Semântica inicial |
|---|---|---|
| GET `auth/csrf/` | Proteção CSRF do Django | Preparar token; não autentica nem muda o ETL |
| POST `auth/login/`, POST `auth/logout/`, GET `auth/me/` | Django Authentication | Adaptadores JSON seguros; sem novo cadastro público |
| GET/POST `arquivos/` | Consulta por proprietário / `receive_upload` | Listagem paginada; upload multipart retorna `201` para recepção nova |
| GET `arquivos/{uuid}/` | Metadados autorizados | Estado de pré-validação, abas e resumo; sem caminho de storage |
| POST `arquivos/{uuid}/prevalidar/` | `prevalidate` | Seleção de aba e validação do original; não importa automaticamente |
| POST `arquivos/{uuid}/confirmar/` | `confirm_import` | `200` com resultado da confirmação e execução, ou estado de pré-validação recusada |
| GET `arquivos/{uuid}/original/` | Download autenticado existente | Resposta binária como anexo, sem URL pública de upload |
| POST `arquivos/{uuid}/tratamentos/` | `process_import` | Tratamento síncrono local; `200` com execução terminal ou já existente |
| POST `arquivos/{uuid}/reprocessamentos/` | `process_import(reprocess=True, expected_execution_id=...)` | Nova rodada intencional ou retorno idempotente da rodada já criada |
| GET `execucoes/`, GET `execucoes/{uuid}/registros/` | Histórico e registros da execução | Leitura autorizada; paginação e snapshot explícito |
| GET `auditoria/eventos/`, GET `auditoria/execucoes/` | Consultas atuais de auditoria | Mesmos filtros e distinção entre operação e evidência individual |
| GET `auditoria/execucoes/{uuid}/` | Detalhe atual da auditoria | Inserções, antes/depois, regras, validações e CEP por referências reais |

Esses contratos são candidatos para revisão, não um OpenAPI final nem endpoints
implementados. Começar por sessão e consultas, seguindo por uma fatia vertical de
receber → confirmar → tratar → consultar auditoria. Não expor `PATCH`/`DELETE`
genéricos dos modelos. CEP pela API é uma capacidade posterior, sujeita a
autorização e opt-in próprios; a primeira paridade web continua local como hoje.

O parser multipart será adaptador do upload, preservando os handlers, limites e
validação atuais; o DRF dispõe de parsers para esse transporte. O serializer não
deverá usar a URL automática do `FileField` privado, cuja storage não oferece URL.
[Fonte: parsers DRF](https://www.django-rest-framework.org/api-guide/parsers/).

### Formatos, resultados e transações

- IDs de arquivo/execução são strings UUID; ID de cliente, CNPJ, telefone e CEP
  continuam strings, preservando zeros e CNPJ alfanumérico. DATE usa `YYYY-MM-DD`;
  timestamps incluem fuso. Angular apenas apresenta esses valores.
- Paginação proposta: `count`, `next`, `previous`, `results`, com 25 itens por
  página e teto de tamanho a definir/testar; não retornar todo o bruto na listagem.
  Há suporte a paginação no DRF; o limite é política interna.
  [Fonte: paginação DRF](https://www.django-rest-framework.org/api-guide/pagination/).
- Metadados retornados são explicitamente selecionados. Não copiar payload de
  API externa, caminho privado, credenciais ou antes/depois para eventos.
  Ausência histórica não vira usuário, valor ou métrica fictícios.
  O contrato distinguirá campo ausente, JSON `null`, texto vazio e contagem não
  registrada; o sentinela atual `MISSING_VALUE` não será serializado como objeto
  Python ou convertido silenciosamente em `null`/zero. Definir no OpenAPI uma
  representação explícita de disponibilidade, antes de produzir tipos TypeScript.
- Autor, decisor, origem, versões, status e métricas não são campos de escrita
  escolhidos pelo consumidor. Contexto vem de `request.user` e do serviço.
- `400` representa entrada inválida; `409`, conflito de estado; `503`, serviço
  indisponível antes de haver resultado confiável. Erros não expõem tracebacks.
  Com autenticação por sessão, acesso anônimo negado pode ser `403`, conforme o
  DRF; não prometer que será sempre `401`.
- Um comando síncrono pode retornar `200` com a execução persistida em
  `status=falhou`. O transporte foi atendido; o tratamento não foi concluído.
  Angular deve ler o status e exibir falha. Não anunciar `202`, job ou progresso
  assíncrono sem implementar fila e sua semântica separadamente.
- Não envolver os serviços atuais em uma nova transação que depois lance uma
  exceção e apague a falha registrada. Preservar a confirmação externa do serviço
  e seus savepoints. Não habilitar `ATOMIC_REQUESTS` como conveniência sem
  reavaliar esse contrato. Falha no commit/DB continua um limite real.

## 7. Autenticação e permissões propostas

Preferir Angular e API sob a mesma origem, usando sessão Django e
`SessionAuthentication`, com permissões autenticadas explícitas. Não introduzir
JWT em armazenamento do navegador apenas por separar frontend e backend. O DRF
usa a sessão existente e exige CSRF nas requisições autenticadas mutáveis, mas
essa verificação isolada não protege o login anônimo: login terá proteção CSRF
explícita, preservando a autenticação nativa. Logout continuará sendo POST.
[Fonte: autenticação DRF](https://www.django-rest-framework.org/api-guide/authentication/).

Preparar o token antes de autenticar; após login, respeitar a rotação do Django.
O cookie de sessão permanece HttpOnly e Secure em HTTPS. O token CSRF pode ser
obtido conforme a política Django escolhida, sem tornar a sessão legível ao
JavaScript. As requisições enviarão `X-CSRFToken`; essa proteção também será
testada com um cliente que realmente verifica CSRF.
[Fonte: CSRF Django 5.2](https://docs.djangoproject.com/en/5.2/howto/csrf/).

Os nomes padrão do mecanismo Angular diferem dos do Django. Configurar o cliente
para `csrftoken`/`X-CSRFToken`, usando a API Angular suportada pela versão
selecionada, em vez de desabilitar a proteção. No desenvolvimento, um proxy local
para URLs relativas `/api/v1/` evita adicionar CORS irrestrito como atalho. Se a
implantação exigir origens diferentes, rever cookies, credenciais, origens CSRF
confiáveis e CORS em uma decisão própria. Guards de rota são usabilidade; o
backend autoriza cada pedido.
[Fonte: segurança Angular](https://angular.dev/best-practices/security).

Escopo padrão por `arquivo.usuario`, tanto em listas quanto em detalhes e opções
de filtro. `etl.view_all_audit` amplia apenas a leitura da auditoria; staff ou
`view_eventoauditoria` não liberam automaticamente operações em arquivos alheios.
Permissões de objeto não filtram automaticamente cada item de uma listagem DRF;
os QuerySets precisam conservar os filtros de propriedade. Criação também
verifica autorização no serviço/adaptador, não apenas em `get_object()`.
[Fonte: permissões DRF](https://www.django-rest-framework.org/api-guide/permissions/).

Preservar `AuditContext.for_user(request.user)` no transporte autenticado e
`AuditContext.system()` no comando local sem identidade de operador verificada.
Não converter o proprietário usado pela CLI em solicitante humano. A API de
auditoria é somente leitura; não há exclusão de eventos para usuários comuns.

## 8. Organização do frontend

`core` concentra shell, sessão, transporte HTTP e tratamento comum de erros;
`shared` oferece componentes acessíveis de tabela, paginação, comparação e estado
vazio. `features` agrupa fluxos de importação, processamento e auditoria; cada um
consome contratos REST e mantém seus componentes próximos. `environments` contém
configuração pública de build/URL, nunca credenciais de banco ou de provedores.

Preservar a linguagem visual atual e os significados de antes/depois, nulo, vazio,
ausência e autor desconhecido. Uma SPA nova exige componentes novos; isso não
autoriza duplicar a normalização em TypeScript. Os Templates permanecem como
interface de compatibilidade até a paridade aprovada, incluindo download privado,
mensagens de falha e auditoria de reprocessamentos.

A versão Angular e a ferramenta de build serão escolhidas após revisão da
matriz oficial Angular/Node.js/TypeScript/RxJS. Não há versão instalada ou lockfile
de frontend definido nesta etapa. Node.js é ferramenta futura de desenvolvimento
e build do frontend, não substituto do backend Python; uma SPA estática não exige
servidor Node de aplicação na implantação proposta.
[Fonte: compatibilidade Angular](https://angular.dev/reference/versions).

## 9. Implantação proposta e compatibilidade

O diagrama é uma alternativa de implantação para revisão, sem fornecedor cloud
ou servidor de produção escolhido. Hoje o Compose define apenas PostgreSQL; não
há demonstração de que containers de aplicação/frontend ou esta topologia já
existam. TLS, backups, segredos e restauração precisam de validação operacional.

```mermaid
flowchart LR
    Browser[Navegador] -->|HTTPS mesma origem| Proxy[Proxy e hospedagem dos estáticos Angular]
    Proxy -->|/app/: SPA e navegação do cliente| Static[Artefatos Angular]
    Proxy -->|/api/v1/| Django[Django + DRF: servidor de produção a selecionar]
    Proxy -->|/admin/, /conta/ e /importacoes/: compatibilidade| Django
    Build[Build Angular futuro] -->|artefatos estáticos| Proxy
    Django -->|rede privada| Postgres[(PostgreSQL: volume existente preservado)]
    Django --> Storage[Volume privado de originais]
    Django -->|HTTPS opt-in e limitado| CEP[ViaCEP / BrasilAPI]
    Postgres --> Backup[Backup e restauração verificados]
    Storage --> Backup
```

Na convivência inicial, usar `/app/` para Angular e manter `/importacoes/`,
`/conta/` e `/admin/` no Django. O fallback de navegação da SPA vale apenas para
suas rotas; não pode capturar erro de `/api/v1/`, login, download privado ou Admin.

O futuro `infra/compose.yaml` deverá referenciar o mesmo projeto/volume físico do
banco existente, após inventário. Mudar o diretório do Compose sem essa decisão
pode criar outro volume e aparentar perda dos dados. Mover `backend/` também
muda o significado de `BASE_DIR`; caminhos de `.env`, uploads privados, templates,
static, amostras e testes precisam de raízes explícitas e testes de regressão.
Não mover `data/` por consequência de mudar código. O plano de migração deve
tratar cada movimento como uma mudança isolada, com rollback verificável.

## 10. Decisões que ainda exigem revisão

- Aprovar o corte mínimo para a apresentação de 01/12/2026, a ordem API → Angular
  e os critérios que permitem ou adiam o movimento físico para `backend/`.
- Aplicar a [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017),
  que registra DRF + Angular e a substituição parcial da ADR-013; preservar sua
  parte histórica e as diretrizes de Python/Django e regras no backend. A decisão
  não autoriza implementação nesta revisão documental.
- Validar os contratos HTTP, tipos, erros, login/CSRF e permissões antes de gerar
  um OpenAPI e desenvolver a SPA. Definir ferramentas e versões compatíveis.
- Selecionar implantação, custos, CI e política de segredos sem presumir serviço
  contratado. Decidir fila somente se o perfil síncrono medido exigir.
- Revisão humana, exportação tratada, Gold e IA dependem de requisitos próprios.
  Ferramentas/agentes usados para desenvolver o projeto não são agentes de IA
  implementados no produto. Nenhum LLM, provider ou desempenho é assumido aqui.

Os detalhes de implementação são propostas internas fundamentadas em capacidades
documentadas; as fontes não certificam o desenho, os controles ou o desempenho do Primora.
As fontes oficiais citadas foram consultadas em 04/11/2026.
