# Auditoria detalhada de operações e alterações

> **Entrega funcional documentada em 04/11/2026.** Este registro descreve a auditoria em Django Templates; os resultados abaixo são evidências daquela entrega, sem nova execução nesta revisão. A [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) planejam DRF/Angular com preservação desta funcionalidade e de seu histórico.

**Data:** 04/11/2026 · **Evolução da Etapa 3D** · **ADR-016**.

## Estrutura e escopo

O Primora já tinha `EventoAuditoria` para operações e `AlteracaoAuditada` para
mudanças efetivas. Esta entrega reutiliza ambos e acrescenta consulta autenticada
fora do Admin, referência opcional entre eventos e navegação pelas evidências da
execução. As regras de CNPJ, CEP, telefone e datas permanecem as mesmas.

| Evidência | Informação efetivamente persistida |
|---|---|
| `EventoAuditoria` | Operação, horário, origem/executor, solicitante, eventual decisor, arquivo, execução, resultado, regra/versão e metadados técnicos |
| `RegistroBruto` | Registro inserido pela importação, número da linha e valores recebidos |
| `ClienteTratado` | Registro inserido no snapshot tratado, vínculo ao bruto e valores resultantes |
| `AlteracaoAuditada` | Campo, valores anterior/posterior, regra, versão, horário, cliente, bruto e execução |
| `ResultadoValidacao` | Qualidade, severidade, motivo e proposta; não comprova mudança aplicada |
| `ConsultaCEP` | Evidência postal sanitizada, resultado, tentativas e versão da regra por execução/CEP |

A execução relaciona o evento operacional aos registros inseridos e às alterações
individuais. Não se criam novas cópias integrais do cadastro no JSON de auditoria,
nem um segundo evento por campo apenas para montar uma linha da interface.
As linhas de detalhe são uma leitura das evidências reais existentes. Abrir o
histórico não cria eventos nem modifica os dados.

## Operações e autoria

Recebimento, confirmação de importação, início/conclusão de tratamento,
reprocessamento, falha, solicitação de CEP e resultado agregado do enriquecimento
continuam com eventos explícitos. A confirmação de importação demonstra a
persistência do lote bruto; cada `RegistroBruto` permite inspecionar a inserção
individual. A execução de tratamento demonstra o novo snapshot; cada
`ClienteTratado` permite inspecionar os valores inseridos e cada
`AlteracaoAuditada` descreve uma normalização aplicada.

O executor automático aparece como **Sistema ETL**. O solicitante web vem de
`request.user`, e não de parâmetros de requisição. Por exemplo, quando houver
evidência correspondente, a interface pode informar que o Sistema ETL normalizou
um campo, na execução solicitada pela conta autenticada. Essa conta não é
apresentada como autora de uma edição manual. `usuario_decisor` só representa
uma decisão humana quando existir um evento real de decisão.

O comando administrativo continua usando o proprietário para a autorização
legada, com contexto de sistema e solicitante humano desconhecido. A interface
não converte `ExecucaoETL.usuario` ou `ArquivoImportado.usuario` em autoria
individual de um histórico sem esse registro. Datas de execução podem ser
mostradas como datas da execução, sem inventar o instante exato de cada inserção
bruta; alterações e clientes tratados têm seus próprios horários persistidos.

## Valores anteriores e posteriores

As normalizações usam diretamente `AlteracaoAuditada.valor_original` e
`valor_tratado`, inclusive valores nulos, textos vazios e estruturas JSON
permitidas pelo contrato de importação. A versão e o código da regra acompanham
o valor; o histórico não recalcula as regras atuais sobre snapshots antigos.
Nulo (`∅`), texto vazio e valor inexistente antes de uma inserção têm sentidos
distintos. Uma inserção não tinha um registro anterior; isso não significa que
todos os seus campos anteriores fossem nulos.
Quando um campo não existir no bruto histórico, ou a métrica de normalização não
tiver sido registrada, a apresentação usa “Não registrado”. Não se presume nulo
ou zero para preencher essas lacunas.

No detalhe da inserção bruta, os valores vêm das onze colunas cadastrais
conhecidas. Colunas extras e payloads arbitrários continuam preservados no bruto,
mas não são reproduzidos nesta página. A inserção tratada mostra o snapshot
persistido. Uma conversão automática para nulo é normalização auditada, nunca
evidência de exclusão lógica solicitada por alguém.

Justificativas exibidas vêm dos códigos reais do evento/regra e das validações.
Mensagem de exceção, credenciais e payload integral do provedor não compõem o
evento nem uma justificativa criada pela interface.

## Causalidade e migration

A migration aditiva `0005_detalhes_auditoria`, posterior a
`0004_evento_auditoria`, acrescenta:

