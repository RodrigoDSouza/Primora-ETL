# Etapa 5A.2 — Contrato REST de revisão humana

**Data:** 16/11/2026. **Branch:** `dev-rodrigo`. **Consumidor:** Angular de Valter,
desenvolvido separadamente em `dev-valter`.

Esta etapa acrescenta adaptadores HTTP para os serviços da
[Etapa 5A.1](etapa-5a1-revisao-humana.md). Os comandos delegam diretamente a
`propose_correction(validacao_id, user, valores_propostos)` e
`decide_pending(pendencia_id, user, resultado, justificativa)`, usando argumentos
nomeados e `request.user`. As views não implementam aprovação, normalização ou
gravação própria de decisões.

## Endpoints

Usar barra final e prefixo `/api/v1/`.

| Método e URL | Resposta 200 |
|---|---|
| `GET /api/v1/execucoes/{uuid}/pendencias/` | Lista paginada de pendências da execução própria. |
| `GET /api/v1/pendencias/{uuid}/` | Pendência com evidência resumida e decisão, se houver. |
| `POST /api/v1/validacoes/{id}/propostas/` | Pendência criada ou já existente por repetição idêntica. |
| `POST /api/v1/pendencias/{uuid}/decisoes/` | Decisão criada ou já existente por repetição idêntica. |

Execução, pendência, decisão e evento usam UUID em strings. Validação, cliente e
registro bruto usam inteiros positivos (`BigAutoField`); o ID da validação **não
é** UUID. UUID malformado, ID de validação inválido/fora do intervalo bigint,
recurso inexistente e recurso de outro proprietário retornam 404 JSON.

GETs admitem HEAD e OPTIONS. POSTs admitem OPTIONS. PUT, PATCH, DELETE e métodos
incompatíveis retornam 405, respeitando a autenticação/CSRF antes do dispatch.
Não existe alteração direta ou exclusão desses recursos.

## Autenticação, propriedade e CSRF

Usar a sessão Django já existente. Não há JWT, novo login JSON, CORS aberto ou
alteração dos cookies nesta etapa. Recomendação para o Angular: mesma origem ou
proxy que preserve cookies, URLs relativas e cabeçalho CSRF. Não é necessário
acesso JavaScript ao cookie HttpOnly `sessionid`.

1. Obter o cookie `csrftoken` pela página existente `GET /conta/entrar/`.
2. Autenticar no login Django existente (`POST /conta/entrar/`, formulário com
   `username`/`password` e CSRF). Esse login é HTML, com redirecionamento.
3. Após autenticar, reler o cookie CSRF: o login rotaciona o token.
4. Nos dois comandos REST, enviar cookie de sessão, `Content-Type:
   application/json` e `X-CSRFToken: <valor atual do csrftoken>`.
5. Logout existente: `POST /conta/sair/`, também protegido por CSRF.

Exemplo de chamada para o adaptador Angular configurar:

```http
POST /api/v1/pendencias/11111111-1111-4111-8111-111111111111/decisoes/
Content-Type: application/json
X-CSRFToken: <token obtido do cookie; não é um valor fixo>
Cookie: sessionid=<sessão do navegador>; csrftoken=<token atual>
```

O navegador gerencia cookies; não inserir credenciais/tokens reais no código ou
na documentação. A integração XSRF do Angular/proxy deve ser conferida por Valter.
Em desenvolvimento HTTP local, usar a configuração documentada de cookies;
em HTTPS, conservar cookies seguros e validação de origem. Esta etapa não muda
settings de segurança para facilitar o cliente.

Sem sessão autenticada, a configuração atual `SessionAuthentication` retorna
**403 JSON**, sem redirecionar para HTML (não 401). Sessão inativa/expirada também
é recusada. POST autenticado sem CSRF, com token inválido ou origem inválida
retorna 403 antes de executar o serviço.

A autorização segue o proprietário do arquivo da execução. Staff, superusuário
e permissão `view_all_audit` não ampliam esse escopo na API. Consultas são
filtradas antes de serializar e verificadas por permissão de objeto. Vínculos
incoerentes que apontem evidências para outro snapshot também não são expostos.
Todas as respostas dos endpoints novos recebem `Cache-Control` com `no-store`.

## Payloads aceitos

Somente JSON, objetos com os campos descritos abaixo. Campos extras são erro
400, mesmo que pareçam metadados inofensivos. Não enviar `usuario`,
`usuario_decisor`, `proprietario_id`, `evento`, `situacao` ou `valores_aprovados`.
Identidades sempre vêm da sessão.

JSON malformado, chaves duplicadas (inclusive aninhadas), NaN e Infinity são
recusados com 400. Formulário/multipart/texto nos comandos retorna 415.
Strings não são obtidas por coerção de números, booleanos ou objetos.

