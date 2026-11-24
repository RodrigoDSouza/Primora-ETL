# Backend 04 — Gold e exportações REST

## Estado inicial e matriz de funcionalidades

Branch `dev/backend-rodrigo`, HEAD inicial `ef915b6247a4119065dfbc398a7130af32818f89`. Working tree inicialmente limpo. `git ls-remote` confirmou o mesmo SHA: Backend 03 já commitado/publicado, sem alterações misturadas nesta entrega.

Matriz do diagnóstico **antes** do Backend 04:

| Funcionalidade | Estado encontrado | Evidência |
| --- | --- | --- |
| Upload, pré-validação, escolha de aba, confirmação e prévia | 1 — Serviço e REST disponíveis | services/imports.py; `/api/v1/importacoes/` e comandos upload/prevalidar/confirmar/previa |
| Processamento e resultados persistidos | 1 — Serviço e REST disponíveis | services/processing.py; POST importacoes/{uuid}/processar e GET execucoes/{uuid}/resultados |
| Revisão manual: pendências, propostas e decisões | 1 — Serviço e REST disponíveis | services/review.py; rotas pendencias, validacoes e execucoes/{uuid}/pendencias |
| Auditoria autenticada | 1 — Serviço e REST disponíveis | audit_history.py e `/api/v1/auditoria/` |
| Autenticação por sessão/CSRF | 1 — Implementada e REST disponível | `/api/v1/auth/`; login HTML nativo preservado |
| Gold lógica consolidada e reproduzível | 2 — Serviço existente, REST ausente | services/gold.py, project_gold |
| Exportações CSV, XLSX e JSON com auditoria durável | 2 — Serviço existente, REST ausente | services/exports.py, export_gold |
| Download do original privado | 2 — View HTML existente, REST específico ausente | `/importacoes/{uuid}/original/`; fora do escopo desta entrega |
| Google Login e perfis estruturados administrador/analista/visualizador | 3 — Não implementados | Preparação documentada no Backend 03; fora do escopo Gold |

Gold e exportações passam ao estado 1 nesta entrega. Não foi criada Gold materializada: o serviço existente projeta o snapshot tratado, aplica decisões válidas persistidas e reavalia as regras sobre o lote completo. Não há recálculo ETL, chamada postal externa, decisão automática ou registro fictício introduzido pelos adaptadores REST.

## Endpoints implementados

| Método | Endpoint | Resultado |
| --- | --- | --- |
| GET | `/api/v1/execucoes/{uuid}/gold/` | Projeção pública paginada, indicadores e hash |
| POST | `/api/v1/execucoes/{uuid}/exportacoes/` | Download binário CSV/XLSX/JSON após auditoria durável |

HEAD/OPTIONS seguem os métodos permitidos do DRF. Gold não aceita POST; exportação não aceita GET/HEAD. Erros de autenticação/CSRF podem preceder 405. Não foi duplicado o endpoint de resultados: ele continua apresentando snapshots/evidências, enquanto Gold apresenta os valores efetivos consolidados e sua elegibilidade.

Autenticação: sessão Django existente. POST exige CSRF válido para a sessão autenticada. Escopo: proprietário do arquivo da execução, com `IsResourceOwner` e queryset limitado ao dono. Staff, superusuário e `etl.view_all_audit` não ampliam Gold/exportações. Sem sessão: 403 JSON; UUID malformado, inexistente ou fora do proprietário: 404, sem revelar a existência do recurso.

As respostas são privadas e não armazenáveis (`Cache-Control: private, no-store`). Não há URL pública de artefato. Os arquivos originais permanecem privados e intactos.

## GET Gold: filtros, paginação e contrato

Filtros opcionais, sempre validados antes de calcular a projeção:

| Parâmetro | Regra |
| --- | --- |
| `cliente` | ID exato, máximo 255 caracteres; zeros e espaços preservados |
| `elegivel` | Literal `true` ou `false`, em minúsculas |
| `page` | Dígitos ASCII, valor positivo, máximo dez caracteres; padrão 1 |

