# Backend 05 — Fechamento funcional para integração Angular

## Escopo e base

Branch `dev/backend-rodrigo`, HEAD de origem
`3a2e7e0558c49ec6e97b5d1973813f1854aed3c6`. A entrega fecha somente a retomada
REST da importação e a comprovação HTTP do fluxo local. Não altera Angular,
modelos, migrations, serviços ETL, autenticação ou contratos de exportação.

Referências para os contratos completos:

- [Importação](contrato-importacao-arquivos.md) e [leituras REST](etapa-4b-api-rest.md).
- [Backend 01 — processamento/resultados](backend-01-processamento-resultados.md).
- [Revisão REST](etapa-5a2-api-revisao.md).
- [Backend 02 — auditoria](backend-02-auditoria-rest.md).
- [Backend 03 — sessão/CSRF](backend-03-autenticacao.md).
- [Backend 04 — Gold/exportações](backend-04-gold-exportacoes.md).

## Detalhe recuperável por UUID

`GET /api/v1/importacoes/{uuid}/` preserva todos os campos anteriores e acrescenta
somente `abas`, `aba_selecionada` e `mensagem_validacao`. A listagem
`GET /api/v1/importacoes/` mantém exatamente seu resumo anterior.

Exemplo sintético de resposta pendente, sem fallback de dados na implementação:

```json
{
  "id": "11111111-1111-4111-8111-111111111111",
  "nome_original": "retomada-sintetica.xlsx",
  "formato": "xlsx",
  "status_validacao": "pendente",
  "enviado_em": "2026-11-24T12:00:00-03:00",
  "responsavel": {"id": 1, "nome_exibicao": "importador"},
  "total_linhas": 0,
  "abas": ["Primeira", "Escolhida"],
  "aba_selecionada": "",
  "mensagem_validacao": "A planilha possui várias abas. Selecione a aba que deseja importar."
}
```

O usuário autenticado consulta somente seus arquivos. Anônimo recebe 403; UUID
inválido, inexistente ou de outro proprietário recebe 404. GET não pré-valida,
não confirma, não modifica o arquivo e não registra evento ETL.

Nomes de abas vêm do JSON persistido: somente strings não vazias de até 255
caracteres, sem controles e sem caracteres incompatíveis com nomes de aba
(`[]:*?/` e barra invertida). Estruturas JSON livres não são publicadas.
`aba_selecionada` só é exibida quando pertence à lista pública; nos demais casos,
retorna string vazia. O teto acompanha o campo aba já aceito pela API; não introduz
um teto de 31 caracteres sobre nomes que o leitor XLSX existente aceita.

A mensagem é uma projeção pública do **estado persistido**, não a reprodução
literal de `mensagem_validacao` arbitrária no banco. Assim, erros técnicos e
mensagens históricas privadas não passam a ser expostos pelo novo GET. Os textos
originais permanecem intactos. Para estados antigos desconhecidos, a mensagem é
null, sem inventar um estado substituto.

| Estado real | Mensagem pública do detalhe | Próxima ação |
| --- | --- | --- |
| pendente | A planilha possui várias abas. Selecione a aba que deseja importar. | Selecionar aba e pré-validar |
| valido | As 11 colunas obrigatórias foram identificadas. Confira o resumo e confirme a importação dos dados brutos. | Confirmar |
| invalido | Pré-validação recusada. Revise o arquivo e envie novamente. | Corrigir e reenviar; seleção de outra aba também pode ser pré-validada |
| importado | Importação concluída. O original e os registros brutos foram preservados, sem limpeza ou enriquecimento. | Processar ou consultar execuções |

Os identificadores dos estados são `valido` e `importado`; não existem os estados
`validado` ou `confirmado`. Esta projeção não modifica os retornos existentes do
upload/seleção de aba. A razão estrutural específica já retornada por esses comandos
não é prometida pelo GET de retomada.

## Matriz de consumo

Prefixo `/api/v1/`. Todas as respostas são JSON, exceto download indicado e 204.
Rotas operacionais exigem sessão e proprietário. Auditoria respeita também
`etl.view_all_audit`, sem conceder essa permissão automaticamente. GET não exige
header CSRF; todo POST abaixo exige token, inclusive login/logout anônimos.

