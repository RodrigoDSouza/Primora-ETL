# Etapa 5A.1 — Núcleo de revisão humana auditada

Implementação em `dev-rodrigo`, em 16/11/2026. Escopo: modelos, uma migration
aditiva, serviços Python e testes. Sem rotas REST, telas novas, Angular, Gold,
exportadores, dependências novas ou alterações nas regras de normalização.

## Inspeção e decisão de arquitetura

O tratamento já separa `RegistroBruto`, `ClienteTratado`, `AlteracaoAuditada` e
`ResultadoValidacao` por execução. `processing.py` persiste o lote em savepoint;
`normalization.py` é determinístico e não acessa a rede. As sugestões postais
estão em `ResultadoValidacao.detalhes`, vinculadas a `ConsultaCEP` pelo cliente.
`EventoAuditoria` já admite aprovação/rejeição e usuário decisor; seus metadados
aceitam apenas informações técnicas autorizadas.

Reutilizar essas responsabilidades evita transformar validações em decisões ou
reescrever o resultado automático original. As migrations `0001`–`0005` são
preservadas. A migration `0006_revisao_humana` cria exclusivamente as duas tabelas
novas, seus vínculos e constraints. Não contém `RunPython`, backfill ou eventos
históricos artificiais.

## Modelos

`PendenciaRevisao` contém UUID, execução, cliente tratado, registro bruto,
validação de origem única, consulta CEP opcional, origem (`postal`/`usuario`),
campos, contexto anterior, valores propostos, autor da proposta manual,
situação (`aberta`/`aprovada`/`rejeitada`), versão do contrato e criação.

`DecisaoRevisao` contém UUID, pendência única, usuário, resultado, justificativa,
instante, valores anteriores, valores aprovados, evidência da validação local,
versão das regras e evento de auditoria único. Todas as FKs usam `PROTECT`.

O banco impede duas pendências para a mesma validação, duas decisões para a mesma
pendência, compartilhamento do evento entre decisões, resultado/situação fora
dos enums, justificativa vazia e valores aprovados em uma rejeição. O serviço
também recusa justificativa apenas com espaços, autoria inativa/não autenticada,
relações incoerentes, propostas vazias e caracteres incompatíveis com PostgreSQL.

Os modelos novos concedem apenas permissão padrão de leitura; não há adaptação
do Admin nesta etapa. A autorização de comandos é a propriedade do arquivo,
inclusive para staff/superusuário. `view_all_audit` não autoriza decidir.

## Geração de pendências

Após persistir as validações de cada lote, `processing._save_rows` chama o gerador
interno no mesmo savepoint do tratamento. Somente três contratos postais atuais
são elegíveis:

| Código | Proposta |
|---|---|
| `BAIRRO_API_DIVERGENTE` | Bairro explicitamente proposto pela evidência postal. |
| `CEP_LOCALIDADE_DF_PENDENTE` | Localidade proposta, preservando a necessidade de julgamento humano no DF. |
| `CEP_CONFLITO_GEOGRAFICO` | UF e/ou cidade em uma única decisão atômica. |

São conferidos campo, versão da evidência, `pendente_revisao`, snapshot,
consulta confirmada, CEP exato, fontes/horários persistidos e correspondência da
proposta com o endereço sanitizado. A proposta passa pelas regras locais.

Preenchimento automático, equivalência, validação parcial, limite, falha de rede,
fontes divergentes, contexto incompleto e evidência insuficiente não geram
propostas automáticas nesta etapa. Não se cria uma pendência para cada alerta.
Não há rede no serviço de revisão.

O gerador roda apenas na criação de novos snapshots. Replay do processamento
retorna a execução existente; não preenche retroativamente históricos antigos.
Falha na criação de uma pendência desfaz o lote tratado e conserva a execução de
falha e as evidências anteriores, conforme o fluxo já existente.

## Contrato Python para os futuros adaptadores REST/Templates

Arquivo: `apps.etl.services.review`.

```python
pending = propose_correction(
    validacao_id=validacao.pk,
    user=request.user,
    valores_propostos={"bairro_informado": "Novo Bairro"},
)

decision = decide_pending(
    pendencia_id=pending.pk,
    user=request.user,
    resultado="aprovada",  # ou "rejeitada"
    justificativa="Endereço conferido com o proprietário.",
)
```