### Propor correção de campo ausente

`POST /api/v1/validacoes/123/propostas/`

```json
{
  "valores_propostos": {
    "bairro_informado": "Novo Bairro"
  }
}
```

O dicionário deve ser não vazio, com valores textuais não vazios de até 10000
caracteres. O serviço exige exatamente o campo ausente identificado pela
validação. Contratos admitidos: `ID_AUSENTE`, `RAZAO_AUSENTE`, `CNPJ_AUSENTE`,
`CEP_AUSENTE`, `UF_AUSENTE`, `CIDADE_AUSENTE`, `BAIRRO_AUSENTE`, `DATA_AUSENTE`.
Não é um endpoint genérico para editar qualquer campo ou corrigir qualquer erro.

Regras de validade, snapshot concluído e ausência são verificadas pelo serviço.
Um CNPJ com verificadores inválidos não pode ser aprovado por esta via.
O texto proposto é preservado; os valores canônicos ficam na decisão aprovada.

**Retorno:** objeto de pendência, como no GET detalhe. Primeira criação e replay
retornam **200**, e não 201: o serviço retorna o objeto persistido sem sinalizar
criação/repetição. Não há precheck de criação sujeito a corrida.

### Aprovar ou rejeitar

`POST /api/v1/pendencias/11111111-1111-4111-8111-111111111111/decisoes/`

```json
{
  "resultado": "aprovada",
  "justificativa": "Endereço conferido com o proprietário."
}
```

Para rejeitar:

```json
{
  "resultado": "rejeitada",
  "justificativa": "A referência postal não corresponde ao cadastro confirmado."
}
```

`resultado` admite somente `aprovada`/`rejeitada`. Justificativa textual é
obrigatória, até 2000 caracteres; espaços externos são removidos pelo serviço,
e texto composto apenas por espaços é recusado. Caracteres não suportados pelo
PostgreSQL são recusados.

Valores, autor e evento não podem ser escolhidos no payload. A decisão toma os
valores da proposta persistida e os valida pelas regras Python existentes.

## Representação de pendência

Exemplo fictício, equivalente ao retorno da criação de uma proposta manual:

```json
{
  "id": "11111111-1111-4111-8111-111111111111",
  "execucao_id": "22222222-2222-4222-8222-222222222222",
  "cliente_id": 50,
  "registro_bruto_id": 40,
  "validacao_origem": {
    "id": 123,
    "campo": "bairro_informado",
    "codigo_regra": "BAIRRO_AUSENTE",
    "severidade": "alerta",
    "mensagem": "Bairro não informado; nenhum bairro foi inferido por CEP."
  },
  "consulta_cep_id": null,
  "origem": "usuario",
  "campos": ["bairro_informado"],
  "valores_anteriores": {"bairro_informado": null},
  "valores_propostos": {"bairro_informado": "Novo Bairro"},
  "proposta_por": {"id": 7, "nome_exibicao": "Pessoa de Teste"},
  "situacao": "aberta",
  "versao_contrato": "5a.1",
  "criado_em": "2026-11-16T10:00:00-03:00",
  "decisao": null
}
```

| Atributo | Semântica |
|---|---|
| `situacao` | `aberta`, `aprovada` ou `rejeitada`; não é status de qualidade. |
| `origem` | `postal` ou `usuario`; no primeiro caso `proposta_por=null`. |
| `campos` | Campos decididos em conjunto; um conflito postal pode envolver UF e cidade. |
| `valores_anteriores` | Somente os campos da proposta; o contexto interno completo não é exposto. |
| `valores_propostos` | Proposta original persistida. |
| `validacao_origem` | Evidência resumida; não inclui JSON interno arbitrário. |
| `decisao` | `null` enquanto aberta; após decisão, objeto descrito abaixo. |

Não se expõem original completo, caminhos de storage, SHA, traceback ou resposta
HTTP bruta de provedores. `consulta_cep_id` é apenas uma referência opcional.
O nome de usuário prefere nome completo e usa username como fallback, conforme
o serializer já existente, sem expor e-mail ou senha.

## Representação de decisão

Resposta fictícia de aprovação da proposta acima:

```json
{
  "id": "33333333-3333-4333-8333-333333333333",
  "pendencia_id": "11111111-1111-4111-8111-111111111111",
  "usuario": {"id": 7, "nome_exibicao": "Pessoa de Teste"},
  "resultado": "aprovada",
  "justificativa": "Endereço conferido com o proprietário.",
  "decidido_em": "2026-11-16T10:05:00-03:00",
  "valores_anteriores": {"bairro_informado": null, "bairro_agrupamento": null},
  "valores_aprovados": {"bairro_informado": "Novo Bairro", "bairro_agrupamento": "Novo Bairro"},
  "validacao_aprovacao": {"versao_regras": "2.0.1", "ocorrencias": []},
  "versao_regras": "2.0.1",
  "evento_id": "44444444-4444-4444-8444-444444444444"
}
```

