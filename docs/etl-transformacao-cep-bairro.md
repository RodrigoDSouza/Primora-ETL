# Especificação da transformação — CEP e bairro

**Primora ETL | v1.0 | 29/10/2026**  
**Revisão de implementação:** 03/11/2026. A Etapa 3A acrescenta ViaCEP/BrasilAPI
com habilitação explícita, limites e mocks; IBGE e revisão humana permanecem planejados.
Este documento não afirma validação de existência postal de todos os CEPs da amostra.

## Objetivo e escopo
A transformação recebe dados importados como texto de CSV, XLS, XLSX ou JSON e produz: (a) CEP normalizado, (b) bairro normalizado/enriquecido quando seguro, (c) alertas e pendências, (d) auditoria de alterações. O arquivo e valores originais permanecem preservados.

O enunciado descreve CEPs válidos da amostra como reais e CNPJs fictícios. CEP existente não prova que o endereço completo do cliente esteja correto.

## Fontes e fronteira entre implementação e planejamento

- [ViaCEP — GEO-01](referencias-bibliograficas.md#geo-01) documenta o formato de
  consulta postal e os retornos de erro; [BrasilAPI — GEO-02](referencias-bibliograficas.md#geo-02)
  é a alternativa implementada na Etapa 3A, desabilitada por padrão.
- [IBGE Localidades — GEO-03](referencias-bibliograficas.md#geo-03) fundamenta a
  futura consulta territorial de UFs/municípios; não valida CNPJ e não é consultado
  pela implementação atual. CNPJ é fundamentado pela Receita Federal/SERPRO.
- [Regex](referencias-bibliograficas.md#py-06) e [Unicode](referencias-bibliograficas.md#py-07)
  sustentam a normalização local em [normalization.py](../apps/etl/services/normalization.py)
  e [reference_data.py](../apps/etl/services/reference_data.py).
- A [ADR-010](adr-010-hierarquia-bairros-dashboard.md), os limites, o dicionário de
  equivalências, o agrupamento comercial, o fallback e a matriz de revisão são
  decisões internas. Não são regras impostas pelos provedores nem categorias
  administrativas oficialmente certificadas pelo IBGE.

A implementação local produz `formato_valido_nao_consultado` para CEP que passa na
estrutura local. Oito dígitos não comprovam existência, bairro ou município.
Os resultados locais estão no [registro da Etapa 2](implementacao-etapa-2.md).
O [registro da Etapa 3A](implementacao-etapa-3a.md) descreve clientes, migration,
decisões, configuração e homologação real pendente. As regras abaixo de revisão
aprovada/rejeitada e dashboard continuam sendo planejamento.

## 1. Política de normalização de CEP

| Regra | Entrada ilustrativa | Resultado |
|---|---|---|
| CEP-001: remover APENAS separadores permitidos (espaço, tabulação, ponto e hífen) | `71.926-750`, `71 926 750`, `71926750` | `71926750` |
| CEP-002: exigir oito caracteres ASCII numéricos após CEP-001 | `71926750` | Estrutura válida; existência ainda desconhecida |
| CEP-003: nunca converter CEP em número | `01001000` | `01001000`, mantendo zero inicial |
| CEP-004: rejeitar presença de letras/símbolos estranhos; não remover tudo indiscriminadamente | `7192A-750` | `formato_invalido`; revisão |
| CEP-005: CEP zerado e vazio não são utilizáveis | `00000-000`, `` | `valor_zerado` ou `ausente`; não consultar |
| CEP-006: separar validade estrutural de existência | `99999999` | Estrutura válida, pode ser inexistente segundo API |

**Regra de segurança:** não usar `astype(int)`, não completar zeros automaticamente em CEP com menos de 8 dígitos e não aceitar caracteres proibidos apenas porque sua remoção resultaria em oito números.

**Estados de CEP:** `ausente`, `formato_invalido`, `valor_zerado`, `formato_valido_nao_consultado`, `confirmado_api`, `nao_encontrado_api`, `consulta_indisponivel`, `conflito_geografico`, `fontes_divergentes` e `limite_consulta`.

## 2. Contrato lógico para consulta de CEP — Etapa 3A

**ViaCEP, principal:** `GET https://viacep.com.br/ws/{cep}/json/` — enviar exatamente 8 dígitos. CEP estruturalmente correto mas não encontrado retorna JSON `{"erro": true}`; formato inválido pode retornar HTTP 400. Documentação: https://viacep.com.br/

**BrasilAPI CEP v2, alternativa:** `GET https://brasilapi.com.br/api/cep/v2/{cep}` — usar `state`, `city`, `neighborhood` e `cep`. Documentação: https://brasilapi.com.br/docs

### 2.1 Contrato esperado da BrasilAPI CEP V2 — conferência documental

**Estado no Primora:** cliente implementado na Etapa 3A, exercitado com mocks e
desabilitado por padrão. A conferência documental inicial de 30/10/2026 foi
preservada; fontes foram revisitadas em 03/11/2026. **Não houve homologação real
do endpoint de CEP nem validação em produção nesta entrega.**

A interface `/docs` depende de JavaScript. Foi possível conferir seu contrato no
[arquivo OpenAPI oficial `cep.json`](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/cep.json),
no [esquema oficial de erro](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/error.json)
e no [handler CEP V2](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/api/cep/v2/%5Bcep%5D.js),
fixados no commit `0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b`. Essa leitura resolve a
pendência de descrição do contrato, mas não comprova o comportamento da implantação
em produção ou a disponibilidade dos provedores.

**Requisição:** GET `/api/cep/v2/{cep}`. A especificação aceita texto com
oito dígitos ou máscara `00000-000`; a política interna do Primora é
enviar apenas os oito dígitos ASCII já validados localmente, mantendo zeros.

**HTTP 200 / JSON:** objeto `AddressV2`. Na especificação, chave obrigatória e valor
nulo são conceitos diferentes: `neighborhood`, `street` e `timezoneName` são chaves
obrigatórias, mas admitem `null`.

| Campo | Tipo e presença na fonte consultada | Uso no Primora / planejamento |
|---|---|---|
| `cep` | Texto, obrigatório | Conferir com o CEP solicitado, sem converter em inteiro |
| `state` | Texto, obrigatório | Referência para UF, sem substituir silenciosamente o recebido |
| `city` | Texto, obrigatório | Comparar município segundo política geográfica explícita |
| `neighborhood` | Texto ou `null`, chave obrigatória | Sugestão de bairro; vazio, nulo ou genérico não autoriza preenchimento |
| `street` | Texto ou `null`, chave obrigatória | Evidência complementar; não é novo campo cadastral obrigatório do Primora |
| `timezoneName` | Texto ou `null`, chave obrigatória | Ignorado na Etapa 3A; não altera o fuso da aplicação |
| `location` | Objeto obrigatório | Ignorado na Etapa 3A; não comprova endereço exato |
| `location.type` | Texto obrigatório, enum `Point` | Fora do contrato interno utilizado |
| `location.coordinates` | Objeto obrigatório | Fora do contrato interno utilizado |
| `location.coordinates.longitude` / `latitude` | Textos ou `null`, chaves obrigatórias no objeto | Não são persistidos nem inferidos |
| `ibge` | Objeto opcional; `city` e `state` podem ser textos ou `null` | Ignorado; não há cliente IBGE implementado |
| `service` | Texto retornado pelo serviço-base no handler; não listado em `AddressV2` | Campo extra tolerado; a evidência identifica BrasilAPI como fonte |

O último item é uma diferença entre o esquema e o código oficial consultado:
o handler combina o resultado do serviço-base com `location` e `timezoneName`.
A implementação tolera campos adicionais e valida o que utiliza.
Não se presume que todos os provedores retornem bairro específico ou coordenadas
úteis; ausência ou payload incompatível será informação indisponível, não dado inventado.

**Erros documentados:** o schema `ErrorMessage` contém `name`, `message` e `type`
como textos obrigatórios. O handler também pode acrescentar `errors` como lista.
Nomes e mensagens ilustrativos não serão usados como identificadores imutáveis.

| HTTP | Significado na documentação | Tratamento na Etapa 3A |
|---|---|---|
| `400` | Entrada inválida/malformada; `validation_error` nos exemplos/handler | Indisponibilidade da consulta; o CEP já passou na validação local |
| `404` | Erro agregado dos provedores; `service_error` | Indisponibilidade com código sanitizado; não comprova inexistência absoluta |
| `500` | Erro interno; `internal_error` | Registrar indisponibilidade, sem classificar o CEP como inexistente |

Timeout, falha de rede, resposta não JSON ou incompatível são tratados como
consulta indisponível. Há testes com mocks; a semântica real de cada provedor e
o comportamento em produção ainda exigem homologação.

### 2.2 Política interna para as consultas da Etapa 3A

Regras:
- Validar formato localmente ANTES da chamada.
- Cada CEP distinto tem um ciclo de consulta por execução, com no máximo uma chamada a cada provedor; reutilizar o resultado dentro do lote.
- Aplicar timeout curto e configurável; falhas de rede/5xx/timeouts podem acionar o provedor alternativo.
- Ausência sinalizada por um provedor não equivale a falha de rede. No ViaCEP,
  `erro: true` informa que o CEP não foi encontrado; na BrasilAPI, o HTTP 404 deve
  ser lido com `type`/erros dos provedores, sem transformar indisponibilidade em
  inexistência comprovada. Uma segunda fonte pode esclarecer divergências.
- Se ambos retornarem dados contraditórios, classificar como `fontes_divergentes` e solicitar revisão (não escolher arbitrariamente).
- Registrar `cep_consultado`, provedor, resultado resumido, data/hora, erro e versão de regra; nunca expor segredos ou detalhes sensíveis nos logs.
- Não acoplar o DataFrame ao cliente HTTP: encapsular consultas por interface/serviço para testes com respostas simuladas.
- Consultas externas não são requisito de execução de testes unitários. Respeitar limites e política de uso dos provedores, com mecanismos para evitar requisições em massa.
- Exigir `ETL_CEP_ENABLED=True` e opção `--consultar-cep`; as telas continuam locais.
  Limites padrão: 5 CEPs, 10 chamadas incluindo fallback, timeout de 3 s, intervalo
  de 1 s e orçamento de 30 s para iniciar chamadas. Não há retries ou redirects.
- Acionar alternativa também para ViaCEP não encontrado e bairro incompleto/genérico.
  `--verificar-fontes` solicita cotejo explícito mesmo após resposta completa,
  respeitando os limites. O retorno de uma fonte não presume concordância da outra.
  Nesse cotejo, segunda tentativa impedida por limite gera `limite_consulta`;
  qualquer fonte indisponível/inválida gera `consulta_indisponivel`, sem preenchimento automático.

**Regra de detalhamento aprovada:** manter subdivisões como Guará I, Guará II, Taguatinga Norte/Sul e Norte/Sul (Águas Claras) em `bairro_padronizado`, e gerar `bairro_agrupamento` para indicadores consolidados. Não remover genericamente Norte/Sul/I/II. Comparar o detalhamento antes de criar pendências, considerando retornos genéricos de API como validação parcial; consultar [ADR-010](adr-010-hierarquia-bairros-dashboard.md).

## 3. Política de bairro

### 3.1 Normalização local
- Remover espaços externos e duplicações de espaços.
- Comparar sem distinguir acento/maiúsculas, mas **armazenar nomes canônicos com acentos e grafia adequada**.
- Usar dicionário de equivalências **aprovado pela dupla**, com versão e código de regra (por exemplo, `aguas claras` → `Águas Claras`; `V. Pires` → `Vicente Pires` após validar contexto).
- Não fundir automaticamente `Guará I` com `Guará II` nem subdivisões `Águas Claras Norte/Sul`.
- Sem correspondência explícita no dicionário, preservar valor e sinalizar quando necessário.
- Usar nome de bairro retornado pela API como sugestão; API pode devolver bairro vazio, abrangente ou nomenclatura diferente do cadastro.

### 3.2 Matriz de decisão CEP × bairro

| ID | Condições | Ação sobre bairro tratado | Estado |
|---|---|---|---|
| BAIRRO-001 | Bairro bruto ausente/texto vazio + CEP confirmado exato + bairro específico com logradouro + UF/cidade presentes e coerentes | Preencher automaticamente e auditar | `preenchido_por_api` |
| BAIRRO-002 | Bairro preenchido equivalente à resposta da API (ou a uma regra local aprovada) | Preservar forma canônica local e registrar validação | `padronizado` |
| BAIRRO-003 | Bairro preenchido difere materialmente da resposta da API | Preservar tratado atual, gerar sugestão de troca | `pendente_revisao` |
| BAIRRO-004 | CEP ausente/inválido/zerado | Não inferir bairro; aplicar somente normalização local segura | `sem_referencia_cep` |
| BAIRRO-005 | API retornou bairro vazio ou CEP de abrangência genérica | Não inventar bairro; preservar | `nao_informado_api` |
| BAIRRO-006 | API retornou cidade ou UF incompatível com a linha | Preservar bairro; marcar conflito geográfico | `pendente_revisao` |
| BAIRRO-007 | Fontes externas divergentes | Não sobrescrever; requerer revisão | `fontes_divergentes` |
| BAIRRO-008 | Falha de API | Continuar sem enriquecimento; permitir nova consulta controlada depois | `consulta_indisponivel` |

**Especificidade na Etapa 3A:** exige bairro e logradouro presentes. Centro, Zona
Rural, nome da própria cidade/UF e nomes abrangentes Guará/Taguatinga/Águas Claras
no DF não autorizam preencher bairro vazio. Um bairro já informado nunca é
substituído pela API. UF/cidade também não são preenchidos automaticamente.

**Observação sobre Brasília/DF:** nenhuma nova equivalência municipal é presumida.
Diferenças de nomes de regiões administrativas exigem revisão contextual, sem
converter todo nome local em Brasília ou afirmar conflito municipal por dedução.
Equivalências locais da ADR-010 continuam restritas ao contexto aprovado.
Com UF igual a DF no cadastro e na API e cidade diferente, o cadastro recebe
`CEP_LOCALIDADE_DF_PENDENTE` no campo cidade, mantém a confirmação postal e
bloqueia preenchimento do bairro até revisão contextual.

## 4. Ordem das regras da transformação

1. Extrair valores como texto; salvar bruto e identificar arquivo/linha.
2. Normalizar separadores do CEP, validar tamanho/dígitos/zero.
3. Normalizar apenas apresentação do bairro com regras locais aprovadas.
4. Consultar CEP elegível; padronizar resposta do serviço para formato próprio `cep, bairro, cidade, uf, fonte, status`.
5. Comparar cidade/UF e depois bairro.
6. Aplicar mudança automática se segura; caso contrário criar pendência ou aviso.
7. Persistir resultado e eventos de auditoria atomizadamente por lote/transação definida.
8. Consolidar métricas de execução e permitir consulta autenticada; aprovação/rejeição permanece futura.

## 5. Auditoria e dados persistidos

Cada alteração ou sugestão deve ter: `execucao_id`, `registro_bruto_id` / `cliente_tratado_id`, `campo`, `valor_original`, `valor_proposto`, `valor_aplicado` (quando houver), `codigo_regra`, `versao_regra`, `fonte`, `data_hora`, `status` e `usuario_decisor` para revisões. Os valores originais nunca são sobrescritos.

Na Etapa 3A, `ConsultaCEP` registra as tentativas sanitizadas por execução/CEP e
os clientes compartilham essa evidência por FK opcional. Decisões e propostas
ficam em `ResultadoValidacao.detalhes`; alterações efetivas continuam em
`AlteracaoAuditada`. Não há usuário decisor de revisão humana nesta entrega.
`ConsultaCEP.consultado_em` é nulo quando nenhuma tentativa ocorreu por limite.
Em falha com rollback, a execução conserva configuração/contagens de HTTP em
`metricas["cep"]`, com zero bairros persistidos, e desfaz os resultados parciais.

Para CEP, registrar a remoção de máscara como transformação, e o resultado da verificação externa como validação distinta: consultar CEP existente NÃO significa que o CEP foi modificado.

Para a futura revisão de bairro, rejeição deverá manter valor tratado anterior e
criar evento histórico; aprovação deverá adicionar auditoria com usuário e justificativa.

## 6. Casos de teste — especificação

| Teste | Entrada (ilustrativa) | Resultado esperado |
|---|---|---|
| CEP-T01 | `71926-750` | `71926750` e evento de normalização |
| CEP-T02 | `71.926 750` | `71926750` |
| CEP-T03 | `01001000` | Manter zero inicial |
| CEP-T04 | `7192A-750` | Formato inválido, sem chamada externa |
| CEP-T05 | `7192675` | Não completar dígito nem consultar |
| CEP-T06 | `00000-000` | Sinalizar zerado |
| CEP-T07 | `99999999` + ViaCEP `{"erro":true}` | Classificar não encontrado (com possibilidade de segundo provedor) |
| CEP-T08 | Timeout do ViaCEP e retorno consistente da BrasilAPI | Registrar fallback e continuar |
| BAIRRO-T01 | Bairro vazio + API com bairro específico + cidade/UF coerentes | Completar e auditar |
| BAIRRO-T02 | `AGUAS CLARAS` + API `Águas Claras` | Forma canônica automática |
| BAIRRO-T03 | Bairro `Taguatinga` + API `Águas Claras` | Pendência, sem troca automática |
| BAIRRO-T04 | API com `neighborhood` vazio | Preservar bairro |
| BAIRRO-T05 | CEP em UF diferente de DF | Preservar bairro; sinalizar incompatibilidade |
| BAIRRO-T06 | ViaCEP/BrasilAPI com bairros contraditórios | Pendência; não escolher arbitrariamente |
| BAIRRO-T07 | Usuário aprova proposta | Alteração no tratado e auditoria da decisão |
| BAIRRO-T08 | Usuário rejeita proposta | Tratado anterior preservado, decisão auditada |
| BAIRRO-T09 | Reprocessar o mesmo lote | Sem alterações duplicadas dentro da mesma execução e com histórico rastreável |

Os testes de API da Etapa 3A usam **mocks**. A matriz não afirma execução de
consultas reais; BAIRRO-T07/T08 continuam futuros. Evidências da nova entrega
estão no [registro da Etapa 3A](implementacao-etapa-3a.md); resultados locais
históricos permanecem documentados na Etapa 2.

## 7. Indicadores propostos no dashboard

- CEPs estruturalmente válidos, zerados, ausentes e inválidos.
- CEPs confirmados, não encontrados e sem consulta por falha técnica.
- Bairros preenchidos automaticamente por API.
- Bairros padronizados por regra local.
- Divergências CEP × bairro aguardando revisão.
- Correções aprovadas e rejeitadas, discriminadas por execução.

**Atenção:** somatórios de categorias de validação e transformação podem se sobrepor; não somá-los como se fossem partições exclusivas dos 47 registros.

## 8. Decisões em aberto, sem impedir o início do ETL

1. Dicionário final e versão das equivalências de bairros do DF.
2. Dimensionamento dos limites após homologação e política de cache entre execuções; os limites iniciais já estão implementados.
3. Ampliação da política conservadora de especificidade e de equivalências contextuais de Brasília/DF.
4. Tamanho máximo dos arquivos e retenção dos originais no ambiente local.

## Referências

- [Fontes postais e geográficas, metadados e estado da integração](referencias-bibliograficas.md#apis-geográficas-e-postais).
- [Análise das 11 colunas](analise-validacoes.md)
- [Modelagem e fluxo ETL](modelagem-dados-e-fluxo-etl.md)