Filtros desconhecidos, repetidos, vazios ou inválidos retornam 400. `page=0`, `-1`, `abc`, `1.0` e `last` são inválidos. Uma página inteira positiva inexistente retorna 404. Não existem page_size, limit, ordering ou busca parcial.

Página fixa de 25 itens, na ordem definida pelo serviço: numero_linha e PK do cliente. A projeção é recalculada sobre **todo** o lote antes dos filtros/paginação; duplicidades e elegibilidade não são avaliadas apenas na página. `count` descreve o recorte filtrado, mas `indicadores` e `sha256_gold` descrevem a projeção integral da execução.

Exemplo ilustrativo de estrutura, com identificadores e dados sintéticos, sem simulação de dados na API:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "cliente_id": 1,
      "numero_linha": 1,
      "valores_efetivos": {
        "id_cliente": "00017",
        "razao_social": "Empresa Sintética Ltda.",
        "cnpj": "12ABC34501DE35",
        "telefone": "+5511912345678",
        "email": "contato@example.com",
        "bairro_informado": "Sé",
        "cep": "01001000",
        "cidade": "São Paulo",
        "uf": "SP",
        "data_cadastro": "2026-02-01",
        "vendedor_responsavel": "Pessoa de Teste",
        "bairro_agrupamento": "Sé"
      },
      "status_cnpj": "valido",
      "status_cep": "formato_valido_nao_consultado",
      "elegivel": true,
      "motivos_nao_elegibilidade": []
    }
  ],
  "execucao_id": "70000000-0000-4000-8000-000000000001",
  "arquivo_id": "70000000-0000-4000-8000-000000000002",
  "versao_politica": "gold.1",
  "sha256_gold": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "indicadores": {
    "total_registros": 1,
    "elegiveis": 1,
    "nao_elegiveis": 0,
    "registros_com_erros": 0,
    "registros_com_alertas": 0,
    "pendencias_abertas": 0,
    "decisoes_consideradas": 0,
    "decisoes_aprovadas_aplicadas": 0,
    "decisoes_rejeitadas": 0,
    "decisoes_inaplicaveis": 0
  }
}
```

Os valores cadastrais são strings ou null; data usa ISO YYYY-MM-DD. Eles são o conteúdo de negócio autorizado para o dono, não dados anonimizados. Não são publicados valores originais/snapshot duplicados, justificativas de revisão, mensagens dinâmicas históricas, payloads postais, metadados livres, métricas arbitrárias, erros técnicos ou a referência interna de reprodução.

Motivos têm somente `{campo, codigo}`. Campos fora do contrato público viram null; códigos históricos fora da lista conhecida viram `REGRA_NAO_PUBLICADA`, mantendo a elegibilidade calculada pelo serviço. Exemplo conhecido: `{"campo":"cnpj","codigo":"CNPJ_SEQUENCIA_REPETIDA"}`. A API não apaga nem corrige a evidência histórica para produzir essa apresentação. Indicadores são dez contadores explícitos, sem mapa de chaves históricas livres.

GET não grava dados ou eventos. O serviço usa transação e SELECT FOR UPDATE na captura, coordenando revisões concorrentes; os locks não são atualizações de registros. É preciso considerar possível espera por revisão em andamento. Navegar entre páginas não constitui snapshot entre requisições: comparar sha256_gold e reiniciar a navegação quando mudar.

## POST de exportação e consistência

Content-Type: application/json; para download, usar Accept: */*. O formato do arquivo é escolhido pelo corpo, enquanto erros continuam sendo JSON. Corpo obrigatório, sem campos adicionais nem query string:

```json
{
  "formato": "csv",
  "sha256_gold": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "somente_elegiveis": true
}
```

`formato` admite somente csv, xlsx ou json em minúsculas. `sha256_gold` exige 64 dígitos hexadecimais minúsculos. `somente_elegiveis` exige booleano JSON real; strings e inteiros não são aceitos. JSON com chaves duplicadas/valores não finitos é recusado pelo parser compartilhado.

O hash deve vir do GET Gold dessa execução. O adaptador obtém a projeção atual, compara o hash e fornece sua referência exata ao exportador existente. Se revisões/evidências mudaram entre consulta e pedido, retorna 409 `referencia_desatualizada`, sem gerar arquivo ou evento. O usuário deve consultar novamente e confirmar a nova projeção. Uma revisão concorrente posterior à captura não é aplicada silenciosamente: o exportador reproduz a referência capturada ou a recusa.

A referência interna, listas de evidências e versões de dependências não são exigidas nem publicadas pelo GET REST. O serviço continua suportando reprodução de referências históricas por seu contrato Python; esta API aceita apenas um hash que corresponda à projeção atual no momento da captura. Exportar uma referência histórica antiga após nova revisão não faz parte deste endpoint.

**Os filtros cliente/elegivel do GET não selecionam o conteúdo do download.** A exportação considera toda a execução; sua única seleção é somente_elegiveis. O frontend deve mostrar explicitamente se exportará todos os registros ou apenas os elegíveis, com a quantidade excluída. Não presumir que a página visível corresponde ao arquivo completo.

O serviço retorna bytes somente após commit do evento exportacao_gerada. A view é marcada como não atômica no nível de requisição para continuar compatível com ATOMIC_REQUESTS=True; a transação durável de auditoria permanece sob responsabilidade do serviço. Se geração ou auditoria falhar, não há download parcial nem falso recibo. Isso não garante que o navegador concluirá a transferência: o evento comprova geração, não recebimento pelo cliente.

Resposta 200: attachment com Content-Type apropriado, Content-Length e nome gerado pelo serviço, sem incorporar nome/caminho do original:

```text
Content-Disposition: attachment; filename="primora-gold-<uuid>-<hash12>-elegiveis.csv"
X-Exportacao-Id: <uuid-do-evento>
X-Conteudo-SHA256: <hash-dos-bytes>
X-Gold-SHA256: <hash-da-projecao>
X-Registros-Exportados: 1
X-Registros-Excluidos: 0
```

Os seis headers de download acima, incluindo Content-Disposition, são expostos via CORS somente às origens já autorizadas pelo Backend 03. Não são expostos Set-Cookie nem dados privados de sessão. Permanecem as mesmas allowlists, CSRF e credenciais. Content-Security-Policy: sandbox e X-Content-Type-Options: nosniff complementam o attachment.

Cada pedido bem-sucedido produz seu próprio evento. Repetições com mesma referência, formato e seleção têm conteúdo determinístico, mas não um único recibo idempotente.

## Formatos, integridade e limites preservados

| Formato | MIME | Conteúdo |
| --- | --- | --- |
| CSV | text/csv; charset=utf-8 | UTF-8 com BOM, `;`, CRLF, data DD/MM/AAAA, null como `\N` |
| XLSX | application/vnd.openxmlformats-officedocument.spreadsheetml.sheet | Aba Dados Gold, identificadores textuais, datas tipadas, strings sem fórmulas |
| JSON | application/json; charset=utf-8 | Descritor técnico canônico existente e array registros; datas ISO, null/booleanos preservados |

As 16 colunas de exportação são: execucao_id, numero_linha, id_cliente, razao_social, cnpj, telefone, email, bairro_informado, cep, cidade, uf, data_cadastro, vendedor_responsavel, bairro_agrupamento, elegivel e motivos_nao_elegibilidade. Motivos nos três formatos usam a mesma política pública do GET: campo desconhecido vira null e código não publicado vira REGRA_NAO_PUBLICADA. Campos autorizados (inclusive revisao) e códigos públicos continuam disponíveis. A política atua nos identificadores dos motivos; valores cadastrais legítimos não são apagados por uma regra histórica desconhecida. Mensagens, justificativas e detalhes JSON livres não são exportados. O JSON de download mantém o contrato preexistente `5c.1`, incluindo referencia_gold, versões, hashes e contagens técnicas necessárias à reprodução; ele não é o envelope paginado do GET. Não inclui credenciais ou payloads privados arbitrários.

CSV neutraliza fórmulas com apóstrofo quando o início significativo é =, +, - ou @, incluindo prefixos invisíveis; TAB/CR/LF e apóstrofo literal têm tratamento próprio. `\N` literal recebe escape de barra. Isso pode alterar a representação textual no arquivo, nunca o banco. XLSX grava strings explicitamente como texto; JSON mantém valores sem escapes de planilha. CSV pode sofrer inferência de tipos pelo aplicativo consumidor; importar identificadores como texto ou preferir XLSX para preservar zeros.

Limites aplicados pelo serviço, sem redução silenciosa/truncamento:

- Linhas da execução/projeção: mínimo entre ETL_MAX_ROWS e 50.000, inclusive ao selecionar só elegíveis.
- Células da projeção: ETL_MAX_CELLS, considerando as 16 colunas.
- Saída: ETL_MAX_EXPORT_BYTES, padrão 20 MiB, também no buffer XLSX intermediário.
- Orçamento de texto e expansão XLSX: ETL_MAX_EXPANDED_BYTES, padrão 50 MiB.
- Texto por célula: até 32.767 caracteres, com recusa de controles/Unicode não representável pelo contrato.

Zero elegíveis em uma execução válida produz arquivo vazio de registros: cabeçalhos no CSV/XLSX e registros=[] no JSON, com contagens explícitas. Execução sem snapshot completo, importação bruta, tratamento falho/versão incompatível ou lote realmente vazio não tem Gold válida e retorna 409. O fluxo de upload/pré-validação continua recusando entradas vazias conforme as regras anteriores.

Não há armazenamento permanente: bytes ficam em memória e o XLSX limpa seus intermediários temporários usando o serviço existente. Não há links públicos, cache de arquivos ou tabela nova. Modelos, migrations e dependências não foram alterados. O exportador interno recebeu o argumento opcional projection_policy, aplicado após reconstruir a referência e antes de gerar bytes ou recibo. Consumidores Python que omitem esse argumento mantêm o contrato anterior; a API o utiliza para compartilhar a política do serializer, sem listas independentes e sem alterar evidências persistidas.

## Códigos HTTP e erros

| Código | Situação |
| --- | --- |
| 200 | Gold consultada ou arquivo gerado |
| 400 | Filtros/payload inválidos, campos adicionais, duplicações ou query string na exportação |
| 403 | Sessão ausente/inativa ou CSRF recusado |
| 404 | Execução inexistente/fora do dono, UUID inválido ou página inexistente |
| 405 | Método não permitido, após autenticação/CSRF aplicáveis |
| 406 | Header Accept incompatível com a negociação DRF |
| 409 | gold_incompativel: snapshot/evidência/representação/limites incompatíveis; referencia_desatualizada: hash divergente |
| 415 | Content-Type incompatível no POST |
| 503 | Falha de banco sanitizada pelo handler REST existente |
| 500 | Falha inesperada/IO sanitizada, sem arquivo parcial |

Falhas de domínio não devolvem mensagens técnicas do serviço. Exemplo:

```json
{"erro":{"codigo":"referencia_desatualizada","mensagem":"A Gold mudou. Consulte novamente antes de exportar."}}
```

Validações de entrada seguem o serializer DRF; erros de recurso/autenticação/infraestrutura usam o handler existente. O consumidor não deve tentar interpretar como arquivo uma resposta JSON de erro, mesmo usando responseType blob.

## Consumo Angular e pendências

Usar a sessão e o bootstrap CSRF do Backend 03. Consultar `/api/v1/execucoes/<uuid>/gold/?elegivel=true&page=1`, guardar o hash global e apresentar indicadores/seleção antes de exportar. Enviar POST como JSON, com X-CSRFToken atual e, em origem distinta, withCredentials=true.

Exemplo conceitual, sem alterar Angular:

```typescript
http.post(urlExportacao, {
  formato: 'xlsx',
  sha256_gold: gold.sha256_gold,
  somente_elegiveis: true
}, { observe: 'response', responseType: 'blob', withCredentials: true,
     headers: { 'X-CSRFToken': csrfToken, 'Accept': '*/*' } });
