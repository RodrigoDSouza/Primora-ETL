# Backend 02 — API REST de auditoria

## Escopo e arquitetura

A API consulta exclusivamente evidências persistidas no PostgreSQL. Não registra eventos na leitura, não executa ETL e não reconstrói eventos antigos. Nenhum modelo, migration ou arquivo Angular foi alterado.

Reutiliza `visible_events`, `visible_executions`, `filter_history` e `AuditHistoryFilterForm` do histórico existente. Preserva `etl.view_all_audit`. As APIs operacionais de importação/execução continuam exclusivas do proprietário, inclusive para auditores globais.

O endpoint separado de execuções agrega valor: inclui execuções legadas sem eventos, aceita os mesmos filtros do histórico e oferece escopo global explicitamente autorizado. Reutiliza integralmente `ExecucaoSerializer` e a consulta em lote das evidências canônicas de autoria. O único ajuste no mixin operacional extrai a escolha do queryset base, sem ampliar sua autorização.

## Endpoints

| Método | Caminho | Resposta |
| --- | --- | --- |
| GET | `/api/v1/auditoria/eventos/` | Eventos paginados |
| GET | `/api/v1/auditoria/eventos/{uuid}/` | Um evento no mesmo contrato da lista |
| GET | `/api/v1/auditoria/execucoes/` | Execuções paginadas, incluindo legadas |

HEAD e OPTIONS seguem o DRF autenticado. POST, PUT, PATCH e DELETE retornam 405. O detalhe não aceita parâmetros de consulta.

## Autenticação e autorização

Autenticação por sessão Django existente (`SessionAuthentication`); não foi introduzido token, JWT ou login paralelo. Sem sessão válida, retorna 403 JSON, sem redirecionamento. Respostas têm `Cache-Control` privado e sem armazenamento.

Usuário comum: eventos de arquivos próprios, com execução ausente ou pertencente a arquivo do mesmo proprietário. Execuções são autorizadas pelo proprietário do arquivo, não pelo campo legado `ExecucaoETL.usuario`. Staff e `etl.view_eventoauditoria` não concedem acesso global. `etl.view_all_audit` amplia somente a consulta de auditoria.

`evento_origem_id` só é publicado se o evento de origem também estiver visível. A checagem usa `EXISTS` em SQL, independente dos filtros da lista. Auditor global pode receber uma referência de outro proprietário pois ela pertence ao seu escopo autorizado. Referências de execução incompatíveis com o arquivo do evento são projetadas como null, mesmo para auditor global. Relações históricas não são reescritas.

## Filtros das duas listas

Todos os filtros são opcionais, combinados por interseção. Parâmetros desconhecidos ou repetidos retornam 400. Valores vazios nos campos opcionais equivalem à ausência do filtro, conforme o formulário existente.

| Parâmetro | Formato e regra |
| --- | --- |
| `inicio` | Data `YYYY-MM-DD`, inclusive |
| `fim` | Data `YYYY-MM-DD`, inclusive; anterior a 9999-12-31; deve ser >= inicio |
| `operacao` | Código de `EventoAuditoria.Operacao` |
| `resultado` | `solicitado`, `iniciado`, `sucesso`, `com_alertas`, `falha` |
| `arquivo` | UUID de arquivo visível |
| `execucao` | UUID de execução visível; se arquivo também foi passado, devem corresponder |
| `usuario` | ID inteiro de iniciador ou decisor registrado em evento visível; não é filtro por proprietário |
| `cliente` | ID informado exato, até 255 caracteres, preservando zeros e espaços |
| `page` | Dígitos ASCII `[0-9]+`, valor >= 1; padrão 1; decimais, sinais e espaços são inválidos |

Datas usam `America/Sao_Paulo`, conforme a configuração Django. Eventos usam `criado_em`; execuções usam `iniciado_em`. O limite superior é o início do dia seguinte, exclusivo.

O cliente seleciona execuções que tenham `ClienteTratado.id_cliente` ou `RegistroBruto.dados_originais.id_cliente` correspondente e os eventos dessas execuções. Não retorna valores cadastrais, nem representa auditoria individual por cliente. Eventos apenas de arquivo, sem execução vinculada, não correspondem ao filtro de cliente.

Operação, resultado e usuário restringem execuções pela existência de eventos correspondentes. Execuções sem eventos não podem provar esses critérios e ficam fora desses filtros.

Operações aceitas: `arquivo_recebido`, `importacao_confirmada`, `tratamento_iniciado`, `tratamento_concluido`, `reprocessamento_solicitado`, `execucao_falhou`, `consulta_cep_solicitada`, `enriquecimento_cep_concluido`, `correcao_aprovada`, `correcao_rejeitada`, `analise_ia_solicitada`, `sugestao_ia_registrada`, `registro_inserido`, `valor_alterado`, `exclusao_logica`, `exportacao_gerada`. Aceitar um código não significa que exista produtor ativo de eventos para ele.