- `EventoAuditoria.evento_origem`, FK opcional para outro evento com `PROTECT`.
- A permissão `etl.view_all_audit` para consulta global da auditoria.
- Tipos reservados para inserção manual, alteração manual e exclusão lógica.

O serviço central valida que a referência de origem já foi persistida e pertence
ao mesmo arquivo da operação. A cadeia nova liga recebimento à confirmação,
confirmação ao início do tratamento e início à conclusão ou falha. No
reprocessamento, a solicitação aponta para o terminal anterior quando conhecido;
o novo início aponta para a solicitação. O pedido de CEP aponta para o início,
e o resultado agregado aponta para esse pedido.

As relações são gravadas junto às operações novas. Não se completam autores,
causas ou valores antigos retroativamente. Eventos preexistentes continuam com
`evento_origem` nulo. Os vínculos de `execucao_origem` e de cada alteração ao
bruto e ao tratado são preservados.

Para aplicar a estrutura no ambiente de desenvolvimento/homologação:

```powershell
uv run python manage.py migrate
```

A validação automatizada usa banco de testes isolado; ela não aplica migrations
ao banco de desenvolvimento.

## Interface e filtros

Entre na aplicação e abra **Auditoria** no menu:

- Histórico: `/importacoes/auditoria/` (`etl:audit_history`).
- Detalhe: `/importacoes/auditoria/execucoes/<uuid>/` (`etl:audit_execution`).

As páginas aceitam GET, exigem login e não devem ser armazenadas no cache.
Eventos e execuções têm paginação independente de 25 itens. A seção de execuções
permite navegar também por históricos anteriores à criação de eventos; uma
execução antiga não é convertida em um evento novo ao ser consultada.

| Filtro | Semântica |
|---|---|
| Início e fim | Datas locais; início e fim inclusivos para o dia, usando limites conscientes de fuso |
| Usuário | Solicitante ou decisor registrado, dentro do escopo autorizado |
| Operação | Tipo real do evento operacional |
| Arquivo e execução | Identificadores da importação e da rodada autorizadas |
| Cliente | Identificador informado do cliente, preservado como texto |
| Resultado | Estado real do evento, sem afirmar sucesso para uma falha |

Filtro inválido deve mostrar erros e uma listagem vazia; não amplia a consulta.
Links de paginação conservam os filtros. O detalhe apresenta o resumo da rodada,
os eventos e os registros daquela execução. Os registros são paginados antes de
carregar suas alterações, validações e consulta postal. Cada registro oferece
detalhes expansíveis com HTML `details`/`summary`, sem JavaScript.

## Acesso e proteção de dados

O proprietário pode consultar a auditoria dos seus arquivos e os valores
necessários à comparação. A permissão explícita `etl.view_all_audit` permite
consultar também outros proprietários e seus valores no detalhe. Ela não é
inferida de `is_staff` ou de `view_eventoauditoria`; superusuários seguem a
semântica de permissões do Django. A permissão global não autoriza operações de
tratamento, download ou edição de arquivos alheios.

Listagens, detalhes e opções de filtros usam o mesmo escopo. Um identificador de
terceiro não deve revelar o arquivo, o cliente ou os valores a quem não tiver
permissão. Templates mantêm o escape HTML de nomes, usuários e valores. Não são
publicados caminhos de armazenamento privado ou payloads integrais do provedor.
Não há endpoints de escrita, exclusão ou exportação nesta interface.

O serviço central conserva a lista restrita de metadados técnicos. O campo
`campos_normalizados` é uma contagem calculada na execução, sem valores pessoais.
Antes/depois permanecem nas evidências que já necessitavam desses valores.

## Transações e histórico

Sucesso e seu evento são confirmados na mesma transação. O savepoint descarta
resultados parciais; a falha é registrada depois desse rollback, ainda dentro da
transação externa válida. Uma falha não gera linhas de normalização concluída
para os resultados desfeitos. Snapshots anteriores e registros brutos continuam
intactos, incluindo reprocessamentos falhos e repetição idempotente de pedidos.

Rollback de um chamador externo também desfaz execução e eventos. Queda de
processo, falha no commit e indisponibilidade total do banco podem impedir a
persistência. A auditoria não é uma transação independente nem uma trilha externa
durável. A aplicação restringe acesso e oferece consulta somente leitura; isso
não garante imutabilidade contra administradores de banco, código privilegiado
ou alteração de backups.

## Contratos futuros

Os tipos `registro_inserido`, `valor_alterado` e `exclusao_logica` reservam o
contrato de futuras operações manuais. Eles não são emitidos apenas para
rotular evidências automáticas preexistentes. Aprovação/rejeição de correção,
análise por IA e sugestão de IA também permanecem sem produtores nesta entrega.