Na rejeição, `valores_aprovados={}` e `validacao_aprovacao={}`. O valor atual e a
inconsistência original são preservados. O evento registra aprovação/rejeição,
usuário da sessão e vínculos; o antes/depois fica na decisão correspondente.
Instantes usam ISO 8601 com fuso; valores aprovados de data usam `AAAA-MM-DD`.

## Paginação e filtros

`GET /api/v1/execucoes/{uuid}/pendencias/?situacao=aberta&origem=postal&campo=bairro_informado&page=1`

| Parâmetro | Valores |
|---|---|
| `situacao` | Opcional: `aberta`, `aprovada`, `rejeitada`. Sem filtro, todos os estados. |
| `origem` | Opcional: `postal`, `usuario`. |
| `campo` | Nome exato contido no array de campos; nome sem correspondência retorna lista vazia. |
| `page` | Página a partir de 1, ou `last`, pelo paginator existente. |

Filtros combinam por AND. São 25 itens fixos por página, ordenados por
`criado_em`, depois UUID, ambos crescentes. Não é uma paginação congelada: novas
pendências/decisões podem alterar a lista entre requisições. `page_size`,
parâmetros desconhecidos ou repetidos retornam 400; não permitem leitura ilimitada.
Página inexistente/inválida retorna 404. Execução própria sem pendências retorna
200 com lista vazia; execução de outro dono retorna 404.

```json
{
  "count": 0,
  "next": null,
  "previous": null,
  "results": []
}
```

Com registros, `results` contém objetos de pendência, e `next`/`previous` são
URLs paginadas ou null. `count` considera os filtros aplicados.

## Idempotência e conflitos

- Mesma evidência e mesmos valores propostos retornam a pendência existente.
  Proposta diferente para a mesma evidência retorna 409.
- Mesmo usuário, resultado e justificativa normalizada retornam a decisão
  existente, inclusive o mesmo ID/evento/instante. Não há chave de idempotência
  adicional nesta etapa. A representação da pendência pode refletir uma decisão
  posterior quando uma proposta é reenviada.
- Resultado ou justificativa diferente após decisão terminal retorna 409.
- Aprovação cujo campo/contexto geográfico mudou após outra decisão retorna
  409; o backend não aplica a proposta obsoleta. Ela ainda pode ser rejeitada.
- A concorrência continua protegida pelos locks e constraints do serviço.
- Reprocessamento cria novas evidências e pendências sem reaplicar decisões
  antigas. Selecionar a execução explícita ao carregar a fila.

O Angular deve atualizar a pendência após 409, apresentar a mensagem e evitar
reenviar automaticamente uma decisão diferente. Não recalcular validade ou
inventar valores no TypeScript.

## Erros

| Status | Situação |
|---|---|
| 400 | Estrutura/tipos inválidos, campos extras, filtros inválidos, regra técnica, ausência incompatível ou snapshot não concluído. |
| 403 | Sem sessão válida; falha CSRF/origem; autorização recusada pelo serviço. |
| 404 | Identificador inválido/inexistente, recurso fora do proprietário ou página inexistente. |
| 405 | Método não permitido. |
| 409 | Proposta/decisão conflitante ou contexto desatualizado. |
| 415 | Conteúdo do comando diferente de JSON. |
| 503 | Falha de banco sanitizada. |
| 500 | Falha inesperada sanitizada, sem detalhe interno. |

Erros de campos seguem DRF; erros de domínio ficam em `non_field_errors`:

```json
{"justificativa": ["Este campo é obrigatório."]}
```

```json
{"non_field_errors": ["A proposta contém valor tecnicamente inválido."]}
```

Conflito tem código estável; a mensagem explica o caso:

```json
{"detail": "A pendência já possui uma decisão diferente.", "code": "conflito_revisao"}
```

Outros erros usam `{"detail":"..."}`. Não depender da tradução literal das
mensagens DRF para lógica do cliente. Consultas de objeto são feitas antes de
validar o payload; em POSTs, autenticação/CSRF precedem ambas.

## Implementação e testes

Arquivos: `apps/api/views/revisao.py`, `serializers/revisao.py`, `parsers.py`,
`permissions.py`, `urls.py` e `tests/test_review_api.py`. Não há migration nova
nesta etapa nem mudança em models, serviços ETL, normalização ou frontend.

