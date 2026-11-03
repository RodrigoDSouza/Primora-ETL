# Apresentação de telefones — Primora ETL

**Data:** 03/11/2026 · **Escopo:** apresentação de valores tratados, sem alterar as regras `2.0.1`.
**Revisão bibliográfica:** 03/11/2026; comportamento conferido no código existente,
sem alterações funcionais.

## Três representações do mesmo contato

| Representação | Exemplo de celular | Finalidade |
|---|---|---|
| Dado bruto | `61 99999-1234` | Evidência recebida, mantida em `RegistroBruto.dados_originais` e no arquivo original |
| Dado tratado em E.164 | `+5561999991234` | Valor canônico persistido em `ClienteTratado.telefone`, quando a normalização é válida e inequívoca |
| Apresentação nacional | `(61) 99999-1234` | Leitura nas telas, calculada sem salvar outra versão do telefone |

Para fixos, `+556133331234` aparece como `(61) 3333-1234`. Para outros países,
`+442083661177` aparece como `+44 20 8366 1177`, preservando o DDI na apresentação.
Um tratado inválido ou incompleto pode conter o texto após aparar espaços externos,
em vez de E.164. A apresentação mantém esse tratado e seus alertas; o bruto conserva
o valor lido. Arquivo original e JSON bruto são evidências distintas: os bytes
originais ficam no arquivo, e `RegistroBruto.dados_originais` guarda os campos
lidos pelos leitores, antes das regras de tratamento.

## Fundamentação e limites da validação