## Paginação e ordenação

Página fixa de 25 itens. `page_size`, `limit` e `ordering` não fazem parte deste contrato e retornam 400. Página numérica fora do intervalo retorna 404; valores inválidos de page retornam 400. Não há alias `last`.

Eventos: `-criado_em, -pk`. Execuções: `-iniciado_em, -pk`. UUID desempata timestamps iguais. Paginação por página não constitui snapshot transacional entre requisições: novos eventos podem deslocar itens durante a navegação.

Envelope estável: `count` (inteiro), `next` e `previous` (URL ou null), `results` (array).

## Contratos JSON

Exemplos ilustrativos com identificadores sintéticos, correspondentes aos campos reais dos serializers; a API não injeta dados de exemplo.

Lista de eventos (detalhe retorna diretamente o objeto de results):

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "70000000-0000-4000-8000-000000000001",
      "criado_em": "2026-11-24T10:00:00-03:00",
      "operacao": "importacao_confirmada",
      "origem": "usuario",
      "resultado": "sucesso",
      "arquivo_id": "70000000-0000-4000-8000-000000000002",
      "execucao_id": "70000000-0000-4000-8000-000000000003",
      "usuario_iniciador": {"id": 1, "nome_exibicao": "importador"},
      "usuario_decisor": null,
      "evento_origem_id": null
    }
  ]
}
```

`origem`: `usuario`, `sistema`, `ia`. Operação, origem ou resultado histórico fora dos enums conhecidos são publicados como null, sem copiar texto livre. IDs de arquivo, execução e origem podem ser null. Usuários são apenas `{id, nome_exibicao}` ou null; não incluem email, credenciais ou permissões. Nome de exibição usa nome completo ou username, conforme o serializer público existente.

Não são publicados metadados, mensagens dinâmicas, motivo livre, registro_id, entidade, códigos livres de regras do evento, dados originais, valores alterados, caminhos privados, hashes, métricas ou erros técnicos. A operação é o código estável; o consumidor pode traduzi-lo em rótulo local.

Lista de execuções usa o contrato já existente:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "70000000-0000-4000-8000-000000000003",
      "arquivo": {"id": "70000000-0000-4000-8000-000000000002", "nome_original": "clientes.csv"},
      "tipo": "importacao",
      "status": "concluido",
      "iniciado_em": "2026-11-24T10:00:00-03:00",
      "finalizado_em": "2026-11-24T10:00:01-03:00",
      "usuario_solicitante": null,
      "executor": null,
      "total_linhas": 1,
      "versao_regras": ""
    }
  ]
}
```

Autoria de execução vem somente dos eventos canônicos persistidos, compatíveis com seu arquivo: confirmação/falha de importação ou início de tratamento. Não deriva do proprietário nem do usuário legado da execução. Evidências conflitantes ou ausentes mantêm `usuario_solicitante: null`. Eventos do sistema podem provar `executor: {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}` mesmo sem iniciador humano. Executor humano exige evidência consistente e usa `{tipo: "usuario", nome_exibicao: "..."}`. O serializer existente não atribui executor IA.

## Códigos HTTP

| Código | Situação |
| --- | --- |
| 200 | Consulta válida, inclusive lista vazia |
| 400 | Filtros inválidos, desconhecidos, repetidos ou incompatíveis; referência de filtro inexistente ou fora do escopo |
| 403 | Sessão ausente/inválida |
| 404 | Evento inexistente, UUID de detalhe malformado ou fora do escopo; página inexistente |
| 405 | Método não permitido |
| 503 | Falha de banco, sanitizada pelo handler existente |
| 500 | Falha inesperada sanitizada pelo handler existente |

Erros de filtros usam um objeto com listas de mensagens por campo, incluindo `__all__` para validações combinadas. Exemplo: `{"page": ["Certifique-se que este valor seja maior ou igual a 1."]}`. Os clientes devem usar status e nomes dos campos, não depender do texto traduzido. Erros de detalhe e infraestrutura usam `detail`.

## Consumo futuro pelo Angular

Usar HttpClient GET com a sessão existente, parâmetros via HttpParams e, se necessário no ambiente configurado, `withCredentials: true`. Exemplo de URL: `/api/v1/auditoria/eventos/?inicio=2026-11-01&fim=2026-11-24&operacao=tratamento_concluido&page=1`.

Tratar null como informação não identificada/indisponível, sem substituir pelo usuário logado ou proprietário. Renderizar nomes de usuário e arquivo por interpolação textual; nunca por innerHTML. Não montar mensagens a partir de metadados ou assumir que uma operação do sistema foi executada por seu iniciador humano. Tratar 403 como ausência de acesso autenticado, 400 como validação e 404 como recurso/página indisponível. Manter filtros ao paginar e reiniciar page ao mudá-los.