Os testes verificam listagem/detalhe, filtros/paginação, delegação dos serviços,
propostas, decisões, auditoria, preservação, payloads estritos, sessão/login/logout,
CSRF/origem, propriedade inclusive staff/auditor, IDs, conflitos, contexto obsoleto,
rollback, concorrência HTTP e sanitização de falhas.

Verificações executadas em 16/11/2026:

| Verificação | Resultado |
|---|---|
| Primeira rodada REST focada | 69 testes passaram em 32,04 s. |
| Suíte completa final | **786 testes passaram em 164,75 s**, incluindo 71 novos casos REST. |
| `manage.py check` | Sem problemas. |
| `manage.py makemigrations --check --dry-run` | Nenhuma alteração detectada; nenhuma migration criada na Etapa 5A.2. |
| Ruff em `apps`, `config`, `tests` e `manage.py` | Sem problemas. |
| Formatação dos seis arquivos Python novos/alterados desta etapa | Verificada. |
| `git diff --check` | Sem erros de whitespace. |
| Exemplos do contrato | Nove blocos JSON parseados com sucesso. |

Ambiente: Python 3.12.16, Django 5.2.18, DRF 3.18.3 e PostgreSQL 16.15. Foi
inicializado um cluster novo com os binários já disponíveis, sem instalar
dependências: `.tools/stage5a2-validation/pgdata`, somente em
`127.0.0.1:55452`, base/usuário sintéticos `primora_stage5a2`. O pytest criou e
removeu sua base separada de testes nesse servidor. As conexões de concorrência
usaram esse PostgreSQL, e os provedores postais foram simulados.

Variáveis de conexão e chave sintética foram sobrescritas apenas no processo;
`.env`, banco de desenvolvimento e originais reais não foram alterados. Os
temporários ficaram em `.tools/stage5a2-validation/pytest-full`. Foi usada
execução com acesso adequado às pastas temporárias e ao servidor isolado. O
PostgreSQL isolado foi encerrado ao final, sem excluir arquivos ou históricos.

O trabalho local da Etapa 5A.1, incluindo sua migration `0006`, foi preservado.
Não houve commit, push, merge ou criação de branch. Os contratos HTTP da Etapa
4B e toda a suíte anterior continuam passando.

## Limitações e próximos passos para a integração

- Não há endpoint geral de registros/validações: a descoberta de validações sem
  pendência para propostas manuais ainda depende de contrato futuro. O ID da
  evidência de uma pendência aparece em `validacao_origem.id`.
- Upload, confirmação, tratamento e reprocessamento continuam sem comandos REST.
- Não há reconsideração, edição de proposta ou reabertura de decisão terminal.
- A decisão aprovada não sobrescreve `ClienteTratado` nem publica Gold. Validações
  e métricas do snapshot original continuam históricas; uma aprovação de bairro
  não torna válido outro campo tecnicamente inválido.
- Gold, exportação, tela Angular e autenticação JSON estão fora desta entrega.
- Alinhar com Valter os cookies/proxy, nomes dos campos, IDs, tratamento de 409 e
  o futuro endpoint de descoberta de registros/validações. Nenhum arquivo em
  `frontend/` foi alterado.

## Atualizacao do contrato — propostas de correcoes existentes

O payload e os endpoints permanecem os mesmos. Alem dos oito codigos de ausencia
descritos acima, `POST /api/v1/validacoes/{id}/propostas/` admite somente estas
combinacoes: `cnpj` (`CNPJ_ESTRUTURA_INVALIDA`, `CNPJ_EXCEDE_LIMITE`,
`CNPJ_SEQUENCIA_REPETIDA`, `CNPJ_VERIFICADOR_INVALIDO`), `telefone`
(`TELEFONE_FORMATO_INVALIDO`, `TELEFONE_DDD_OU_TAMANHO`, `TELEFONE_INVALIDO`),
`email` (`EMAIL_SINTAXE_INVALIDA`), `cep` (`CEP_FORMATO_INVALIDO`), `uf`
(`UF_INVALIDA`) e `data_cadastro` (`DATA_INVALIDA`, `DATA_AMBIGUA`,
`DATA_FORMATO_NAO_SUPORTADO`). O servidor valida o codigo, campo, evidencia,
snapshot e valor pela normalizacao existente. `DATA_AMBIGUA` aceita somente um
valor explicito que passe pelo parser sem inferir formato.

`CEP_ZERADO`, duplicidades, `TIPO_INVALIDO`,
`BAIRRO_CONTEXTO_NAO_CONFIRMADO` e validacoes informativas/postais nao podem ser
propostas pelo endpoint manual. Validacao tecnica nao confirma verdade
cadastral. Autor e instante ficam persistidos na pendencia. A criacao de
proposta nao produz evento em `EventoAuditoria`; aprovacao/rejeicao continuam
produzindo os eventos publicos existentes, sem expor valores cadastrais.
