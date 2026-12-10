# Registro de implementação — Etapa 3D

> **Registro histórico — primeira entrega de 04/11/2026.** Resultados e situação da migration abaixo pertencem àquela entrega; a evolução posterior está indicada a seguir. A [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) definem a transição DRF/Angular planejada, preservando os mecanismos de auditoria aqui entregues.

**Data:** 04/11/2026 · **Escopo:** auditoria de operações, seus solicitantes e origem.

**Evolução posterior nesta branch:** o [Histórico de Auditoria detalhado](auditoria-detalhada.md)
acrescenta consulta fora do Admin, evidências individuais por referência,
causalidade entre eventos e a migration `0005_detalhes_auditoria`. O resultado de
549 testes abaixo registra a primeira entrega da Etapa 3D; a validação da evolução
é registrada separadamente naquele documento.

A Etapa 3D acrescenta `EventoAuditoria` para rastrear operações do ETL sem
atribuir a usuários decisões automáticas. A importação bruta, a normalização
local, os perfis de CEP e os snapshots anteriores mantêm seus dados e regras.
Não há interface de revisão humana, módulo de IA, IBGE ou dashboard novo.

## Análise e desenho incremental

Antes da mudança, `ArquivoImportado.usuario` já identificava o proprietário da
importação, e `ExecucaoETL.usuario` já associava uma conta à execução. As views
usam `request.user` e filtram o proprietário; o comando `tratar_importacao`
reutiliza o proprietário para chamar o serviço, sem autenticar o operador do
terminal. Portanto, a conta existente em uma execução de terminal não comprova
quem iniciou a operação.

`AlteracaoAuditada` já guarda valores efetivamente modificados, regra, versão,
registro bruto e cliente tratado. `ResultadoValidacao` guarda alertas e propostas,
e `ConsultaCEP` guarda a evidência postal por execução/CEP. Esses mecanismos
continuam com suas finalidades: o novo evento não duplica essas evidências por
campo ou por CEP, nem transforma proposta em alteração aplicada.

O plano técnico apresentado antes das alterações previu modelo e migration
aditivos, serviço central, integração nos fluxos existentes, Admin somente
leitura, testes e documentação. Os emissores ficam nos serviços que já controlam
as transações e a idempotência, evitando sinais genéricos que percam o contexto
do solicitante ou registrem leituras sem necessidade.

## Modelos, serviços e migration

| Arquivo | Responsabilidade |
|---|---|
| `apps/etl/models.py` | `EventoAuditoria`, seus tipos de operação, origens, resultados e relações opcionais |
| `apps/etl/migrations/0004_evento_auditoria.py` | Criação da estrutura de eventos após `0003_consultas_cep`, sem atualização de históricos |
| `apps/etl/services/audit.py` | `AuditContext`, validação do contexto e gravação central por `record_event` |
| `apps/etl/services/imports.py` | Eventos de recebimento e confirmação/falha da importação |
| `apps/etl/services/processing.py` | Início, conclusão/falha, reprocessamento e solicitação/resultado agregado de CEP |
| `apps/etl/views.py` | Construção explícita do contexto com `AuditContext.for_user(request.user)` nas operações web |
| `apps/etl/management/commands/tratar_importacao.py` | Contexto de sistema sem inferir operador humano a partir do proprietário |
| `apps/etl/admin.py` | Inspeção administrativa autorizada e somente leitura |
| `tests/test_audit.py` | Identidade, contexto, eventos, acesso, dados sensíveis e comportamento transacional |
| `tests/test_audit_migration.py` | Compatibilidade da migration com registros históricos e ausência de backfill |
| `tests/test_cep_migration.py` | Restauração do esquema final ao encerrar o teste de uma migration anterior |

`EventoAuditoria` tem UUID, horário, operação, origem (`usuario`, `sistema`, `ia`),
`usuario_iniciador`, `usuario_decisor`, arquivo, execução, entidade e identificador
técnico do registro, resultado, código/versão de regra e metadados. Os vínculos
de autoria, arquivo e execução são opcionais quando o contexto é desconhecido
ou não se aplica. As relações usam `PROTECT` para preservar referências.
`criado_em` usa o suporte de timezone do Django.

A migration é estrutural e aditiva. Não cria eventos antigos, não infere autores,
não modifica a semântica de `AlteracaoAuditada` nem atualiza dados tratados para
acrescentar auditoria. Um histórico sem evento permanece sem evento; os campos
legados e as evidências anteriores continuam disponíveis em seus modelos.

## Identidade e origem

No fluxo web, a conta iniciadora vem do Django Authentication por `request.user`,
após a proteção de login e de proprietário existente. Enviar `usuario`,
`usuario_iniciador`, `usuario_decisor` ou outro identificador de autor no POST
não escolhe a identidade auditada. O serviço trabalha com objetos de usuário e
contexto confiável construído pelo código da aplicação, não com um autor vindo
diretamente do formulário.

