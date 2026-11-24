# Backend 01 — Processamento, resultados e correções do review

Branch `dev/backend-rodrigo`, base `35cc950`, entrega futura para `integracao-angular`.
Sem alterações Angular, modelos, migrations, filas ou configuração global do PostgreSQL.
As alterações permanecem sem commit.

## Segurança e projeção pública

Autenticação por sessão Django; POST exige CSRF válido e origem aceita. Recursos
são filtrados pelo proprietário. Sem autenticação: 403; recurso inexistente,
UUID inválido na URL ou outro proprietário: 404. Permissões globais de auditoria
não ampliam o acesso. Respostas são privadas e não armazenáveis em cache.

`ExecucaoETL.erro_resumido` não é publicado. `erro` é null ou objeto com código e
mensagem de catálogo controlado. Mensagens internas e evidências permanecem no banco.
Não há filtragem por palavras como password ou secret.

Métricas permitidas: `recebidos`, `tratados`, `registros_com_alertas`, `cnpj_validos`,
`cnpj_invalidos`, `cnpj_ausentes`, `ceps_com_problemas`, `datas_inconsistentes`,
`campos_normalizados`. Dentro de `cep`, somente `requisicoes`, `ceps_distintos`,
`consultas_com_tentativas`, `bairros_preenchidos`. Somente inteiros não negativos
existentes são publicados, preservando seus valores; booleanos, tipos incompatíveis,
configurações e chaves desconhecidas são omitidos. Não há recálculo ou preenchimento.

`dados_originais` expõe valores escalares ou null das 11 colunas cadastrais:
`id_cliente`, `razao_social`, `cnpj`, `telefone`, `email`, `bairro_informado`, `cep`,
`cidade`, `uf`, `data_cadastro`, `vendedor_responsavel`. Colunas extras e objetos/listas
não fazem parte da projeção pública. Alterações retornam valores escalares;
valores estruturados são representados por null. `validacoes[].detalhes` retorna
`{}`: nenhum JSON livre de detalhes foi aprovado para publicação. Os dados completos
continuam preservados no banco; esta projeção não modifica registros históricos.
Os valores cadastrais explicitamente permitidos são dados autorizados do proprietário.

## POST /api/v1/importacoes/{uuid}/processar/

Content-Type `application/json`. Inicial:

```json
{}
```

Equivale a `{"reprocessar": false}`. Reprocessamento (substituir pelo UUID real):

```json
{
  "reprocessar": true,
  "execucao_anterior_id": "<uuid da execução anterior>"
}
```

Booleano JSON estrito. UUID anterior é obrigatório exclusivamente no reprocessamento.
Campos desconhecidos, listas, JSON inválido, chaves repetidas e valores não finitos
são rejeitados. Corpo não vazio em formato não JSON recebe 415; corpo vazio segue
o comportamento DRF de objeto vazio. A importação bruta deve estar confirmada e
concluída. Reutiliza `process_import()`, com `consult_cep=False` e `verify_sources=False`,
mesmo quando a configuração global de CEP está habilitada.

### Política REST de repetição

| Situação | Resultado |
| --- | --- |
| Inicial sem tratamento | Cria primeira rodada |
| Inicial após sucesso | Reutiliza a última rodada, mesmo se a versão das regras mudou |
| Inicial após falha | 409 `reprocessamento_exigido`, com UUID falho; não tenta novamente |
| Execução persistida em andamento | 202 com execução existente |
| Reprocessar com UUID da última rodada | Cria nova rodada; se a última está em andamento, reutiliza |
| Repetir referência que criou diretamente a última rodada | Reutiliza essa rodada, inclusive falha, sem criar outra |
| Referência antiga após outras rodadas | 409 `referencia_desatualizada`, com resumo da rodada mais recente |
| Referência inexistente ou de outro proprietário | 404 |
| Referência acessível de arquivo, tipo ou origem incompatível | 400 |
| Arquivo bloqueado por outra operação | 409 `processamento_em_andamento`, sem aguardar |

O vínculo da repetição direta é comprovado pelo evento persistido
`reprocessamento_solicitado` e seu UUID anterior. Sem esse vínculo, a referência
antiga recebe conflito. Não há chave permanente de idempotência por requisição.
Repetir uma rodada falha diretamente identificada retorna 500/503 com seu UUID;
repetir o pedido inicial após falha retorna 409 exigindo decisão explícita.