| Endpoint | Método | Entrada obrigatória | IDs retornados | Estado/ação seguinte | HTTP importantes | CSRF | Resposta/observação |
| --- | --- | --- | --- | --- | --- | --- | --- |
| auth/csrf/ | GET | Nenhuma | — | Login | 200 | Não | Token e cookie |
| auth/login/ | POST | username, password JSON | usuario.id | Sessão iniciada | 200,400,403,429 | Sim | Usuário público e token renovado |
| auth/me/ | GET | Sessão | usuario.id | Restaurar identidade da tela | 200,403 | Não | Sem dados administrativos privados |
| importacoes/upload/ | POST | arquivo multipart; delimitador/aba opcionais | id do arquivo | Ler status_validacao | 201,400,403,413,503 | Sim | 201 não significa arquivo válido |
| importacoes/ | GET | Sessão; page opcional | id por arquivo | Escolher arquivo | 200,403,404 | Não | Resumo paginado, 25 itens |
| importacoes/{a}/ | GET | UUID a | id | Recuperar estado real | 200,403,404 | Não | Detalhe com os três campos novos |
| importacoes/{a}/prevalidar/ | POST | aba | id do arquivo | Conferir estado retornado | 200,400,403,404 | Sim | 200 não garante status valido |
| importacoes/{a}/confirmar/ | POST | UUID a; corpo vazio permitido | arquivo_id, execucao_id | Snapshot de importação | 200,400,403,404,409,503 | Sim | Confirmação idempotente |
| importacoes/{a}/previa/ | GET | UUID a | arquivo_id | Exibir registros brutos | 200,403,404 | Não | Até 20; vazio antes de confirmar |
| importacoes/{a}/processar/ | POST | JSON; {} inicial; retry exige reprocessar=true e execucao_anterior_id | id do tratamento, arquivo_id, execucao_origem_id | Resultados | 200,202,400,403,404,409,500,503 | Sim | Síncrono; 202 para execução em andamento |
| execucoes/ | GET | Sessão; page opcional | id e arquivo.id | Selecionar execução | 200,403,404 | Não | Sem filtro por arquivo prometido |
| execucoes/{e}/ | GET | UUID e | id, arquivo.id | Resumo/histórico | 200,403,404 | Não | Autoria baseada em evidências |
| execucoes/{e}/resultados/ | GET | UUID e; page opcional | IDs brutos, tratados, validações | Identificar evidência elegível | 200,400,403,404 | Não | Snapshot persistido e resumo da execução |
| validacoes/{v}/propostas/ | POST | valores_propostos | id da pendência, execucao_id, validacao_origem.id | Decisão | 200,400,403,404,409 | Sim | v é inteiro positivo, não UUID |
| execucoes/{e}/pendencias/ | GET | UUID e; filtros opcionais | id das pendências | Escolher pendência | 200,400,403,404 | Não | Paginado; pode estar vazio antes da proposta |
| pendencias/{p}/ | GET | UUID p | id e decisao.id quando houver | Exibir proposta/decisão | 200,403,404 | Não | Contexto público do proprietário |
| pendencias/{p}/decisoes/ | POST | resultado aprovada/rejeitada, justificativa | id da decisão, pendencia_id, evento_id | Reconsultar Gold | 200,400,403,404,409 | Sim | Não envia autor ou valores aprovados |
| execucoes/{e}/gold/ | GET | UUID e; filtros opcionais | execucao_id, arquivo_id; sha256_gold | Exportar | 200,400,403,404,409 | Não | Página de valores efetivos e métricas globais |
| execucoes/{e}/exportacoes/ | POST | formato csv/xlsx/json, sha256_gold, somente_elegiveis booleano | X-Exportacao-Id | Salvar download | 200,400,403,404,406,409,415,500,503 | Sim | Bytes + Content-Disposition; Accept */* |
| auditoria/eventos/ | GET | Sessão; filtros opcionais | id, arquivo_id, execucao_id | Rastrear operações | 200,400,403,404 | Não | Sem metadados livres |
| auditoria/eventos/{ev}/ | GET | UUID ev | id, evento_origem_id autorizado | Detalhar referência | 200,400,403,404 | Não | Sem inferir autoria histórica |
| auditoria/execucoes/ | GET | Sessão; filtros opcionais | id, arquivo.id | Histórico autorizado | 200,400,403,404 | Não | Permissão global só amplia auditoria |
| auth/logout/ | POST | CSRF | — | Sessão invalidada | 204,403 | Sim | Sem corpo; cookie antigo não autentica |
| health/ | GET | Nenhuma | — | Liveness | 200 | Não | Público; não certifica banco/storage |

### Identificadores e exemplo de transição

Upload retorna `id=A`. Confirmar A retorna `arquivo_id=A, execucao_id=I`, sendo I
uma execução de importação. Processar A retorna `id=T, arquivo_id=A,
execucao_origem_id=I`, sendo T um tratamento distinto. Consultar resultados T
retorna um registro bruto R, seu tratado C e validações de ID inteiro V. Propor em V
retorna pendência P com vínculos T/C/R/V. Decidir P retorna decisão D e evento EV.
Gold e exportação usam T, não A nem I. Os recibos dos três formatos geram seus
próprios IDs de evento. O teste verifica esses vínculos reais de ponta a ponta.

A aprovação não sobrescreve bruto nem tratado: o snapshot continua igual e a Gold
reflete o valor aprovado. A API de propostas aceita ausências reconhecidas pelo
contrato de revisão (por exemplo CNPJ_AUSENTE), não correção arbitrária de todo
erro cadastral. Pendências postais existentes podem ser decididas, mas esta rodada
não habilita geração de enriquecimento postal por REST.

## Sessão, CSRF e download no Angular

1. Obter auth/csrf/, enviando cookies quando necessário.
2. Fazer login JSON com X-CSRFToken. Usar o token renovado da resposta/cookie;
   o token anterior ao login passa a ser recusado.
3. Consultar auth/me/ e os recursos. Não depender de navigation.state para retomar
   um arquivo: consultar seu UUID novamente ao abrir/recarregar a tela.
4. Em origem distinta usar withCredentials=true em toda a cadeia. A configuração
   Angular de XSRF para URLs relativas não substitui o envio explícito do token
   quando a chamada usa outra origem. Não guardar a senha para retomar sessão.
5. Para download, enviar JSON com Accept */*, observar a resposta como Blob,
   conferir Content-Disposition e tratar JSON de erro recebido como Blob.