Uma edição futura deverá identificar o executor autenticado, o solicitante,
registro/campo, antes/depois e regra/justificativa, em transação com a mudança.
A exclusão lógica deverá identificar qual dado tratado deixou de estar ativo,
quem solicitou/decidiu e por qual motivo. Ela não poderá apagar o original nem
reescrever snapshots históricos. Reativação, retenção e acesso às versões
inativas precisam de uma política própria antes da implementação. Não se
implementou exclusão física, edição manual, revisão humana, IA, IBGE ou dashboard.

## Arquivos e verificações

| Arquivos | Alteração |
|---|---|
| `apps/etl/models.py`, `admin.py` | Referência ao evento de origem, permissão global e contratos futuros; Admin continua somente leitura |
| `apps/etl/migrations/0005_detalhes_auditoria.py` | Evolução aditiva da estrutura, sem backfill |
| `apps/etl/services/audit.py`, `imports.py`, `processing.py` | Validação e gravação das relações de causalidade e contagem de campos normalizados |
| `apps/etl/services/audit_history.py` | Consultas autorizadas e apresentação das evidências |
| `apps/etl/forms.py`, `audit_views.py`, `urls.py` | Filtros, autenticação, paginação e novas rotas de leitura |
| `templates/etl/audit_history.html`, `audit_execution.html`, `includes/audit_events.html`, `includes/audit_pagination.html` | Histórico, resumo e detalhes por registro, com apresentação e paginação compartilhadas |
| `templates/base.html`, `templates/etl/detail.html`, `processing.html`, `static/css/primora.css` | Navegação e apresentação no padrão atual |
| `tests/test_audit_history.py`, `tests/test_audit_links.py` | Interface, acesso, valores, falhas, causalidade e migração do histórico |
| `README.md`, `docs/decisoes-tecnicas.md`, `docs/implementacao-etapa-3d.md`, `docs/referencias-bibliograficas.md` e este documento | Escopo, decisões, contratos e evidências |

Os testes novos exercitam cadeias de eventos, preservação de histórico,
autorização, filtros, paginação, valores e falhas.

**Resultado final em 04/11/2026: 591 testes passaram em 81,69 segundos, sem falhas
ou testes ignorados.** São os 549 casos da primeira entrega da Etapa 3D e 42
casos novos de interface e causalidade. A suíte completa foi executada novamente
após distinguir campos históricos ausentes, nulos, textos vazios e métricas não
registradas; a preservação desses significados é verificada no teste de legado.

A execução usou Python 3.12.16 da `.venv`, Django 5.2.18 e PostgreSQL 16.15
descartável, escutando somente em `127.0.0.1:55440`. Variáveis de conexão foram
sobrescritas apenas no processo. O pytest criou seu banco de testes separado;
não houve alteração do `.env`, aplicação de migrations ao banco de
desenvolvimento ou consulta real aos provedores postais.

Comando efetivamente executado, com essas variáveis temporárias:

```powershell
.\.venv\Scripts\python.exe -m pytest -xq --basetemp .tools/pytest-audit-detail-final
```

Django check passou sem problemas, `makemigrations --check --dry-run` não detectou
alterações, Ruff check e Ruff format (85 arquivos) passaram, assim como
`git diff --check`. Foram conferidos 134 links e âncoras locais da documentação
atualizada. O PostgreSQL temporário foi encerrado ao final. O resultado não
substitui a homologação operacional no PostgreSQL 17 indicado no Compose.

A migration `0005_detalhes_auditoria` foi exercitada no banco temporário,
inclusive sobre eventos preexistentes de `0004`. **Permanece não aplicada ao
banco de desenvolvimento** nesta entrega. Os resultados e vínculos históricos
foram preservados; nenhum backfill de autoria ou de causa foi executado.

```powershell
uv run pytest
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
git diff --check
```

## Fundamentação

O mecanismo usa [autenticação Django](referencias-bibliograficas.md#dj-01),
[ORM](referencias-bibliograficas.md#dj-02),
[transações](referencias-bibliograficas.md#dj-04) e
[paginação](referencias-bibliograficas.md#dj-09). Os
[privilégios PostgreSQL](referencias-bibliograficas.md#db-04) explicam por que
barreiras da aplicação não substituem controles do banco. A
[OWASP Logging Cheat Sheet](referencias-bibliograficas.md#sec-01) orienta seleção,
contexto, minimização e proteção de registros. O desenho das evidências,
autorizações e contratos futuros é uma decisão do Primora, não uma certificação
externa de segurança ou imutabilidade.