`propose_correction` admite somente um campo efetivamente ausente, identificado
por contrato explícito já existente: `ID_AUSENTE`, `RAZAO_AUSENTE`, `CNPJ_AUSENTE`,
`CEP_AUSENTE`, `UF_AUSENTE`, `CIDADE_AUSENTE`, `BAIRRO_AUSENTE` ou `DATA_AUSENTE`.
Recebe texto não vazio, até 10000 caracteres por campo. A proposta é normalizada
na aprovação; o texto proposto original permanece registrado. Telefone/e-mail/
vendedor ausentes não têm esses contratos de validação atuais e ficam fora deste
primeiro serviço. Correção arbitrária de campos preenchidos/inválidos também
fica fora do escopo.

### Evolucao aprovada — correcoes de valores existentes

O contrato foi ampliado para aceitar, alem das ausencias acima, somente estas
combinacoes de campo e validacao: `cnpj` com `CNPJ_ESTRUTURA_INVALIDA`,
`CNPJ_EXCEDE_LIMITE`, `CNPJ_SEQUENCIA_REPETIDA` ou `CNPJ_VERIFICADOR_INVALIDO`;
`telefone` com `TELEFONE_FORMATO_INVALIDO`, `TELEFONE_DDD_OU_TAMANHO` ou
`TELEFONE_INVALIDO`; `email` com `EMAIL_SINTAXE_INVALIDA`; `cep` com
`CEP_FORMATO_INVALIDO`; `uf` com `UF_INVALIDA`; e `data_cadastro` com
`DATA_INVALIDA`, `DATA_AMBIGUA` ou `DATA_FORMATO_NAO_SUPORTADO`.

Cada proposta continua limitada a um unico campo, validacao persistida e
execucao/snapshot coerentes. O valor explicito e validado pelas regras locais
existentes; `DATA_AMBIGUA` exige formato explicito que o parser interprete sem
inferencias. `CEP_ZERADO`, duplicidades, `TIPO_INVALIDO`,
`BAIRRO_CONTEXTO_NAO_CONFIRMADO` e codigos de evidencia postal/informativos
continuam inelegiveis para proposta manual. Validacao tecnica nao comprova a
verdade cadastral. A proposta permanece imutavel, exige decisao humana e nao
escreve no bruto ou no snapshot tratado. O autor e instante permanecem na
pendencia; esta evolucao nao cria um evento publico de auditoria para proposta.

A mesma evidência/proposta retorna a pendência existente; outra proposta para
ela resulta em conflito. Não há edição de propostas ou reabertura de decisões.

`decide_pending` aceita apenas `aprovada`/`rejeitada` e justificativa de 1–2000
caracteres, desconsiderando espaços externos. Não recebe do payload proprietário,
decisor, evento, valores aprovados ou status técnico.

Ambos exigem usuário Django autenticado, persistido e ativo, proprietário do
arquivo, e snapshot de tratamento concluído. Retornam os modelos persistidos.
Erros de domínio usam `ValidationError`; conflitos usam `ReviewConflict`, sua
subclasse; autorização usa `PermissionDenied`; IDs inexistentes usam
`DoesNotExist` do respectivo model. O futuro adaptador deve validar sintaxe/tipos
dos IDs, filtrar consultas pelo proprietário e mapear os erros para respostas
REST, por exemplo 400/409/404. Estas rotas ainda não existem.

## Transação, concorrência e preservação

Os comandos são `transaction.atomic`. O lock de `ClienteTratado` serializa
propostas e decisões do mesmo cliente; a decisão também bloqueia sua pendência.
Locks de pendências diferentes seguem a mesma ordem. Constraints únicas dão uma
segunda proteção contra duplicidade.

Uma repetição com mesmo usuário, resultado e justificativa normalizada retorna
a decisão já persistida, sem novo evento. Outra decisão ou justificativa resulta
em conflito. A decisão é terminal.

Para validar decisões subsequentes, um helper interno combina o snapshot com os
valores anteriormente aprovados no mesmo cliente/execução. Ele não é Gold nem
API pública. Uma aprovação verifica se os campos propostos ainda correspondem
ao contexto anterior. Propostas geográficas verificam também CEP, UF, cidade,
bairro e agrupamento. Uma proposta obsoleta não pode ser aprovada; pode ser
rejeitada. Propostas independentes continuam decidíveis.

A aprovação reutiliza `normalize_records`, recusa erros técnicos nos campos
afetados e registra valores canônicos, inclusive agrupamento e bairro derivados
quando o contexto geográfico muda. O restante do cadastro pode continuar
inválido: aprovar um bairro não torna válido um CNPJ inválido. Esta etapa não
recalcula métricas de lote nem afirma resolução global das validações.

