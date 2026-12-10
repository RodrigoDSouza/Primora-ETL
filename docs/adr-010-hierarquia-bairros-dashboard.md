# ADR-010 — Hierarquia geográfica para análise comercial

> **Leitura temporal da decisão.** O estado e os testes planejados abaixo registram a decisão de 29/10/2026. Preservação do detalhe e agrupamento local foram entregues na [Etapa 2](implementacao-etapa-2.md); dashboard e revisão humana continuam futuros. A direção DRF/Angular da [Etapa 4A](etapa-4a/README.md) e da [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) preserva esta regra geográfica.

**Data:** 29/10/2026  
**Estado:** aprovado como regra de negócio para planejamento; implementação pendente.  
**Abrangência:** Primora ETL, validação de bairro/CEP, auditoria e dashboard.

## Problema

Um gráfico que utiliza diretamente todas as grafias de `bairro_informado` fragmenta contagens: `AGUAS CLARAS`, `Águas Claras (Sul)` e `Norte (Águas Claras)` aparecem como categorias distintas, embora seja útil analisar o conjunto de Águas Claras. No entanto, eliminar `Norte`, `Sul`, `I` e `II` também destrói informação útil para comparações como `Guará I` vs `Guará II`.

## Decisão

**Manter dois níveis analíticos, sem criar campos obrigatórios de região administrativa e setor:**

1. `bairro_original`: preservado na linha bruta (Bronze) exatamente como recebido.
2. `bairro_padronizado`: forma canônica mais específica que possamos sustentar (ex.: `Guará II`, `Taguatinga Sul`, `Norte (Águas Claras)`); não descartar subdivisões existentes.
3. `bairro_agrupamento`: rótulo comercial usado em gráficos consolidados (ex.: `Guará`, `Taguatinga`, `Águas Claras`); pode ser **derivado via dicionário/tabela de referência** em vez de nova coluna física.
4. `cidade`, `uf`, `cep`: campos separados; para a amostra, normalmente `Brasília` / `DF`. UF/município verificáveis pelo IBGE; CEP e bairro pela ViaCEP/BrasilAPI.

A hierarquia é uma **classificação para análise**, não afirmação de que bairro, setor e região administrativa são categorias administrativas idênticas.

## Dicionário de equivalências — exemplos iniciais

| Entrada | Bairro padronizado | Agrupamento |
|---|---|---|
| `AGUAS CLARAS` | Águas Claras | Águas Claras |
| `Águas Claras (Sul)` | Sul (Águas Claras) | Águas Claras |
| `Norte (Aguas Claras)` | Norte (Águas Claras) | Águas Claras |
| `taguatinga sul` | Taguatinga Sul | Taguatinga |
| `Taguatinga Norte` | Taguatinga Norte | Taguatinga |
| `Taguatinga/DF` | Taguatinga | Taguatinga |
| `Guará I` | Guará I | Guará |
| `Guará II` | Guará II | Guará |
| `Guará` | Guará | Guará |
| `V. Pires` | Vicente Pires, conforme regra de equivalência aprovada | Vicente Pires |

**Não inferir uma subdivisão ausente.** `Guará` não vira `Guará I` ou `Guará II` sem evidência.

Os nomes canônicos adotados devem seguir as referências postais disponíveis quando aplicáveis; este quadro é um dicionário candidato e não certifica as denominações retornadas por uma API para cada CEP.

## Integração com CEP

1. Normalizar CEP como texto de 8 dígitos, validando formato, não-zero e existência.
2. Consultar ViaCEP; BrasilAPI como alternativa com timeout/cache e registros da fonte.
3. Se bairro original estiver vazio e a resposta fornecer bairro específico, cidade/UF compatíveis: preencher `bairro_padronizado` automaticamente e derivar agrupamento; auditar.
4. Se a informação da API diferir somente por **equivalência aprovada**, normalizar sem pendência.
5. Se a API indicar uma **subdivisão diferente** (ex.: `Taguatinga Sul` vs `Taguatinga Norte`), manter o valor tratado e criar pendência de revisão; não corrigir automaticamente.
6. Se a API informar um bairro mais genérico que o cadastro (ex.: `Guará` vs `Guará II`), não considerar contradição automaticamente; conservar maior especificidade e classificar como validação parcial.
7. Se CEP genérico/ausente/API não trouxer bairro, manter informação existente; não inventar.
8. Uma aprovação humana muda o bairro tratado, a classificação analítica derivada e os indicadores correspondentes, preservando o histórico anterior.