Não chamar APIs operacionais de outro proprietário com base no acesso de auditoria global: seus escopos são diferentes. CORS, autenticação entre domínios e implantação HTTPS permanecem na configuração existente, fora desta entrega; nenhum arquivo Angular foi modificado.

## Validação e limites

`tests/test_audit_api.py` cobre sessão, isolamento, permissão global, filtros individuais e combinados, datas locais, cliente bruto/tratado, referências inválidas, paginação, desempate, origem de outro usuário, projeção pública, legado/autoria conflitante, SQL somente SELECT, preservação integral das tabelas ETL, métodos proibidos, erros sanitizados e consultas constantes por página.

As listas sem filtros executam 2 consultas para eventos (count + página com EXISTS) e 3 para execuções (count + página + prefetch de autoria), após autenticação/cache de permissões. Sessão e permissões acrescentam consultas constantes; filtros de referência acrescentam validações limitadas. Não há N+1. O prefetch das evidências canônicas é proporcional ao histórico das 25 execuções da página.

Limitações: não há busca textual, exportação de auditoria, endpoint de alterações por campo, cursor ou snapshot de navegação. Filtros de cliente em JSON/joins e contagens podem exigir avaliação de planos/índices em bases grandes. A permissão global é ampla por desenho existente e sua concessão deve ser controlada. Nomes públicos de usuários e arquivos são dados dinâmicos explicitamente permitidos pelo contrato herdado. Metadados legados continuam integralmente no banco, sem projeção pública. Não há tentativa de corrigir silenciosamente inconsistências históricas.

Os testes usam PostgreSQL 17 exclusivo, banco `primora_audit_b02_fixes`, porta 55439, sem volumes e com dados em tmpfs. Pytest cria seu próprio banco `test_primora_audit_b02_fixes`. Nunca apontar os testes para banco de produção ou usar volumes existentes.

## Validação inicial (antes das correções pós-review)

Validação em 24/11/2026, no worktree `Primora-ETL-backend-rodrigo`, branch `dev/backend-rodrigo`, sobre HEAD `1c208841bbeec9d87dffbc4f8c254676a855f391`. Working tree inicialmente limpo e remoto confirmado no mesmo commit por `git ls-remote`.

| Verificação | Resultado |
| --- | --- |
| Novos testes `tests/test_audit_api.py` | 93 passaram em 40,95 s |
| Suíte completa PostgreSQL isolado | 1.059 passaram em 311,74 s, incluindo os novos testes |
| `manage.py check` | Sem problemas |
| `manage.py makemigrations --check --dry-run` | Nenhuma alteração detectada |
| Ruff nos arquivos Python desta entrega | Aprovado |
| Formatação dos seis arquivos desta entrega | Aprovada |
| `git diff --check` | Aprovado |
| Ruff global | I001 preexistente em `apps/api/views/importacao_commands.py` |
| Formatação global | Pendências preexistentes em `apps/api/views/importacao_commands.py`, `tests/test_api_import_commands.py` e bloco Python de `docs/etapa-5c-exportacao-gold.md` |

Os três arquivos com pendências preexistentes são idênticos ao HEAD e foram preservados. Portanto, a validação global de estilo não está completamente verde; a mudança de auditoria está validada funcionalmente e pronta para revisão com essa ressalva. Nenhum commit, push, merge ou rebase foi executado.

