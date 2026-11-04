# Arquitetura-alvo e organização recomendada

**Revisão:** 04/11/2026 · **Apresentação IFB:** 01/12/2026.
**Estado:** direção DRF e Angular adotada; detalhamento técnico para revisão.
API e Angular ainda não implementados.

## Leitura desta definição

Este conjunto complementa a [referência principal da Etapa 4A](../etapa-4a/README.md).
A adoção incremental de DRF e Angular está registrada na
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017);
os contratos e controles abaixo ainda precisam de revisão e implementação.
A [matriz dos quatro requisitos do professor](../etapa-4a/README.md#matriz-de-rastreabilidade-dos-requisitos-do-professor)
é mantida no índice principal, sem uma segunda matriz nesta pasta.

| Documento complementar desta pasta | Responsabilidade |
|---|---|
| [Diagnóstico](diagnostico-atual.md) | Código, dados, migrations e estado local comprovados nesta revisão |
| Este documento | Arquitetura, diretórios e diagramas propostos |
| [Estudo de tecnologias](estudo-tecnologias.md) | Comparações, bibliotecas, benefícios e limitações |
| [Decisões](decisoes-arquiteturais.md) | Recomendações, alternativas e critérios de revisão |
| [Estratégia de IA](estrategia-ia.md) | Uso efetivo no desenvolvimento e contratos futuros do produto |
| [Plano de migração](plano-migracao.md) | Etapas, calendário, preservação e rollback |
| [Testes e deploy](estrategia-testes-deploy.md) | Aceite técnico, CI e alternativas reais de implantação |
| [Referências](referencias.md) | Títulos, organizações/autores, URLs e decisões sustentadas |

## Definição recomendada

Um **monólito modular Python/Django 5.2**, com Django REST Framework como
adaptador HTTP versionado e Angular/TypeScript como nova interface. PostgreSQL,
pandas, os serviços, os modelos e a auditoria detalhada existentes são
reaproveitados. Não há motivo identificado no código para introduzir
microserviços nesta janela de apresentação.

Regras de negócio, propriedade, autorização e decisões de qualidade continuam no
backend. Angular trata apresentação e interação. Validação no cliente não
substitui a do servidor. As rotas atuais de Templates/Admin permanecem até a
substituição segura dos fluxos, com testes de equivalência.

### Arquitetura proposta

As caixas são responsabilidades, não nove serviços distribuídos ou apps já
criadas. Os adaptadores REST e os serviços Django executam no mesmo backend.

```mermaid
flowchart TD
    Browser["Usuário autenticado"] --> Angular["Angular em /app/: core, shared e features"]
    Browser --> Legacy["Django Templates: compatibilidade"]
    Angular --> API["Adaptadores DRF em /api/v1/"]
    API --> Auth["Django Authentication, sessão, CSRF e permissões"]
    API --> Modules["Serviços / fachadas do monólito"]
    Legacy --> Modules
    Modules --> Import["importacao"]
    Modules --> Process["processamento"]
    Modules --> ReadAudit["auditoria: consultas autorizadas"]
    Process --> Local["Regras Python / pandas"]
    Process --> Integration["integracoes: CEP opcional"]
    Import --> WriteAudit["auditoria: escrita centralizada"]
    Process --> WriteAudit
    Import --> Models["apps.etl: modelos e migrations preservados"]
    Process --> Models
    ReadAudit --> Models
    WriteAudit --> Models
    Models --> DB[(PostgreSQL)]
    Import --> Files["Originais privados"]
    Future["revisao, analytics, exportacao e inteligencia: futuros"] -.-> Queries["Contratos de leitura / operações autorizadas"]
    Queries --> Models
```

`auditoria` não importa de volta os orquestradores que a chamam. Clientes externos
retornam evidência; o processamento decide e persiste. Serviços não importam
views, serializers ou Angular. Essas fronteiras evitam novos ciclos sem exigir
reescrever a implementação atual. As responsabilidades dos nove módulos e o
mapa detalhado estão na [definição principal](../etapa-4a/arquitetura-alvo.md#3-responsabilidades-e-limites-dos-módulos).

## Django na raiz agora; backend/ no destino final

**Recomenda-se manter o Django na raiz durante a primeira migração funcional
para API e Angular.** Criar `frontend/` posteriormente não depende de mover
`manage.py`, `apps/` ou as migrations. A separação física para `backend/` virá
depois da paridade, em mudança própria, preferencialmente após a apresentação se
competir com homologação ou congelamento.

A raiz atual tem menos variáveis de operação e conserva os comandos testados.
O destino separado torna fronteiras de dependências/build mais explícitas, mas
exige ajustar CWD, `BASE_DIR`, `.env`, storage, pytest, metadata do projeto Python
e caminhos do Compose. Esses custos não geram, por si, um novo fluxo de usuário.

### Estrutura final recomendada — não criada nesta etapa

```text
Primora-ETL/
├── README.md, .gitignore, .env.example
├── backend/
│   ├── manage.py, pyproject.toml, uv.lock, .python-version, README.md
│   ├── config/                 # settings, URLs, ASGI e WSGI
│   ├── api/v1/                 # composição dos adaptadores REST
│   ├── apps/
│   │   ├── core/               # compatibilidade e autenticação atual
│   │   ├── etl/                # models, migrations, storage e implementação existente
│   │   └── dashboard/          # reserva atual, sem presumir analytics implementado
│   ├── modules/                # pacotes lógicos; não apps Django por obrigação
│   │   ├── usuarios/
│   │   ├── importacao/
│   │   ├── processamento/
│   │   ├── auditoria/
│   │   ├── integracoes/
│   │   └── revisao/, analytics/, exportacao/, inteligencia/  # futuros
│   ├── tests/
│   └── templates/, static/     # manter até paridade e retirada aprovada
├── frontend/
│   ├── package.json, angular.json, lockfile escolhido
│   └── src/
│       ├── app/core/           # sessão, HTTP, shell e tratamento de erros
│       ├── app/shared/         # apresentação reutilizável
│       ├── app/features/       # importação, processamento e auditoria
│       └── environments/      # configuração pública; nunca segredos
├── docs/
│   ├── arquitetura/            # detalhamento complementar preservado
│   └── etapa-4a/               # referência principal da arquitetura-alvo
├── infra/                      # Compose e configuração de implantação futuros
└── data/
    ├── samples/                # sintéticos versionados
    └── private_uploads/        # privado, ignorado no Git; localização preservada
```

As fachadas aparecem conforme necessário, delegando a uma implementação
canônica. Não criar diretórios vazios para todos os módulos antecipadamente.
Mesmo depois do movimento físico, manter imports `apps.etl.*`,
`config.settings`, label `etl`, identidade dos modelos e cadeia `0001`–`0005`.
Os dados não devem mudar de diretório por consequência de mover código.

## Fluxo de importação e tratamento

O diagrama descreve a semântica existente a preservar pelos adaptadores novos.
Receber um arquivo não significa confirmar sua importação. O storage não
participa de uma transação PostgreSQL; o serviço possui compensação de falha de
recepção e isso precisa continuar testado.

```mermaid
sequenceDiagram
    actor U as Usuário
    participant T as Interface autenticada
    participant I as Serviço de importação
    participant F as Storage privado
    participant P as Processamento Django
    participant C as ViaCEP e BrasilAPI
    participant D as PostgreSQL
    U->>T: Enviar CSV, XLS, XLSX ou JSON
    T->>I: Arquivo e usuário autenticado do servidor
    I->>F: Guardar original com nome privado aleatório
    I->>D: ArquivoImportado e evento de recebimento
    I->>I: Pré-validar estrutura, integridade e aba
    I-->>T: Estado e resumo, sem confirmar Bronze automaticamente
    U->>T: Confirmar importação
    T->>I: Confirmar arquivo autorizado
    I->>D: ExecucaoETL de importação e RegistroBruto
    I->>D: Resultado e auditoria na transação
    U->>T: Tratar ou reprocessar explicitamente
    T->>P: Arquivo, usuário e referência da rodada anterior
    P->>D: Lock, origem, nova execução e evento de início
    P->>P: Normalização e validação local pandas
    opt CEP somente no perfil autorizado com opt-in
        Note over P: Na implementação atual, a habilitação externa é administrativa
        P->>C: Consultar CEP com limites
        C-->>P: Evidência sanitizada ou indisponibilidade
    end
    alt Lote persistido
        P->>D: Snapshot, alterações, validações e evidências
        P->>D: Conclusão e auditoria confirmadas junto ao resultado
    else Falha dentro do savepoint
        P->>D: Desfazer resultados parciais do lote
        P->>D: Persistir falha após rollback do savepoint
    end
    P-->>T: Execução e estado real, inclusive falha
```

No reenvio idempotente, o serviço retorna a rodada existente; a futura API não
deve emitir eventos extras ou duplicar dados. Rollback externo, crash e falha de
commit ainda podem impedir a persistência. Não habilitar uma transação de request
que desfaça a falha tratada pelo serviço ao gerar a resposta HTTP.

## Arquitetura Medalhão

```mermaid
flowchart LR
    Source["Arquivo recebido"] --> L["Landing: original privado, hash e metadados"]
    L -->|Confirmação| B["Bronze: RegistroBruto preservado"]
    B --> Rules["Normalização / validação Python e pandas"]
    CEP["CEP opcional: evidência sanitizada"] --> Rules
    Rules --> S["Silver: ClienteTratado por execução"]
    Rules --> Evidence["AlteracaoAuditada e ResultadoValidacao"]
    L --> Audit["EventoAuditoria e ExecucaoETL: contexto e rastreabilidade"]
    B --> Audit
    S --> Audit
    S -.-> G["Gold futuro: agregações com seleção explícita de snapshot"]
```

Landing, Bronze e Silver existem como camadas lógicas, não como data lake ou
três bancos separados. Gold completo continua pendente. O reprocessamento não
sobrescreve snapshots e agregações futuras não podem somar versões repetidas sem
uma política declarada. A auditoria não é outra cópia integral do cadastro.

## Comunicação Angular → REST → Django → PostgreSQL

Este diagrama é **proposto**, não comprova endpoints disponíveis. DRF é parte
do Django; a separação entre API e serviços é de responsabilidade dentro do
mesmo processo, não uma chamada entre microserviços.

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as Angular
    participant R as Adaptador REST DRF
    participant S as Serviços e consultas Django
    participant D as PostgreSQL
    U->>A: Consultar execução
    A->>R: GET /api/v1/execucoes/ com sessão
    R->>R: Autenticar e determinar escopo autorizado
    R->>S: Consulta filtrada por proprietário/permissão
    S->>D: SELECT paginado da execução permitida
    D-->>S: Registros e evidências
    S-->>R: Resultado autorizado
    R-->>A: JSON versionado e paginado
    U->>A: Solicitar tratamento
    A->>R: POST com sessão e X-CSRFToken
    R->>S: Chamar serviço com request.user confiável
    S->>D: Transação e auditoria existentes
    S-->>R: Execução persistida e estado
    R-->>A: Resposta contratada; falhou não significa concluído
```

A proposta de contrato inicial prevê `/api/v1/`, sessão Django/CSRF sob a mesma origem,
paginação de 25 itens e comandos explícitos. Sessão versus JWT, vantagens e
limitações estão no [estudo](estudo-tecnologias.md); o catálogo candidato de
[endpoints e tipos](../etapa-4a/arquitetura-alvo.md#6-contratos-rest-propostos)
permanece como base para revisão OpenAPI. Não expor CRUD destrutivo genérico
para bruto, snapshots e eventos.

Alinhar o Angular ao cookie `csrftoken` e header `X-CSRFToken`, respeitando a
rotação do token após login. O login anônimo terá proteção CSRF explícita:
`SessionAuthentication` isolada exige CSRF das requisições já autenticadas e não
substitui essa proteção do login. O contrato é fundamentado no
[estudo de autenticação](estudo-tecnologias.md#24-sessão-versus-jwt).

Autor e decisor vêm do backend. A permissão `etl.view_all_audit` amplia apenas
a leitura da auditoria; não autoriza tratar ou baixar arquivos alheios.
Manter diferenças entre ausente, nulo, texto vazio, contagem desconhecida e zero,
além de regra/versão e solicitante desconhecido nos históricos pertinentes.

O sexto diagrama, de implantação preliminar, está em
[estratégia de testes e deploy](estrategia-testes-deploy.md). A referência atual
de arquitetura está no [diagnóstico](diagnostico-atual.md). As decisões e a ordem
de implementação estão nos documentos próprios, evitando repeti-las aqui.
