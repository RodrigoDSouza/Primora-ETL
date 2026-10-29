# Especificação da transformação — CEP e bairro

**Primora ETL | v1.0 | 29/10/2026**  
**Status:** regras de planejamento para implementação e validação pela dupla. **Não há código implementado nem validação real de todos os CEPs da amostra neste documento.**

## Objetivo e escopo
A transformação recebe dados importados como texto de CSV, XLS, XLSX ou JSON e produz: (a) CEP normalizado, (b) bairro normalizado/enriquecido quando seguro, (c) alertas e pendências, (d) auditoria de alterações. O arquivo e valores originais permanecem preservados.

O enunciado descreve CEPs válidos da amostra como reais e CNPJs fictícios. CEP existente não prova que o endereço completo do cliente esteja correto.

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

**Estado sugerido de CEP:** `ausente`, `formato_invalido`, `valor_zerado`, `formato_valido_nao_consultado`, `confirmado_api`, `nao_encontrado_api`, `consulta_indisponivel`, `conflito_geografico`.

## 2. Contrato lógico para consulta de CEP

**ViaCEP, principal:** `GET https://viacep.com.br/ws/{cep}/json/` — enviar exatamente 8 dígitos. CEP estruturalmente correto mas não encontrado retorna JSON `{"erro": true}`; formato inválido pode retornar HTTP 400. Documentação: https://viacep.com.br/

**BrasilAPI CEP v2, alternativa:** `GET https://brasilapi.com.br/api/cep/v2/{cep}` — usar `state`, `city`, `neighborhood` e `cep`. Documentação: https://brasilapi.com.br/docs

Regras:
- Validar formato localmente ANTES da chamada.
- Um CEP distinto deve ser consultado no máximo uma vez por execução; reutilizar resultado dentro do lote.
- Aplicar timeout curto e configurável; falhas de rede/5xx/timeouts podem acionar o provedor alternativo.
- Ausência comprovada em um provedor (`erro: true` / 404) não equivale a falha de rede; a política pode consultar segunda fonte para resolver divergência, mas não converter erro em dado verdadeiro.
- Se ambos retornarem dados contraditórios, classificar como `fontes_divergentes` e solicitar revisão (não escolher arbitrariamente).
- Registrar `cep_consultado`, provedor, resultado resumido, data/hora, erro e versão de regra; nunca expor segredos ou detalhes sensíveis nos logs.
- Não acoplar o DataFrame ao cliente HTTP: encapsular consultas por interface/serviço para testes com respostas simuladas.
- Consultas externas não são requisito de execução de testes unitários. Respeitar limites e política de uso dos provedores, com mecanismos para evitar requisições em massa.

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
| BAIRRO-001 | Bairro vazio + CEP confirmado + API informa bairro específico + UF/cidade coerentes | Preencher automaticamente e auditar | `preenchido_por_api` |
| BAIRRO-002 | Bairro preenchido equivalente à resposta da API (ou a uma regra local aprovada) | Aplicar forma canônica e auditar | `padronizado` |
| BAIRRO-003 | Bairro preenchido difere materialmente da resposta da API | Preservar tratado atual, gerar sugestão de troca | `pendente_revisao` |
| BAIRRO-004 | CEP ausente/inválido/zerado | Não inferir bairro; aplicar somente normalização local segura | `sem_referencia_cep` |
| BAIRRO-005 | API retornou bairro vazio ou CEP de abrangência genérica | Não inventar bairro; preservar | `nao_informado_api` |
| BAIRRO-006 | API retornou cidade ou UF incompatível com a linha | Preservar bairro; marcar conflito geográfico | `pendente_revisao` |
| BAIRRO-007 | Fontes externas divergentes | Não sobrescrever; requerer revisão | `fontes_divergentes` |
| BAIRRO-008 | Falha de API | Continuar sem enriquecimento; permitir nova consulta controlada depois | `consulta_indisponivel` |

**Observação sobre Brasília/DF:** comparar `Brasília` com o retorno do provedor considerando uma tabela de equivalências de localidade do DF aprovada e documentada. Não tratar automaticamente toda diferença de nomenclatura de região administrativa como erro de município, sem verificar o significado do campo. Evitar correções por dedução de CEP somente a partir da faixa numérica.

## 4. Ordem das regras da transformação

1. Extrair valores como texto; salvar bruto e identificar arquivo/linha.
2. Normalizar separadores do CEP, validar tamanho/dígitos/zero.
3. Normalizar apenas apresentação do bairro com regras locais aprovadas.
4. Consultar CEP elegível; padronizar resposta do serviço para formato próprio `cep, bairro, cidade, uf, fonte, status`.
5. Comparar cidade/UF e depois bairro.
6. Aplicar mudança automática se segura; caso contrário criar pendência ou aviso.
7. Persistir resultado e eventos de auditoria atomizadamente por lote/transação definida.
8. Consolidar métricas de execução e permitir revisão autenticada.

## 5. Auditoria e dados persistidos

Cada alteração ou sugestão deve ter: `execucao_id`, `registro_bruto_id` / `cliente_tratado_id`, `campo`, `valor_original`, `valor_proposto`, `valor_aplicado` (quando houver), `codigo_regra`, `versao_regra`, `fonte`, `data_hora`, `status` e `usuario_decisor` para revisões. Os valores originais nunca são sobrescritos.

Para CEP, registrar a remoção de máscara como transformação, e o resultado da verificação externa como validação distinta: consultar CEP existente NÃO significa que o CEP foi modificado.

Para bairro, revisão rejeitada mantém valor tratado anterior e cria evento histórico; revisão aprovada atualiza valor tratado e adiciona auditoria com usuário e justificativa.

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

Os testes devem usar **mocks** para resultados de API. Nenhuma chamada real ou execução de teste é afirmada aqui.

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
2. Taxa limite de chamadas e política de cache entre execuções.
3. Critério exato para bairro retornado ser considerado `específico` (não vazio e não genérico) e comparação contextual de Brasília/DF.
4. Tamanho máximo dos arquivos e retenção dos originais no ambiente local.

## Referências
- https://viacep.com.br/
- https://brasilapi.com.br/docs
- [Análise das 11 colunas](analise-validacoes.md)
- [Modelagem e fluxo ETL](modelagem-dados-e-fluxo-etl.md)