Bruto, arquivo, hash, `ClienteTratado`, validações, alterações automáticas e
métricas originais permanecem intactos. Não são criadas `AlteracaoAuditada`
fingindo que a decisão humana fazia parte do tratamento automático. Antes/depois
da revisão ficam na decisão ligada ao evento. Uma rejeição tem
`valores_aprovados={}` e não apaga a inconsistência original.

Reprocessamento sempre parte do bruto, cria novas evidências e novas pendências,
e não reaplica decisões anteriores. As decisões antigas permanecem vinculadas
ao snapshot original.

A disciplina aditiva é garantida pelos serviços; como no restante do ETL, acesso
direto privilegiado ao SQL/ORM pode contorná-la. Não foram adicionados triggers
de imutabilidade ou um motor de versionamento universal.

## Auditoria

Uma decisão cria `correcao_aprovada` ou `correcao_rejeitada`, com origem `usuario`,
iniciador e decisor autenticados, arquivo/execução, entidade `cliente_tratado`,
ID do cliente, regra `REVISAO_HUMANA`, versão `5a.1` e vínculo com o evento real
de conclusão do tratamento quando existente. `resultado=sucesso` significa que
o comando foi registrado, inclusive no caso de rejeição.

Justificativa e valores cadastrais ficam em `DecisaoRevisao`; o evento conserva
somente metadados técnicos (`canal`). O vínculo `evento.decisao_revisao` permite
consultar o antes/depois. Não foi necessário relaxar a sanitização de `audit.py`.

Evento, decisão e situação da pendência são persistidos atomicamente. Falha em
qualquer etapa, ou rollback externo, não conserva decisões/eventos parciais.
A criação da proposta registra origem, autor quando manual e instante, sem
inventar uma aprovação ou uma operação histórica.

## Testes e verificação

`tests/test_review.py` cobre contratos postais, exclusões conservadoras,
aprovação/rejeição, justificativa, autorização, replay/conflitos, valores
inválidos, pendências incoerentes, contexto obsoleto, propostas independentes,
concorrência real em conexões PostgreSQL distintas, rollback, geração transacional,
snapshots e reprocessamento. `tests/test_review_migration.py` exercita a migration
sobre dados anteriores e comprova preservação sem backfill.

Verificação executada em 16/11/2026:

| Verificação | Resultado |
|---|---|
| `manage.py check` | Sem problemas. |
| `manage.py makemigrations --check --dry-run` | Nenhuma alteração de schema pendente. |
| Primeira rodada focada | 42 testes passaram; posteriormente foram acrescentados casos adicionais. |
| Suíte completa final | **715 testes passaram em 139,92 s**, incluindo 53 casos novos de revisão/migration. |
| Ruff nos seis arquivos Python novos/alterados | Sem problemas. |
| `ruff format --check` nos mesmos arquivos | Seis arquivos formatados. |
| `git diff --check` | Sem erros de whitespace. |

Ambiente: Python 3.12.16, Django 5.2.18, DRF 3.18.3, pandas 2.3.3 e PostgreSQL
16.15. Docker não estava acessível; foram reutilizados os binários PostgreSQL já
disponíveis no workspace, sem instalar dependências. Foi inicializado um cluster
novo em `.tools/stage5a1-validation/pgdata`, somente em `127.0.0.1:55451`, com
base/usuário sintéticos `primora_stage5a1`. O pytest criou e removeu seu banco
separado de testes nesse servidor.

Os comandos de verificação sobrescreveram variáveis somente no processo, sem
editar `.env` ou usar credenciais/dados do banco de desenvolvimento. Arquivos
temporários sintéticos foram isolados em `.tools/stage5a1-validation/pytest-full`.
Foi necessário executar os testes com acesso adequado às pastas temporárias,
devido à restrição de acesso observada na análise anterior. As consultas postais
foram simuladas. O banco de desenvolvimento não recebeu migrations.
O servidor PostgreSQL isolado foi encerrado ao terminar a verificação, sem
excluir seus arquivos sintéticos ou qualquer histórico do projeto.

Os registros de testes das etapas anteriores continuam históricos.

## Continuidade

Ainda não há endpoints ou interface de revisão, reconsideração de decisão,
edição de proposta rejeitada, publicação Gold, exportação ou recálculo de
qualidade consolidada. Para substituir uma proposta terminal/obsoleta neste
escopo, reprocessar explicitamente e revisar as novas evidências. Um fluxo de
reconsideração aditiva exige contrato próprio, sem editar a decisão antiga.

A migration `0006` foi exercitada somente no PostgreSQL isolado com dados
sintéticos. Para usar o núcleo em outro ambiente, aplicar as migrations pelo
procedimento habitual do projeto.