Esta política é exclusiva da REST. Views Django e comando `tratar_importacao`
preservam o comportamento anterior do serviço, inclusive retentativa após falha.

### Falhas e contrato HTTP

O serviço acrescenta somente nas falhas `metricas._falha_codigo`, classificação
interna não publicada. Não há migration nem alteração da assinatura do serviço.
Contagens, mensagens internas existentes, rollback parcial e auditoria permanecem.
A classificação usa SQLSTATE da cadeia de causas, nunca o texto de `erro_resumido`.
Classe `08` e códigos `57P01`, `57P02`, `57P03`, `53300` identificam indisponibilidade
conhecida. Demais falhas, inclusive integridade, DatabaseError genérica e
OperationalError sem prova estruturada, são técnicas. SQLSTATE `55P03` no adaptador
indica disputa por bloqueio. Legados sem código conhecido recebem erro técnico genérico.

O handler global das APIs anteriores não foi alterado. Os endpoints novos têm
classificação própria. Falhas anteriores à criação da execução não inventam UUID;
quando a execução falha foi persistida, seu identificador é retornado. Se a falha
impede commit/conectividade, a transação pode não preservar execução e auditoria;
resta o log técnico sanitizado. Não se promete auditoria no banco indisponível.

| HTTP | Uso |
| --- | --- |
| 200 | Conclusão ou reutilização de snapshot concluído |
| 202 | Execução persistida em andamento; não cria worker assíncrono |
| 400 | Parâmetro inválido ou referência acessível incompatível |
| 403 | Sessão ausente ou CSRF rejeitado |
| 404 | Recurso inexistente, UUID inválido na URL ou outro proprietário |
| 409 | Conflito de estado, referência antiga, retentativa não explícita ou arquivo ocupado |
| 415 | Corpo não vazio em formato não suportado |
| 500 | Falha técnica sem comprovação de indisponibilidade |
| 503 | Indisponibilidade comprovada por classificação estruturada |

Falha técnica sem execução persistida:

```json
{
  "erro": {
    "codigo": "falha_tecnica",
    "mensagem": "Não foi possível concluir o processamento."
  }
}
```

Indisponibilidade comprovada sem execução persistida:

```json
{
  "erro": {
    "codigo": "dependencia_indisponivel",
    "mensagem": "Serviço temporariamente indisponível."
  }
}
```

Conflitos usam os códigos `estado_incompativel`, `reprocessamento_exigido`,
`referencia_desatualizada` e `processamento_em_andamento`, com mensagens controladas.
Erros de parâmetros seguem DRF: objeto por campo ou `non_field_errors`.

### Resumo de execução

| Campo | Tipo/conteúdo |
| --- | --- |
| `id`, `arquivo_id` | UUID string |
| `execucao_origem_id` | UUID string ou null |
| `tipo` | importacao ou tratamento |
| `status` | executando, concluido, concluido_com_alertas, falhou |
| `versao_regras` | String persistida |
| `iniciado_em`, `finalizado_em` | Datetime ISO; finalização pode ser null |
| `total_linhas` | Inteiro persistido |
| `metricas` | Contagens públicas persistidas |
| `erro` | null ou objeto `codigo`, `mensagem` |

Em conflito com execução existente, o resumo permanece e `erro` descreve o conflito
da requisição, sem alterar o status persistido. Em erro de execução, descreve a falha.

## GET /api/v1/execucoes/{uuid}/resultados/

Somente `page`, uma vez; paginação DRF fixa de 25 registros. Página inválida: 404;
parâmetros desconhecidos ou repetidos: 400. Consulta de snapshot falho continua 200.