```

Validar status, obter o nome por Content-Disposition, criar uma URL temporária do Blob, iniciar o download e revogar essa URL depois. Não usar nome/caminho do original nem registrar dados cadastrais em logs. Em 409, recarregar Gold e solicitar nova confirmação. Em erro com corpo Blob, ler o JSON de erro para apresentar mensagem pública. Comparar X-Gold-SHA256 e, quando necessário, verificar X-Conteudo-SHA256 dos bytes. Renderizar valores por interpolação textual, sem innerHTML.

Pendências para fluxo Angular completo: substituir os dados demonstrativos e ligar importação/processamento/revisão/Gold/download aos endpoints reais; configurar proxy ou CORS/withCredentials; implementar o tratamento de Blob/erros/409; executar smoke em navegador real. O download de original continua disponível pela rota autenticada existente, sem REST novo nesta entrega. CEP externo por REST exige uma decisão futura: o serviço/CLI existe, mas o comando REST atual usa processamento local. Google e perfis estruturados permanecem fora do escopo e desabilitados/não implementados.

Para produção permanecem a revisão de TLS/proxy, proteção abrangente contra brute force do Backend 03, limitação de carga e medição com lotes representativos. A paginação limita o JSON, não o custo da projeção integral: GET calcula uma projeção; POST calcula uma para comparar o hash e outra dentro do exportador para validar a referência. Os locks podem aguardar revisão. Não há benchmark de latência/memória para 50 mil linhas nesta entrega nem processamento assíncrono de exportações. Não declarar prontidão para produção com base apenas na contagem de testes.

## Validação e reprodução

Os testes novos usam PostgreSQL e os serviços reais de upload, confirmação, tratamento, revisão e exportação. Dados sintéticos existem somente nas fixtures e exemplos, nunca como fallback de uma operação real. Falhas de geração/auditoria são injetadas exclusivamente nos testes para verificar ausência de artefatos parciais/eventos falsos.

Validar com PostgreSQL exclusivo configurado por POSTGRES_* e DJANGO_SECRET_KEY:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gold_api.py tests/test_gold.py tests/test_exports.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
git diff --check
```

