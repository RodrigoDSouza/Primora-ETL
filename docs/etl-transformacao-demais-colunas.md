# ETL — Validações das demais nove colunas

> **Escopo temporal da revisão de 30/10/2026.** Menções a confronto com CEP ainda planejado antecedem a [Etapa 3A](implementacao-etapa-3a.md), que entregou comparação postal sob opt-in; IBGE e revisão humana continuam futuros. As regras abaixo são preservadas. A direção DRF/Angular planejada está na [Etapa 4A](etapa-4a/README.md) e na [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).

**Primora ETL | Planejamento v1.0 | 29/10/2026**  
**Revisão documental:** 30/10/2026. Normalizações locais e CNPJ estão implementados
nas regras `2.0.3`; confronto com APIs e revisão humana permanecem planejados.
Os resultados executados estão nos registros da [Etapa 2](implementacao-etapa-2.md)
e da [correção de datas](correcao-datas-etapa-2.md).
**Complemento documental de telefonia:** 03/11/2026; referências e comportamento
existente conferidos, sem alteração das regras.

## Princípio: aceitar bases futuras, não apenas a amostra
O CSV do professor (47 linhas, 11 colunas) é um conjunto de referência, não um limite do produto. O sistema recebe CSV, XLS, XLSX e JSON com validação de esquema, tipos e regras versionadas. Originais e colunas extras são preservados; ausência de cabeçalho obrigatório bloqueia a importação. A qualidade é verificada no tratamento sem excluir linhas inconsistentes. Não fixar nomes de clientes, vendedores, cidade ou UF na lógica.

## Matriz por coluna

| Coluna | Normalização segura | Verificação e revisão |
|---|---|---|
| `id_cliente` | Preservar texto, aparar espaços exteriores | Verificar ausências e duplicação dentro de cada arquivo; não exigir `CLI0001` universalmente |
| `razao_social` | Aparar espaços e repetições de espaço | Nome vazio/suspeito gera alerta; não alterar palavras ou siglas por palpite |
| `cnpj` | Remover máscara permitida (`.`, `/`, `-`, espaços externos) e converter a maiúsculas | Validar alfanumérico nas 12 primeiras posições, 2 dígitos verificadores numéricos; aplicar algoritmo oficial, sem inventar caracteres; CNPJ fictício da amostra não equivale a empresa real |
| `telefone` | Interpretar brasileiro com DDD ou internacional explícito; persistir E.164 somente com validade e dígitos correspondentes | Sem completar DDD/nono dígito; inválido fica no tratado após aparar espaços externos, com alerta e bruto intacto; máscara nacional é somente apresentação |
| `email` | Aparar espaços exteriores; comparar domínio ignorando caixa quando apropriado | Sintaxe e domínio IDN/Unicode com critério explícito; duplicidade é alerta, não exclusão |
| `cidade` | Corrigir espaços e grafias conhecidas de capitais via referência local | Confronto município/UF no IBGE e coerência com CEP planejados; não presumir Brasília |
| `uf` | Aparar, maiúsculas e converter nome completo pela lista local das 27 UFs | Validar sigla localmente; confronto com município/CEP planejado |
| `data_cadastro` | Interpretar formatos conhecidos explicitamente e persistir `DATE` | Exibir `DD/MM/AAAA`; datas inválidas/ambíguas exigem sinalização |
| `vendedor_responsavel` | Aparar espaços e equivalências aprovadas | Não limitar a cinco nomes da amostra; novo vendedor não é automaticamente inválido, mas pode exigir cadastro/revisão |

## ADR-011 — CNPJ alfanumérico
A partir de julho de 2026, CNPJs numéricos e alfanuméricos coexistem. Os identificadores têm **14 posições**: as **12 primeiras** admitem letras A-Z e números 0-9, e as **duas finais** são verificadores **numéricos**. O algoritmo dos dígitos verificadores considera a regra oficial da Receita Federal e também deve operar com CNPJ legado. Não aplicar regex exclusivamente numérica, `int()` ou `astype(int)`.

**Modelo:** `cnpj VARCHAR(14)` (ou string Django `max_length=14`, obrigatório no fluxo de Carga; ausência gera pendência bloqueante). Guardar valor original na camada bruta e valor normalizado no tratado; versionar regra de validação.

**Validade matemática não é situação cadastral.** Como CNPJs do desafio são fictícios, nunca corrigir os dígitos para fazê-los passar e não classificar a empresa como inexistente com base apenas no cálculo.