Solicitar o tratamento é uma ação humana conhecida na web, mas normalizar um
valor, consultar automaticamente uma API e concluir o lote são ações do sistema.
Os eventos automáticos mantêm `origem=sistema` e podem conservar o iniciador
autenticado da rodada; `usuario_decisor` fica nulo. Associar o iniciador a um
evento automático indica quem pediu a operação, sem afirmar que essa pessoa
aprovou cada mudança.

O comando administrativo mantém `user=arquivo.usuario` para a autorização
existente, mas fornece `AuditContext.system()` para os novos eventos. Assim,
`usuario_iniciador` é nulo, a origem é `sistema` e a execução continua vinculada
ao arquivo de seu proprietário. A identidade do operador do sistema operacional
não é verificada nem convertida em uma conta Django. Não se acrescenta opção de
linha de comando para declarar arbitrariamente um autor humano.

Os campos de usuário existentes não são reinterpretados como prova de decisão
humana ou de identidade do operador de execuções históricas. Não há backfill nem
usuário fictício para preencher essas lacunas.

## Eventos registrados

| Operação | Origem | Contexto e resultado |
|---|---|---|
| `arquivo_recebido` | Do contexto da solicitação | Recebimento aceito e persistido; vinculado ao arquivo |
| `importacao_confirmada` | Do contexto da solicitação | Confirmação da carga bruta; vinculado ao arquivo e à execução quando criada |
| `tratamento_iniciado` | `sistema` | Nova rodada iniciada com arquivo, origem bruta e versão de regras |
| `tratamento_concluido` | `sistema` | Snapshot persistido; sucesso ou conclusão com alertas |
| `reprocessamento_solicitado` | Do contexto da solicitação | Nova rodada intencional; UUID do tratamento anterior nos metadados |
| `execucao_falhou` | `sistema` | Falha técnica de execução após descartar o lote parcial |
| `consulta_cep_solicitada` | Do contexto da solicitação | Consulta explicitamente habilitada para a nova rodada |
| `enriquecimento_cep_concluido` | `sistema` | Resultado agregado da rodada com CEP, incluindo falha quando o lote não persiste |

O início não significa que o tratamento terminou com sucesso. A conclusão reflete
o status final da execução. Uma confirmação que detecta falha de leitura/integridade
antes de criar a execução pode registrar o resultado de falha associado ao arquivo.
Falha de persistência de uma execução não gera um evento de confirmação bem-sucedida.

O resultado agregado de CEP registra contagens técnicas, sem repetir a evidência
de cada consulta. Indisponibilidade do provedor pode concluir o tratamento local
com alertas; falha de persistência descarta os resultados e registra falha da
rodada. Requisições HTTP já realizadas não podem ser desfeitas por rollback.
O resultado desse evento resume a rodada inteira: `com_alertas` pode incluir
alertas locais, como CNPJ inválido, mesmo com consulta postal bem-sucedida.
Se a normalização falhar antes de iniciar HTTP, a rodada solicitada de CEP é
registrada como falha com contagens zero; isso não afirma que houve consulta.

Os emissores ficam depois das decisões de idempotência. Reconfirmar uma carga
concluída, repetir o tratamento já disponível ou reenviar o mesmo formulário de
reprocessamento não cria nova rodada nem eventos duplicados. Uma nova rodada
intencional conserva arquivo, importação bruta e referência ao tratamento anterior.
Não há eventos novos para visualização, download, cada campo ou cada linha.

## Política transacional e falhas

Os serviços preservam a transação externa e o savepoint do lote. A escrita do
evento de sucesso participa da mesma transação dos efeitos persistidos; não se
separa a auditoria de sucesso em callback `on_commit`. Se a operação não confirmar,
seu evento de sucesso também não deve confirmar.

No tratamento e na persistência bruta, uma falha dentro do savepoint desfaz os
resultados parciais. Depois desse rollback, o serviço grava o status falho e o
evento de falha na transação externa ainda válida. Ao retornar normalmente, a
transação do serviço confirma essa evidência, preservando arquivo, registros
brutos e snapshots anteriores. A mensagem arbitrária da exceção não vai para
os metadados do evento.

Esse desenho garante a conservação da falha de lote tratada quando a transação
externa consegue confirmar. Ele não é uma transação independente do chamador:
se outro código envolver o serviço em `atomic()` e posteriormente desfizer essa
transação, a execução e seus eventos também serão desfeitos. Queda do processo,
falha no commit ou indisponibilidade total do banco podem impedir a gravação.
Uma trilha externa durável ou coordenação com fila exigiria outra implementação.
Os instantes de início ficam disponíveis quando a transação confirma; não há
monitoramento em tempo real nesta operação síncrona.

## Segurança, privacidade e inspeção