### Resultado inicial da entrega (antes das correções)

Validação em 24/11/2026, mantendo branch `dev/backend-rodrigo` e HEAD `ef915b6247a4119065dfbc398a7130af32818f89`:

| Verificação | Resultado |
| --- | --- |
| API nova + serviços Gold/exportação existentes | 212 aprovados em 133,65 s, incluindo os 82 casos REST novos |
| APIs dos Backends 01, 02 e 03, execução separada | 414 aprovados em 251,73 s |
| Suíte completa PostgreSQL | 1.271 aprovados em 499,24 s |
| Django check | Sem problemas |
| Verificação de migrations | Nenhuma alteração detectada |
| Ruff e formatação dos seis arquivos da entrega | Aprovados |
| `git diff --check` | Aprovado |

As contagens se sobrepõem: a suíte completa inclui as demais. Os testes verificam formatos reais, integridade de campos/hash, defesa contra fórmulas, zero elegíveis, snapshots vazios/incompatíveis, autenticação e CSRF, UUIDs, isolamento inclusive para auditor global/superusuário, filtros/paginação, revisão aprovada e hash desatualizado, erros de IO/banco/auditoria, limites e ausência de armazenamento permanente.

O GET foi executado sob bloqueio de SQL de escrita e comparado com snapshots das tabelas ETL. A auditoria da exportação foi conferida em uma segunda conexão para comprovar commit antes da resposta. A marca non_atomic_requests também foi exercitada com ATOMIC_REQUESTS=True. Nos cenários testados com 1 e 27 registros, o número de SELECTs permaneceu constante: limites de até 9 por consulta Gold e até 24 por exportação, incluindo sessão/autorização. Esses limites não são benchmark de custo ou latência.