Fontes oficiais:

- [Manual técnico Receita/SERPRO — CNPJ-01](referencias-bibliograficas.md#cnpj-01): algoritmo e exemplo de cálculo.
- [Perguntas e respostas da Receita — CNPJ-02](referencias-bibliograficas.md#cnpj-02): composição das 14 posições e compatibilidade com o legado.
- [Notícia institucional — CNPJ-03](referencias-bibliograficas.md#cnpj-03): contextualização da emissão em 31/07/2026, conferida nesta revisão.

### Relação do algoritmo oficial com o código

Em [normalization.py](../apps/etl/services/normalization.py), `_cnpj` verifica
`[A-Z0-9]{12}[0-9]{2}` após a máscara permitida. `calculate_cnpj_digits` usa o valor
ASCII menos 48, pesos de 2 a 9 da direita para a esquerda e módulo 11 em duas
etapas. Resto 0 ou 1 produz DV 0; nos demais casos, DV é 11 menos o resto.

O vetor oficial `12ABC34501DE35` é exercitado em
[test_normalization.py](../tests/test_normalization.py), ao lado de CNPJs numéricos,
estruturas inválidas e verificadores incorretos. Classificar ausências, recusar
sequências repetidas, manter inválidos representáveis e anular um tratado que
excede 14 posições são políticas locais; não significam consulta cadastral.

### Fontes das demais regras e decisões internas

| Regra | Fonte do mecanismo | Limite da fundamentação |
|---|---|---|
| Texto, tabela e duplicidades | [pandas DataFrame](referencias-bibliograficas.md#pd-01) e [duplicated](referencias-bibliograficas.md#pd-02) | Preservar linhas/zeros e escopo de execução são decisões internas |
| Telefone | [Anatel](referencias-bibliograficas.md#tel-01), [nono dígito](referencias-bibliograficas.md#tel-02), [E.164](referencias-bibliograficas.md#tel-03), [phonenumbers](referencias-bibliograficas.md#val-01) e [libphonenumber](referencias-bibliograficas.md#val-04) | Plano brasileiro, padrão internacional e APIs são fundamentos externos; gramática, retorno exato e preservação são políticas internas; não confirma ativação/titularidade |
| E-mail e IDN | [email-validator](referencias-bibliograficas.md#val-02) e [idna](referencias-bibliograficas.md#val-03) | Sintaxe com `check_deliverability=False`; nenhuma consulta DNS |
| Datas | [datetime](referencias-bibliograficas.md#py-05), [re](referencias-bibliograficas.md#py-06) e [DATE](referencias-bibliograficas.md#db-02) | DD/MM, gramática EN/PT e rejeição de ambiguidades são contrato interno, não exigência da biblioteca |
| Cidade, UF, bairro e vendedor | [Unicode](referencias-bibliograficas.md#py-07); [IBGE](referencias-bibliograficas.md#geo-03) como integração futura | Dicionários locais não comprovam coerência geográfica; agrupamento e aliases são internos |

O parser de datas usa expressões explícitas e `datetime.date`; não usa inferência
de `python-dateutil`. Consulte a [bibliografia completa](referencias-bibliograficas.md)
para versões da documentação e versões efetivamente resolvidas.

### Telefones: norma, metadados e apresentação

As fontes Anatel TEL-01/TEL-02 sustentam os comprimentos convencionais de DDD,
fixo e celular e a migração do nono dígito. TEL-03 fundamenta a numeração
internacional. VAL-01 é a biblioteca Python efetivamente usada; VAL-04 documenta
sua origem e os limites dos metadados regionais, atualizáveis e sujeitos a atraso.
Esses metadados não substituem a regulamentação brasileira.

No código existente, `_phone` chama `parse()`, `is_valid_number()` e
`format_number(..., E164)`. `parse()` isolado não valida a numeração.
O Primora não chama `is_possible_number()`; compatibilidade com os padrões
conhecidos não comprova atribuição atual, existência de linha ativa ou titularidade.
O sistema não faz essas verificações externas.

O [formatador de apresentação](../apps/etl/presentation.py) já implementado usa
`NATIONAL` para brasileiros válidos e `INTERNATIONAL` nos demais, preservando
E.164 no banco. Não acrescentar dígitos, exigir retorno E.164 exato e aceitar
`00` como convenção de entrada são decisões internas, não correções normativas.
O fluxo completo, as diferenças entre bruto/tratado/apresentação e a distinção
entre estrutura, faixa atribuível, ativação e titularidade estão no
[contrato de telefones](apresentacao-telefones.md).

## Casos de teste candidatos

| Código | Teste | Expectativa |
|---|---|---|
| ID-01 | Identificadores com letras, hífens e zeros | Preservação como texto; regras por arquivo |
| ID-02 | Mesmo ID em duas linhas do mesmo arquivo | Alerta de duplicidade |
| RAZ-01 | Espaços extras em razão social | Normalizar sem apagar conteúdo |
| CNPJ-01 | CNPJ numérico com máscara | Remover máscara; validar pelo algoritmo |
| CNPJ-02 | CNPJ alfanumérico, 12 caracteres A-Z/0-9 + 2 DV | Aceitar estrutura; validar DV oficial |
| CNPJ-03 | Letra minúscula em posição permitida | Maiúscula e auditoria |
| CNPJ-04 | Letra nas últimas duas posições | Estrutura inválida |
| CNPJ-05 | Número de caracteres diferente de 14 | Não preencher zeros nem truncar |
| CNPJ-06 | Dígito verificador incompatível | Alertar, preservar valor |
| TEL-01 | Telefone brasileiro com +55 ou máscara | Normalização conservadora |
| TEL-02 | Telefone de 8 dígitos com DDD | Não inventar nono dígito |
| EMAIL-01 | Domínio acentuado/IDN | Validar sem retirar acentos arbitrariamente |
| EMAIL-02 | E-mail repetido em cadastros distintos | Não excluir clientes |
| GEO-01 | Município/UF em outra parte do Brasil | Validar, sem impor Brasília/DF |
| GEO-02 | UF desconhecida | Sinalizar |
| DATA-01 | ISO, DD/MM/AAAA, DD-MM-AAAA e mês abreviado | Interpretar por regras explícitas |
| DATA-02 | Data impossível ou ambígua | Pendente, sem inferência oculta |
| VEND-01 | Vendedor novo não visto na amostra | Preservar, com validação de referência |
| IMP-01 | CSV/XLS/XLSX/JSON representando mesmas linhas | Saída tratada equivalente |
| IMP-02 | Colunas extras/ausentes | Validar contrato e relatar sem descarte silencioso |

## Regras de atualização futura
Regras e dicionários possuem identificação de versão, registrada na auditoria.
Novos padrões exigem regressões em bases antigas e novas. CNPJ já segue o material
técnico oficial, sem depender de biblioteca que aceite somente dígitos.

Para CEP e bairro, ver [transformação geográfica](etl-transformacao-cep-bairro.md) e [ADR-010](adr-010-hierarquia-bairros-dashboard.md).

## Pontos a discutir
Formato do JSON aceito; política de colunas opcionais/obrigatórias; datas ambíguas; cadastro de vendedores; anonimização de arquivos reais; limite de upload; política de CNPJ inválido na contagem de empresas únicas.


### Atualização de severidade do dígito verificador — regras 2.0.2

A partir de `2.0.2`, `CNPJ_VERIFICADOR_INVALIDO` permanece registrado como alerta não bloqueante: o valor é preservado e os dígitos não são inventados. CNPJ estruturalmente inválido, sequência repetida e demais erros cadastrais continuam seguindo suas próprias severidades. A mudança corrige a divergência entre a matriz CNPJ-06 (alertar e preservar) e a classificação anterior como erro bloqueante. A validade matemática não comprova existência ou situação cadastral.


### Política de CNPJ obrigatório e consolidação — regras 2.0.3

Na Carga, `CNPJ_AUSENTE` é erro bloqueante: o registro permanece pendente até receber um valor não vazio e ser revalidado. O endpoint de correção direta recusa valores nulos, vazios ou compostos somente por espaços. A ausência não é tratada como um alerta opcional.

Para evitar caixas redundantes, um CNPJ com mais de 14 posições gera somente `CNPJ_EXCEDE_LIMITE` como causa principal; não é emitida também uma segunda ocorrência `CNPJ_ESTRUTURA_INVALIDA` para o mesmo excesso. O valor bruto permanece preservado e o valor tratado não é truncado. Diagnósticos históricos equivalentes são suprimidos quando a regra atual já representa a mesma falha.