O serviço central aceita apenas metadados técnicos previstos e valida seus tipos,
como contagens, indicadores booleanos e UUID de execução anterior. Não se
armazenam CNPJ, e-mail, telefone, CEP, dados integrais de cliente, credenciais,
payload de API, nome/caminho de arquivo ou texto arbitrário de exceção nesses
metadados. Os dados detalhados necessários ao ETL continuam nos modelos próprios,
com seus controles existentes. Restringir metadados do novo evento não elimina
dados pessoais já necessários em brutos, tratados ou auditoria por campo.
`canal` é controlado pelo contexto (`web`, `comando` ou `sistema`); `motivo`
aceita somente os códigos `falha_persistencia`, `falha_tratamento` e
`original_indisponivel`, sem receber texto livre de formulário ou exceção.

O Admin oferece lista e detalhe com data/hora, operação, origem, iniciador,
IDs do arquivo e da execução e resultado. A visualização exige usuário ativo da
equipe com `etl.view_eventoauditoria`, ou superusuário. Só a permissão de consulta
é criada por padrão para o modelo. Não há adição, edição, exclusão ou ações em
lote, inclusive para superusuário pela interface deste Admin.

Essas proteções se aplicam à interface da aplicação e ao caminho de gravação
central. Não constituem imutabilidade absoluta do PostgreSQL: acesso direto por
um administrador ou código privilegiado pode contornar barreiras do Admin.
Permissões de banco, backups, retenção e eventual armazenamento externo precisam
de política operacional própria. A migration não instala triggers de imutabilidade.

## Testes e verificações

Os testes usam dados sintéticos e, nas consultas postais, mocks. A cobertura
prevista nesta entrega inclui iniciador correto, origem automática sem decisor
humano, vínculos ao arquivo/execução, CLI sem atribuição fictícia, reprocessamento,
idempotência, rollback e persistência de falha, tentativa de falsificar autor,
restrição do Admin, metadados sensíveis e migration sem alteração de históricos.
A suíte existente também validou importação, normalização, consultas de CEP e
preservação dos snapshots. Os testes concorrentes existentes agora verificam
que uma única rodada cria apenas um conjunto de eventos.

**Resultado em 04/11/2026: 549 testes passaram em 67,31 segundos, sem falhas ou
testes ignorados.** Isso inclui os 520 casos anteriores e 29 casos novos de
auditoria e compatibilidade da migration. A falha auditada foi conferida também
por uma conexão PostgreSQL independente, depois do retorno do serviço; falhas
simuladas na gravação do evento de sucesso desfizeram o lote e seus eventos.

A execução usou Python 3.12.16 da `.venv`, Django 5.2.18 e PostgreSQL 16.15
temporário em `127.0.0.1:55440`, com banco de testes separado e variáveis apenas
no processo. O `.env` e o banco de desenvolvimento foram preservados. Essa
execução não representa homologação do PostgreSQL 17 indicado no Compose.
Comando efetivamente executado:

```powershell
.\.venv\Scripts\python.exe -m pytest -xq --basetemp .tools/pytest-stage3d-verified
```

Django check passou sem problemas; `makemigrations --check --dry-run` não
detectou alterações; Ruff check, Ruff format (79 arquivos) e `git diff --check`
passaram. Os resultados históricos de etapas anteriores foram preservados.

Comandos de verificação:

```powershell
uv run pytest
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
git diff --check
```

A migration foi validada no banco temporário de testes e **não foi aplicada ao
banco de desenvolvimento** nesta entrega. A aplicação ao ambiente de
desenvolvimento/homologação é um passo operacional separado, com
`uv run python manage.py migrate`. A existência do arquivo de migration ou a
leitura das referências não comprova aplicação ao banco de desenvolvimento.

## Documentação e referências

README, ADR-015 em `decisoes-tecnicas.md`, este registro e a bibliografia documentam
o mecanismo e seus limites. As APIs usadas são fundamentadas nas fontes oficiais
do Django para [autenticação](referencias-bibliograficas.md#dj-01),
[ORM](referencias-bibliograficas.md#dj-02), [campos](referencias-bibliograficas.md#dj-03),
[transações](referencias-bibliograficas.md#dj-04) e [Admin](referencias-bibliograficas.md#dj-08).
A [OWASP Logging Cheat Sheet](referencias-bibliograficas.md#sec-01) orienta a
seleção de eventos e minimização/proteção dos registros. O esquema, a lista de
eventos, a separação entre solicitante e decisor e a política de transação são
decisões internas do Primora, não garantias certificadas por essas fontes.

## Evolução futura

O modelo reserva os tipos `correcao_aprovada`, `correcao_rejeitada`,
`analise_ia_solicitada` e `sugestao_ia_registrada`. Não há produtores nem interface
desses fluxos nesta etapa. A revisão humana ainda precisa de permissões próprias,
estado da proposta, regra para aplicar/rejeitar e registro do decisor autenticado.
O módulo de IA ainda precisa de contrato de dados, limites de envio, governança,
identificação de regra/modelo e separação entre sugestão e mudança aplicada.

Também permanecem pendentes identificação verificável do operador de terminal,
política operacional de retenção e controles adicionais de banco/trilha externa
caso o projeto exija proteção contra administradores ou continuidade diante de
indisponibilidade. Não há mudança de dependências, stack ou versão das regras
de normalização por esta etapa.