Nenhuma regressão foi detectada. Os checks globais de estilo ainda encontram pendências anteriores em `apps/api/views/importacao_commands.py`, `tests/test_api_import_commands.py` e no bloco Python de `docs/etapa-5c-exportacao-gold.md`. Esses arquivos não foram modificados; os seis arquivos desta entrega passaram nas verificações aplicáveis.

A validação usou somente o contêiner exclusivo `primora-backend04-gold-tests-20261124`, PostgreSQL 17, porta 55439, com dados em tmpfs e sem volumes persistentes. O banco `primora_gold_b04` isolou os testes Gold e a suíte completa; `primora_gold_b04_regression`, também criado nesta tarefa, isolou as regressões das APIs anteriores. Pytest criou seus bancos de teste próprios. O contêiner é encerrado e removido após a validação; nenhum banco ou volume anterior à tarefa é apagado.

Arquivos da entrega inicial: `apps/api/urls.py`, `config/settings.py`, `apps/api/serializers/gold.py`, `apps/api/views/gold.py`, `tests/test_gold_api.py` e esta documentação. Na entrega inicial não houve alteração Angular, de modelos, migrations, dependências ou serviços de domínio. A extensão compatível do exportador está descrita abaixo. Não houve commit, push, merge ou rebase. Recomendação: revisão técnica e autorização de commit, sem declarar implantação ou prontidão para produção.