Para repetir a validação, disponibilizar um PostgreSQL exclusivo e definir `DJANGO_SECRET_KEY`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` e `POSTGRES_PORT` no processo. Com o ambiente Python do projeto ativo, executar no worktree:

```powershell
python -m pytest tests/test_audit_api.py -q
python -m pytest -q
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
git diff --check
```

Na validação inicial, o interpretador foi o ambiente existente em `Primora-ETL/.venv/Scripts/python.exe`; não foi criada uma instalação paralela. O contêiner exclusivo `primora-backend02-audit-tests-20261124` é descartável, sem volume persistente. Ele é encerrado e removido após os testes; nenhum banco ou volume anterior à tarefa foi removido.

## Correções pós-Code Review

Os seis arquivos da entrega original foram preservados. As correções alteram somente `apps/api/views/auditoria.py`, `apps/api/views/execucoes.py`, `tests/test_audit_api.py` e esta documentação; os serializers e os contratos JSON permanecem compatíveis. Nenhum serviço do histórico HTML, modelo, migration ou arquivo Angular foi alterado.

### Projeções SQL

A API mantém os predicados de `visible_events`, mas substitui seu carregamento abrangente por `select_related` e `only` restritos. Mantém da execução apenas seu UUID e o UUID do arquivo, necessários à verificação de consistência. Dos iniciadores e decisores carrega somente ID, username e nomes, usados pelo resumo público. Não materializa o objeto de arquivo nem o objeto de evento de origem; a referência pública de origem depende de `EXISTS` no mesmo escopo autorizado.

A lista de execuções também restringe seus campos e os eventos canônicos de autoria. O mixin operacional ganhou apenas um ponto de extensão `get_identity_events`; a projeção restrita é aplicada pela view de auditoria. A validação do filtro `usuario` consulta somente a chave do usuário, preservando o queryset de atores autorizados do formulário compartilhado.

Inspeção do SELECT gerado pelo compilador Django, comparando o plano anterior com o final:

| Consulta | Colunas antes | Colunas depois | Colunas password antes/depois | Colunas metadados antes/depois |
| --- | --- | --- | --- | --- |
| Evento com anotação de origem | 80 | 21 | 2 / 0 | 2 / 0 |
| Execuções, consulta principal | 27 | 10 | 0 / 0 | 0 / 0 |
| Eventos canônicos de autoria | 26 | 10 | 1 / 0 | 1 / 0 |

As 21 expressões dos eventos compreendem dez campos próprios, oito campos dos dois usuários, dois campos da execução e uma anotação `EXISTS`. Não selecionam email, metadados, hashes, métricas, erros técnicos ou campos de credenciais. JOINs com arquivos permanecem quando necessários à autorização, sem selecionar seus campos privados.

Os testes também capturam o SQL efetivamente executado pelo PostgreSQL, incluindo consultas com filtro de usuário e prefetch de autoria, e verificam a ausência dos campos privados. A consulta interna de `SessionAuthentication` ao usuário autenticado pertence ao framework e não é a projeção pública da auditoria; ela continua com o comportamento Django existente.

### Paginação final

| Entrada | HTTP |
| --- | --- |
| `page=1` | 200 |
| `page=2` com segunda página existente | 200 |
| `page=0`, `page=-1`, `page=abc` | 400 |
| `page=1.0`, `page=1.00` | 400 |
| Sinal positivo, espaços ou dígitos fora de ASCII | 400 |
| Página inteira positiva fora do intervalo | 404 |

O parâmetro opcional ausente ou vazio mantém a primeira página. Zeros à esquerda são aceitos se o valor for positivo. A validação usa a representação textual antes da conversão do inteiro; portanto, o formulário e o paginador não divergem para decimais. O envelope, limite de 25 e ordenação permanecem iguais.

### Cobertura adicional

Foram adicionados 38 casos, preservando os 93 anteriores: paginação estrita; mesmo cliente em dois proprietários; filtro exclusivo por decisor; eventos sem arquivo/autoria; origem estrangeira na listagem; login real por sessão e logout; projeção SQL e resposta sem dados privados; filtros combinados; deduplicação e autoria com cinco eventos por execução; consultas com 1 e 27 execuções, nos escopos comum e global.

No cenário de sessão real com filtros `usuario`, `operacao` e `resultado`, os limites testados são 7 SELECTs para eventos e 8 para execuções, incluindo autenticação, permissões, validação do ator, contagem, página e prefetch quando aplicável. O total permanece constante entre os volumes testados. Esses limites não constituem benchmark de latência nem garantia de custo em bases grandes. Contagens, `distinct()`, filtros por cliente e navegação por páginas profundas continuam sujeitos às limitações registradas acima.

### Resultado final das correções

Validação concluída em 24/11/2026, mantendo branch `dev/backend-rodrigo` e HEAD `1c208841bbeec9d87dffbc4f8c254676a855f391`:

| Verificação | Resultado |
| --- | --- |
| Novos casos pós-review, executados separadamente | 38 aprovados; 93 anteriores não selecionados; 22,21 s |
| API de auditoria completa | 131 aprovados em 66,30 s |
| Suíte completa com PostgreSQL isolado | 1.097 aprovados em 329,14 s |
| Django check | Sem problemas |
| Verificação de migrations | Nenhuma alteração detectada |
| Ruff e formatação dos seis arquivos da entrega | Aprovados |
| `git diff --check` | Aprovado |
| Inspeção SQL compilado e testes com SQL capturado | Projeções restritas confirmadas; sem N+1 nos cenários testados |

Não foram detectadas regressões na suíte executada. Permanecem exclusivamente as pendências globais de estilo preexistentes listadas na validação inicial; seus arquivos não foram modificados.

O PostgreSQL desta rodada usa o contêiner temporário `primora-backend02-fixes-tests-20261124`, porta 55439 e dados em tmpfs, sem volumes persistentes. Ele é encerrado e removido após a validação. Os bancos e volumes anteriores à tarefa são preservados. Nenhum commit, push, merge ou rebase foi executado; a publicação depende de autorização posterior do responsável.