Resposta: `count` (total real de brutos), `next`, `previous` (URL ou null),
`execucao` (resumo acima), `results` (array da página).
Cada registro: `id` inteiro, `execucao_id` da importação bruta, `numero_linha`,
`status_leitura`, `dados_originais` projetados e `tratado` (objeto ou null).
Tratado: `id`, `execucao_id`, `registro_bruto_id`, as 11 colunas cadastrais,
`bairro_agrupamento`, `status_cnpj`, `status_cep`, `status_qualidade`, `processado_em`,
`alteracoes`, `validacoes`. Datas tratadas usam ISO; valores cadastrais podem ser null.
Alteração: `id`, `campo`, `valor_original`, `valor_tratado`, `codigo_regra`,
`versao_regra`, `criado_em`. Validação: `id`, `campo`, `codigo_regra`, `resultado`,
`severidade`, `mensagem`, `detalhes` (sempre `{}`).

Somente o tratamento do snapshot pedido é carregado. Importação bruta tem tratado
null; tratamento falho não é substituído por outra rodada. Vínculos de proprietário,
arquivo e origem são conferidos. Prefetch após paginação evita N+1: oito SELECTs
com um registro e com uma página de 25 registros tratados.
GET não dispara processamento, CEP, Gold ou escrita ETL/auditoria. Django pode
invalidar uma sessão obsoleta durante autenticação, inclusive em GET; isso não é
escrita nas tabelas ETL.

## Limites e operação síncrona

Limites existentes revisados e preservados: upload 10 MiB; 50 mil linhas; 200 colunas;
2 milhões de células; 50 MiB expandido. Handler multipart interrompe excesso;
formulário, serviço e leitores também verificam limites. REST processa brutos já confirmados.

`select_for_update(nowait=True)` evita espera entre operações no mesmo arquivo,
sem configuração global do PostgreSQL. Não elimina bloqueios em outros objetos.
Não há limitação de concorrência entre arquivos, orçamento de CPU ou tempo máximo.
O lote é carregado em memória; objetos Python e evidências podem consumir muito mais
que o arquivo. Arrays de evidências não têm limite próprio de bytes.
Antes de produção: medir carga máxima, dimensionar workers/conexões, limitar
concorrência no proxy, alinhar timeouts e configurar HTTPS, hosts e origens CSRF.
Nenhuma infraestrutura adicional foi aplicada. NOWAIT não substitui teste de carga.

## Validação e compatibilidade

Cluster exclusivo `127.0.0.1:55441`, usuário `backend01_test`, banco-base `postgres`;
pytest usa banco próprio `test_postgres`. Cluster/logs em
`C:/Users/03393033107/Primora-ETL/.tools/backend01-validation` no worktree original.
Foi reutilizado o cluster dedicado anterior, sem reinicialização, sem apagar dados
e sem acessar volumes ou bancos de aplicação.

Validação final das correções:

- Testes direcionados de API e regressão do serviço: **62 aprovados em 29,18 s**.
- Suíte completa PostgreSQL: **966 aprovados em 296,32 s**.
- Django check: sem problemas; `makemigrations --check --dry-run`: nenhuma mudança.
- Ruff e formatação: aprovados nos sete arquivos Python da entrega.
- `git diff --check`: sem erros de whitespace.
- Logs: `corrections-focused.log` e `corrections-full.log` no diretório acima.

Com variáveis de ambiente apontando exclusivamente para o cluster dedicado, foram
executados `python -m pytest tests/test_api_processamento.py
tests/test_api_processamento_reliability.py tests/test_processing.py -q` e
`python -m pytest -q`, ambos com `-p no:cacheprovider` e diretórios temporários
exclusivos. Também foram executados `python manage.py check`,
`python manage.py makemigrations --check --dry-run`, Ruff check e format --check.
Os testes incluem falha parcial, repetição de rodada falha, formatos legados,
erros do adaptador e bloqueio real com conexões concorrentes.
As 966 aprovações incluem regressões dos consumidores Django e CLI e da retentativa
original do serviço. O cluster dedicado foi encerrado após os testes, preservando
seus arquivos e logs. Não houve commits ou publicação.

Pendências globais anteriores: I001 em `apps/api/views/importacao_commands.py`;
formatação nesse arquivo, `tests/test_api_import_commands.py` e no exemplo Python de
`docs/etapa-5c-exportacao-gold.md`. Esses arquivos continuam iguais à base.

APIs existentes de metadados, revisão e importação mantêm seus contratos. A projeção
pública endurecida substitui a proposta dos endpoints novos, ainda não publicados.
Não inclui Google Login, API Gold, API de auditoria ou frontend.