## Correções após a revisão

A API aplica `GoldReasonSerializer` tanto ao GET quanto aos motivos enviados ao
exportador CSV/XLSX/JSON. Não há substituição por busca textual: um valor cadastral
legítimo permanece intacto mesmo que coincida com o nome de uma regra não publicada.
Identificadores desconhecidos são ocultados independentemente de o outro componente
do motivo ser público. A referência JSON inclui somente IDs, versões e hashes do
contrato interno existente; não inclui nomes de campos/códigos históricos livres.

`sha256_gold` identifica a projeção Gold de origem, com suas evidências e seu recorte
histórico, e não é o hash do JSON paginado nem dos bytes públicos do arquivo. Essa
semântica permanece compatível com os consumidores existentes. O adaptador também
confere esse hash na segunda projeção, antes da geração e da auditoria. A política
pública é determinística para a versão do backend; mudanças futuras dessa política
exigem revisão de compatibilidade. `X-Conteudo-SHA256` e `sha256_conteudo` do recibo
identificam os bytes finais após a projeção pública e a proteção específica do formato.

Não existe transação abrangendo todo o HTTP. Se uma revisão for aprovada após a
comparação inicial, a exportação reproduz o recorte validado, com seu hash e suas
referências originais; não incorpora a aprovação silenciosamente. Se as evidências
do recorte mudarem ou a segunda projeção divergir, responde 409 `gold_incompativel`,
sem recibo de sucesso. Divergência detectada na comparação inicial continua sendo
409 `referencia_desatualizada`. Os testes intercalam essas alterações no ponto de
entrada do exportador, sem sleeps, utilizando os serviços e o PostgreSQL reais.

Os filtros GET continuam restritos à consulta; somente_elegiveis seleciona o download
na execução inteira. O recibo durável comprova geração concluída, não entrega ao
navegador. Solicitações repetidas podem produzir recibos distintos. Falhas de geração
não criam recibos falsos de sucesso; não há novos eventos de tentativa/falha nesta etapa.

A alteração adicional em apps/etl/services/exports.py é necessária para aplicar a
política antes da geração e da auditoria, sem reescrever os formatos na API nem
alterar arquivos depois que seu hash/recibo já foram persistidos. O parâmetro opcional
projection_policy é uma função confiável da fronteira de saída, nunca entrada HTTP;
sem ele, o serviço conserva o contrato interno original. A ordenação de motivos
passa a aceitar campo null, conforme a política pública já existente.

### Ensaio controlado de capacidade após as correções

Em 24/11/2026 foram criados 1.000 registros sintéticos pelo pipeline real em um
PostgreSQL 17 exclusivo dos testes, sem CEP de rede. A preparação/importação não
entra nos tempos abaixo. Foram exercitados GET paginado e os três downloads da
execução inteira (`somente_elegiveis=false`). Todos retornaram 200.

| Operação | Tempo instrumentado | Pico de alocações Python por operação | Bytes da resposta |
| --- | --- | --- | --- |
| GET Gold | 6,708 s | 39,410 MiB | 13.640 |
| CSV | 12,162 s | 38,104 MiB | 233.086 |
| XLSX | 13,876 s | 38,100 MiB | 63.573 |
| JSON | 12,815 s | 38,098 MiB | 470.688 |