6. Em 409 de hash, reconsultar Gold e confirmar a nova seleção. Conflito de decisão
   exige recarregar a pendência; reprocessamento exige a referência da rodada correta.
7. Logout é POST com CSRF; limpar o estado do cliente ao receber 204.

`sha256_gold` identifica o recorte Gold de origem. `X-Conteudo-SHA256` identifica
os bytes finais do formato. Filtros cliente/elegivel/page do GET não restringem o
download: somente_elegiveis seleciona a execução inteira. O recibo prova geração
concluída, não entrega confirmada ao navegador.

## Execução local

Backend, com ambiente local configurado para seu PostgreSQL de desenvolvimento e
DJANGO_SECRET_KEY próprios (não reutilizar credenciais sintéticas de testes):

```powershell
$env:DJANGO_DEBUG = "True" # somente desenvolvimento HTTP local
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Em outro terminal, a partir de frontend, ativar explicitamente o proxy já existente:

```powershell
npm start -- --proxy-config proxy.conf.json
```

Usar o mesmo hostname durante login e navegação, por exemplo localhost:4200.
Para HTTP local, configurar o modo de desenvolvimento e as origens de acordo com
[Backend 03](backend-03-autenticacao.md). A alternativa cross-origin exige allowlists
CORS/CSRF, cookies coerentes e withCredentials. Não usar wildcard com credenciais
nem desativar CSRF. HTTPS e cookies Secure devem permanecer na implantação pública.

O Angular deste worktree ainda usa autenticação HTML e telas demonstrativas além
do upload. Estes comandos não conectam automaticamente as telas às APIs REST.
Nenhum código Angular foi modificado, nem foi executado navegador real nesta etapa.

## Testes e limites da comprovação

Os novos testes usam Django Client com enforce_csrf_checks=True e PostgreSQL
isolado. O login passa por auth/csrf/ e auth/login/ com credenciais sintéticas
válidas, sem force_login/force_authenticate. O cache do throttle é isolado por caso;
não há limpeza indiscriminada de cache compartilhado.

A retomada cobre CSV e XLSX em estados reais, incluindo múltiplas abas, seleção,
confirmação após recuperar por UUID, proprietário, anônimo, UUIDs inválidos,
mensagens legadas técnicas e JSON inesperado. GET é executado sob bloqueio de SQL
de escrita e comparado com os registros persistidos.

O fluxo HTTP completo roda para CSV e XLSX: login, me, upload, seleção quando
necessária, confirmação, processamento local, resultados, proposta sobre ausência
real, decisão, Gold, três downloads, auditoria e logout. Compara hashes, conteúdo,
recibos e relações de IDs; comprova snapshots preservados e rejeição do hash anterior
à decisão. Cookies antigos são reapresentados após logout e recebem 403.
Não há mocks dos serviços centrais nem dados de domínio fabricados no lugar do ETL.
O teste Client não comprova políticas de cookies/CORS do navegador real.

Para reproduzir, configurar POSTGRES_* para banco **exclusivo de testes**, sem
apontar para bancos/volumes anteriores:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_import_resume_api.py tests/test_rest_workflow.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

## Pendências de integração e de produção

Restam ligar o Angular real aos contratos, aplicar o adaptador de erros, testar
proxy/cookies/CSRF em navegador e baixar Blob com 409 corretamente. O download
original segue pela rota Django autenticada existente, sem novo REST duplicado.
CEP externo por REST e Google Login permanecem fora desta entrega.

Não houve otimização de Gold integral ou exportação em memória. Os limites de
arquivo não são um teto de memória do worker. Capacidade com grandes volumes e
exportações simultâneas ainda exige benchmark representativo, RSS e controle de
carga. A proteção distribuída contra brute force, cache compartilhado, proxy
confiável, TLS e observabilidade continuam requisitos para implantação pública.
Esta entrega comprova o fluxo funcional de backend, não prontidão para produção.


## Resultado da validação — 24/11/2026

| Verificação executada | Resultado |
| --- | --- |
| Retomada REST, estados e segurança | 17 casos aprovados |
| Fluxo HTTP completo CSV e XLSX | 2 casos aprovados |
| Execução específica dos 19 novos casos | 19 aprovados em 24,72 s |
| Regressões REST completas, incluindo os novos casos | 546 aprovados em 357,05 s |
| Suíte completa PostgreSQL | 1.321 aprovados em 533,64 s |
| Django check | Sem problemas |
| Migrations --check --dry-run | Nenhuma alteração detectada |
| Ruff e formatação dos seis arquivos da entrega | Aprovados |
| git diff --check | Aprovado |

As contagens se sobrepõem: a suíte completa inclui as outras execuções. O teste de
contrato anterior em tests/test_api.py foi atualizado para exigir os três campos
novos no detalhe e continuar exigindo a listagem anterior, incluindo as verificações
de confidencialidade já existentes. Nenhum teste anterior foi removido.

Foi utilizado exclusivamente o PostgreSQL 17 do container temporário
primora-b05-fechamento-20261124, porta 55441, configurado com tmpfs no diretório de
dados, sem volumes persistentes. Os bancos b05_fechamento, b05_rest e b05_full e
seus bancos de teste são exclusivos desta tarefa. O container é removido ao final;
nenhum banco/volume anterior é alterado. Os testes usam somente dados sintéticos.

A varredura global de estilo ainda aponta as pendências anteriores: I001 em
apps/api/views/importacao_commands.py; formatação nesse arquivo, em
tests/test_api_import_commands.py e no bloco Python de docs/etapa-5c-exportacao-gold.md.
Esses arquivos permaneceram sem alterações. Os checks da entrega estão aprovados.
Não houve regressão detectada na execução final.

Arquivos modificados: apps/api/serializers/importacoes.py,
apps/api/views/importacoes.py e tests/test_api.py. Arquivos novos:
tests/test_import_resume_api.py, tests/test_rest_workflow.py e esta documentação.
A implementação funcional do backend local está pronta para revisão de entrega;
integração Angular em navegador e homologação de produção continuam pendentes.
Não foram criados commits nem executados push, merge ou rebase.