A Anatel é a referência brasileira: o país usa código 55, DDD de dois dígitos e,
nos serviços convencionais, assinante fixo STFC de oito dígitos ou móvel SMP de
nove. A página do nono dígito documenta o padrão `9XXXX-XXXX`. Esses comprimentos
não abrangem toda numeração especial: ver [TEL-01](referencias-bibliograficas.md#tel-01)
e [TEL-02](referencias-bibliograficas.md#tel-02).

A E.164 fundamenta a composição internacional e o limite de 15 dígitos,
excluídos prefixos de discagem. A string com `+` e sem máscara é a representação
gerada pela API utilizada; a máscara nacional não é uma correção exigida pelo
padrão: ver [TEL-03](referencias-bibliograficas.md#tel-03) e
[VAL-01](referencias-bibliograficas.md#val-01).

| Dimensão | O que o Primora verifica ou deixa de verificar |
|---|---|
| Validade estrutural | Gramática de entrada própria e interpretação por `parse()`. Conseguir interpretar não basta para aceitar o número |
| Compatibilidade com numeração atribuível | `is_valid_number()` verifica os padrões regionais dos metadados, incluindo comprimento e prefixos; não consulta a atribuição atual da linha |
| Existência real ou ativação | Não verificada: um padrão aceito não demonstra linha em serviço ou possibilidade de contato |
| Titularidade | Não verificada: nenhum resultado identifica o responsável pelo número |

A distinção entre padrões válidos, atribuição efetiva e contato é documentada
na [FAQ de libphonenumber — VAL-04](referencias-bibliograficas.md#val-04).
`is_possible_number()` é uma API de possibilidade por comprimento; o Primora
não a chama como etapa adicional. `phonenumbers` é o port Python utilizado;
o projeto Google não é uma segunda dependência importada pela aplicação.
Seus metadados podem mudar e sofrer atraso em relação aos planos oficiais;
não substituem a regulamentação da Anatel. Não há verificação por SMS,
WhatsApp, chamadas ou consulta de titularidade.

## Tratamento existente e políticas próprias do Primora

Em [normalization.py](../apps/etl/services/normalization.py), `_phone` usa
`_text` para aparar espaços externos. Nulos, texto vazio ou só espaços resultam
em `None`; tipo não textual gera `TIPO_INVALIDO` e tratado nulo. No texto restante,
aceita dígitos ASCII, `+` inicial opcional e os separadores `()`, ponto, espaço,
tabulação e hífen. Conteúdo desconhecido ou ramal não separado gera
`TELEFONE_FORMATO_INVALIDO`.

| Entrada após remover separadores permitidos | Interpretação implementada |
|---|---|
| Começa com `+` | Candidato internacional; `parse(candidate, None)` |
| Começa com `00` | Substitui esse prefixo por `+` como convenção de entrada |
| Começa com `55` e contém 12/13 dígitos | Acrescenta `+` como código de país explícito |
| Contém 10/11 dígitos e não começa com `0` | Usa região `BR` no parse e espera `+55` seguido dos mesmos dígitos |
| Outras combinações | Mantém o texto aparado e registra `TELEFONE_DDD_OU_TAMANHO` |

O resultado só é aceito quando `is_valid_number()` retorna verdadeiro **e**
`format_number(number, PhoneNumberFormat.E164)` coincide com o esperado.
Erro de parse, padrão inválido ou diferença nos dígitos gera `TELEFONE_INVALIDO`
e mantém o texto aparado. A linha não é excluída. A persistência em
[processing.py](../apps/etl/services/processing.py) mantém `ClienteTratado.telefone`
como texto anulável e registra original/tratado e validações.

Seleção dos separadores, região presumida, convenção `00`, comparação exata,
proibição de completar DDD/nono dígito, tratamento de ausências e auditoria são
políticas do Primora. Não são determinações atribuídas à Anatel ou à biblioteca.
O prefixo `00` aceito não implementa um plano geral de discagem com código de
seleção de prestadora. Preservar os dígitos pretendidos exige essas restrições
porque o parser da biblioteca é permissivo, conforme
[VAL-01](referencias-bibliograficas.md#val-01) e
[VAL-04](referencias-bibliograficas.md#val-04).

## Contrato do formatador

`apps/etl/presentation.py` fornece `format_phone(value)`, sem ORM, gravação ou rede.
O filtro `telefone_apresentacao`, registrado em `apps/etl/templatetags/etl_display.py`,
permite reutilizá-lo nos templates Django:

```django
{% load etl_display %}
{{ cliente.telefone|telefone_apresentacao }}
```

O formatador aceita como candidato apenas uma string E.164 canônica: sinal `+`,
primeiro dígito entre 1 e 9 e até 15 dígitos ASCII no total. Faz o parse sem região
padrão, verifica a validade pelos metadados locais e exige que a representação
E.164 produzida corresponda exatamente à entrada. Essa comparação evita exibir
uma correção implícita do parser como se fosse o valor armazenado.

Com região brasileira, utiliza `PhoneNumberFormat.NATIONAL`; nos demais números
válidos, utiliza `PhoneNumberFormat.INTERNATIONAL`. A documentação oficial
descreve o parse de E.164 sem região padrão, a validação separada e os formatos
de saída em [VAL-01](referencias-bibliograficas.md#val-01).

Entradas inválidas, incompletas, com ramais ou não canônicas são devolvidas sem
alteração, inclusive valores sem DDD. O formatador não transforma uma entrada
nacional em E.164 nem acrescenta nono dígito. `None` retorna string vazia; string
vazia continua vazia. O template decide como indicar ausência, mantendo o escape
HTML dos valores.

## Interface e persistência

A comparação e a auditoria aplicam o filtro somente ao telefone tratado. O valor
original mantém a representação bruta, com identificação própria. Quando o
tratado formatado difere do armazenado, a tela permite consultar explicitamente
o valor armazenado. O Admin apresenta os dois valores com rótulos distintos.

`normalization.py` continua responsável pelas regras de validação e produção de
E.164. `processing.py`, o modelo e os valores de `AlteracaoAuditada` conservam
o conteúdo técnico. Nenhuma migration, atualização de registros ou alteração de
versão das regras é necessária: snapshots históricos recebem a apresentação
na leitura e mantêm os dados persistidos. Logs, APIs e arquivos exportados não
recebem a máscara de apresentação.

## Verificação e limites

Os cenários de teste abrangem celular brasileiro com 11 dígitos nacionais, fixo
com 10, internacional válido, inválido, ausência de DDD, nulo/vazio, renderização
e escape dos templates, preservação do bruto/E.164/auditoria no banco e regressão
das regras de tratamento. A suíte completa usa o PostgreSQL de testes, conforme
o [roteiro do README](../README.md#testes-e-verificações).

Em 03/11/2026, a suíte completa passou com **520 testes**, incluindo 31 casos em
`tests/test_phone_presentation.py`, em 54,16 segundos, com Python 3.12.16,
Django 5.2.18 e PostgreSQL. Comando executado no PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp .tools/pytest-phone-full-20261103
```

Também passaram `manage.py check`, `manage.py makemigrations --check --dry-run`
(nenhuma alteração de modelo), `ruff check .`, `ruff format --check .` e
`git diff --check`. As regras de normalização permanecem em `2.0.1`.

A máscara depende dos metadados da versão instalada de `phonenumbers`;
atualizações futuras da dependência devem preservar os testes de regressão.
Validade de numeração não confirma titularidade, existência de uma linha ativa
ou possibilidade de contato. Valores históricos não canônicos permanecem
literais; a apresentação não executa migração ou nova normalização.

## Referências e conferência documental

As entradas bibliográficas completas estão centralizadas em
[TEL-01 — plano Anatel](referencias-bibliograficas.md#tel-01),
[TEL-02 — nono dígito](referencias-bibliograficas.md#tel-02),
[TEL-03 — ITU-T E.164](referencias-bibliograficas.md#tel-03),
[VAL-01 — phonenumbers](referencias-bibliograficas.md#val-01) e
[VAL-04 — libphonenumber](referencias-bibliograficas.md#val-04), sem duplicar
a referência da biblioteca neste documento.

`pyproject.toml` declara `phonenumbers>=9,<10`; `uv.lock` resolve `9.0.42`.
A API publicada consultada declara `8.13.17`: sua edição documental não muda
a versão do projeto. Fontes, datas e a pendência de acesso direto à Resolução
nº 749/2022 estão na [conferência de telefonia](referencias-bibliograficas.md#conferência-de-telefonia--03112026).

A revisão bibliográfica de 03/11/2026 confrontou estes contratos com
[test_normalization.py](../tests/test_normalization.py),
[test_phone_presentation.py](../tests/test_phone_presentation.py), filtro,
templates e Admin. Não executou novamente os testes; os 520 resultados acima
pertencem à implementação de apresentação já registrada.