Medição via perf_counter e tracemalloc, com coleta de lixo antes de cada operação.
O pico é das alocações Python rastreadas durante cada chamada, não RSS do processo,
nem memória total do PostgreSQL ou de bibliotecas nativas. A instrumentação afeta
os tempos; o host também executava a suíte em outro banco do container. Trata-se
de um ensaio indicativo, sem percentis, concorrência de downloads ou extrapolação
para 50.000 linhas. O teste temporário de capacidade passou em 52,68 s e não integra
a contagem da suíte do repositório.

O resultado confirma que uma página pequena não torna barata a projeção inteira.
Os limites de arquivo não representam um teto de memória do worker. XLSX ainda usa
XML temporário, buffers ZIP e leitura de entradas descompactadas; a política pública
acrescenta uma lista de projeções dos registros. Permanecem necessários benchmark
com lotes próximos dos limites, medição de RSS e teste de carga simultânea antes
de dimensionar workers ou aprovar produção. Não foram criados cache/filas nem
alterados os limites globais.


### Validação final após as correções

| Verificação | Resultado |
| --- | --- |
| Gold/exportações, execução principal | 240 aprovados em 152,50 s |
| Preservação de valor cadastral coincidente com código histórico, três formatos | 3 aprovados em 6,23 s |
| Total específico Gold/exportações | 243 casos distintos, incluindo 113 REST e 130 dos serviços existentes |
| Suíte completa PostgreSQL, incluindo APIs dos Backends 01, 02 e 03 | 1.302 aprovados em 533,81 s |
| Ensaio temporário de capacidade, separado da suíte | 1 aprovado em 52,68 s |
| Django check | Sem problemas |
| Migrations --check --dry-run | Nenhuma alteração detectada |
| Ruff e formatação dos sete arquivos da entrega | Aprovados |
| git diff --check | Aprovado |

As contagens se sobrepõem; não devem ser somadas à suíte completa. A rodada
específica principal precedeu a inclusão dos três casos adicionais de preservação
do valor cadastral; estes foram executados separadamente e depois incluídos na
suíte completa. Nenhum teste anterior foi removido ou enfraquecido.

A confidencialidade foi verificada em CSV bruto, em todas as entradas ZIP do XLSX
e no JSON completo, além da leitura estruturada dos registros. Os cenários cobrem
identificadores desconhecidos, combinações entre campo conhecido/desconhecido e
código público/não publicado, mensagens e metadados privados, preservação dos
valores e dos registros históricos. As células com =, +, -, @, prefixos de controle
e conteúdo semelhante a DDE foram verificadas individualmente: CSV com escape
reversível e XLSX com tipo textual explícito.

A intercalação determinística entre a validação inicial do hash e a projeção do
exportador passou nos três formatos: nova decisão reproduz o recorte original;
evidências de base alteradas retornam 409 sem recibo. Um teste adicional injeta
hash divergente na segunda projeção e comprova recusa antes da geração/auditoria.
Esse último é um teste defensivo com injeção; não representa uma corrida real
reproduzida. A intercalação persistida usa PostgreSQL e serviços reais, sem sleeps;
não substitui ensaio de carga com requisições simultâneas.

Foi utilizado somente o container temporário primora-b04-correcoes-20261124,
PostgreSQL 17 na porta local 55440, com bancos próprios b04_correcoes, b04_full e
b04_capacity e bancos de teste criados pelo pytest. O container e seu volume
anônimo são removidos ao terminar; nenhum banco/volume anterior é alterado.
As pendências globais anteriores de estilo permanecem nos três arquivos já
identificados, sem correções fora da entrega. Não houve teste em navegador real.

A entrega final contém os seis arquivos originais e apps/etl/services/exports.py.
Não houve alteração Angular, de modelos, migrations, dependências, limites globais
ou do serviço de cálculo Gold. Recomendação: nova revisão e commit mediante
aprovação, sem declarar prontidão para produção. Nenhum commit, push, merge ou
rebase foi realizado.