## Regras de dashboard e contagem

- Gráfico padrão: **quantidade de registros por `bairro_agrupamento`**.
- Ao selecionar Águas Claras/Taguatinga/Guará: detalhamento por `bairro_padronizado`.
- Subdivisão ausente: apresentar **Não especificado** no detalhamento, sem alocar arbitrariamente Norte/Sul/I/II.
- Indicadores de qualidade devem distinguir `confirmado_por_CEP`, `equivalencia_local`, `pendente_de_revisao`, `sem_cep` e `falha_de_consulta`.
- Definir explicitamente a métrica: **cadastros = contagem de linhas/clientes tratados**; **empresas únicas** exige regra de identidade e validação de CNPJ (CNPJs do desafio são fictícios).
- Não misturar registros de várias importações no mesmo indicador sem filtro de execução ou estratégia de consolidação/deduplicação.
- A mesma população de registros deve ser utilizada nos totais e detalhamentos, de modo que as partes somem o total da região; evitar duplicar clientes nos níveis.
- Permitir análise comparativa **informado originalmente x tratado aprovado**, identificando pendências.

## Exemplo ilustrativo de contagem (não validação por API)

`Águas Claras` total = `Águas Claras sem subdivisão` + `Norte (Águas Claras)` + `Sul (Águas Claras)`; `Guará` total = `Guará sem subdivisão` + `Guará I` + `Guará II`.

Contagens exatas dependem da versão do dataset e das revisões efetivamente realizadas, devendo ser calculadas novamente a cada execução.

## Casos de teste a implementar

| ID | Entrada / ação | Esperado |
|---|---|---|
| GEO-01 | `AGUAS CLARAS` | Padronizado `Águas Claras`, grupo `Águas Claras` |
| GEO-02 | `Norte (Aguas Claras)` | Preserva `Norte`; grupo `Águas Claras` |
| GEO-03 | `Guará II` | Preserva `II`; grupo `Guará` |
| GEO-04 | `Guará` sem CEP | Detalhamento não especificado; grupo `Guará` |
| GEO-05 | `Taguatinga Sul` + API `Taguatinga Norte` | Pendência; não altera até aprovação |
| GEO-06 | `Guará II` + API genérica `Guará` | Não perde `II`; verificação parcial |
| GEO-07 | Aprovar correção geográfica | Atualiza tratado e agrupamento; audita ator/decisão |
| GEO-08 | Rejeitar correção geográfica | Mantém tratado/agrupamento; audita rejeição |
| GEO-09 | Somar categorias detalhadas de Guará | Soma corresponde ao total do agrupamento Guará |
| GEO-10 | Duas execuções do mesmo CSV | Dashboard respeita filtro/estratégia e não duplica totais inadvertidamente |

## Consequências e limites

**Vantagens:** gráficos consistentes, possibilidade de drill-down, manutenção de precisão e auditabilidade.  
**Custos:** dicionário de equivalências versionado, testes adicionais e atenção à definição da métrica.  
**Fora de escopo agora:** DW/Data Lake completo, geocodificação por coordenadas e mapeamento de RA/setor em tabelas geográficas especializadas.

## Relação com outras regras

Esta decisão **substitui qualquer sugestão anterior de remover indiscriminadamente Norte, Sul, I ou II**. A normalização pode mudar grafia e máscara, mas não apagar uma subdivisão geográfica relevante. Complementa ADR-004 (CEP → bairro), a matriz de validação e a modelagem conceitual.
