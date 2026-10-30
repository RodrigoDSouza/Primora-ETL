# Homologação da Etapa 2 — datas com mês textual inicial

**Data:** 29/10/2026 · **Branch:** `dev-rodrigo` · **Regras:** `2.0.1`

## Correção

As regras `2.0.0` classificavam datas como `Aug 18, 2022` como
`DATA_FORMATO_NAO_SUPORTADO`. A versão `2.0.1` reconhece explicitamente mês textual
inglês ou português antes do dia, com vírgula e ano de quatro dígitos.

| Entrada | Data tratada / apresentação |
|---|---|
| `Aug 18, 2022` | `2022-08-18` / `18/08/2022` |
| `Dec 24, 2023` | `2023-12-24` / `24/12/2023` |
| `jul 21, 2022` | `2022-07-21` / `21/07/2022` |

O parser usa correspondência da expressão inteira e um vocabulário local de meses,
sem `dateutil`, inferência de pandas ou configuração de locale do sistema.

## Formato explícito e limites

- Ordem: **mês textual, dia, vírgula, ano** (`Mês D[D], AAAA`).
- Meses ingleses e portugueses, abreviados ou completos; caixa é ignorada e a
  comparação de português aceita acentos. `Sep` e `Sept` são aliases explícitos.
- Um ponto após o mês é opcional; mês/dia são separados por espaço ou tabulação.
  Após a vírgula, espaço/tabulação são opcionais.
- Dia tem um ou dois dígitos ASCII; ano tem quatro. O calendário é validado com
  `datetime.date`, incluindo anos bissextos.
- Mês desconhecido, ausência da vírgula, ordinal (`18th`), ano de dois dígitos,
  dígitos Unicode e conteúdo adicional não são interpretados por aproximação.
- Datas impossíveis geram `DATA_INVALIDA`. Formatos não reconhecidos continuam
  gerando `DATA_FORMATO_NAO_SUPORTADO`.

ISO, `DD/MM/AAAA`, `DD-MM-AAAA`, dia/mês português textual e datetime ISO já
suportados permanecem disponíveis. Formatos numéricos brasileiros continuam usando
dia primeiro: `08/01/2022` é 8 de janeiro; `08/18/2022` não é reinterpretado
como data americana.

## Persistência e auditoria

Não houve mudança de modelos ou migration. A data tratada continua em `DateField`
e PostgreSQL `DATE`; a comparação apresenta `DD/MM/AAAA`.

O valor original permanece no `RegistroBruto` e no evento de auditoria, incluindo
espaços e caixa recebidos. Conversões bem-sucedidas do novo formato usam
`DATA_MES_NOME_INICIAL`, versão `2.0.1`; formatos anteriores mantêm
`DATA_FORMATO_EXPLICITO`, com a versão da execução atual. A auditoria serializa
o resultado em ISO e não substitui os eventos históricos.

## Conferência das oito datas da amostra

Existiam três uploads locais da amostra, com três snapshots de tratamento `2.0.0`.
A homologação utilizou o upload mais recente, de 47 registros.

- Execução anterior: `bc247800-9bcd-4ee8-9e23-fed911f557fa`.
- Nova execução explícita: `df685c5e-af02-459c-aec5-4204b5a711a9`.
- Arquivo: `859e6c8e-4c28-424f-8bc7-c5ac16a30f7f`.

| Verificação | Resultado |
|---|---:|
| Datas anteriormente não suportadas | 8 |
| Reconhecidas na nova execução | 8 de 8 |
| Datas inconsistentes na nova execução | 0 |
| Registros tratados / datas preenchidas | 47 / 47 |
| Eventos de auditoria | 247 |
| Resultados de validação por campo | 68, antes 76 |

CLI0008 conservou `Aug 18, 2022` no bruto; a nova data tratada é `18/08/2022`.
As oito conversões foram verificadas individualmente quanto a valor, alerta,
código/versão da auditoria e apresentação. O tipo físico `date` foi confirmado
no PostgreSQL. Os demais indicadores de qualidade permaneceram iguais.

Antes e depois do reprocessamento foram comparados hashes dos dados de todas as
execuções anteriores, clientes, auditorias, validações, arquivos e registros brutos.
**Os três snapshots anteriores permaneceram inalterados**, incluindo suas datas
nulas e métricas históricas. Os três arquivos originais também tiveram SHA-256
conferido. O arquivo original permanece privado; os testes usam registros
sintéticos com essas formas de data.

## Testes executados

**303 testes passaram em 38,32 segundos; zero falhas e zero ignorados.**

| Grupo | Resultado |
|---|---:|
| Regressão da Etapa 1 | 97 passaram |
| Normalizações e datas, incluindo vocabulário EN/PT e entradas inválidas | 170 passaram |
| Integração existente da Etapa 2 | 32 passaram |
| Novos testes de DATE, auditoria, apresentação e preservação de snapshot | 4 passaram |

Os testes novos usam dados sintéticos. Cobrem os três exemplos solicitados,
as oito formas encontradas na amostra, nomes/abreviações dos 12 meses nos dois
idiomas, calendários inválidos, ano bissexto, ordem numérica brasileira, original
intacto e auditoria. O teste integrado consulta `pg_typeof` e seleciona os snapshots
anterior e novo na interface.

Comando da suíte completa:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .tools/pytest-date-fix-full
```

## Arquivos e uso

- `apps/etl/services/normalization.py`: parser, código de auditoria e versão `2.0.1`.
- `apps/etl/services/reference_data.py`: vocabulário explícito EN/PT e versão `2.0.1`.
- `tests/test_normalization.py`: novos casos unitários e regressões de datas.
- `tests/test_month_first_dates.py`: persistência, auditoria e histórico.
- `README.md`, contrato e registro da Etapa 2: referências à correção; os números
  da entrega original `2.0.0` foram mantidos como históricos.

Na interface, abra **Consultar tratamento** e selecione a execução `2.0.1`.
Em outras importações, **Reprocessar** gera uma nova rodada sem modificar as
anteriores. Alternativa administrativa local:

```powershell
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --reprocessar
```

Nenhuma funcionalidade da Etapa 3, consulta externa, commit, push ou merge foi
incluída nesta correção.

## Fundamentação e origem das regras

Revisão documental de 30/10/2026; os 303 testes e os resultados de reprocessamento
acima são registros históricos, preservados sem nova execução nesta revisão.

- [Python datetime — PY-05](referencias-bibliograficas.md#py-05) fundamenta o tipo
  `date`, calendário e conversão ISO; [expressões regulares — PY-06](referencias-bibliograficas.md#py-06)
  fundamentam `fullmatch` e a restrição de dígitos.
- [Unicode — PY-07](referencias-bibliograficas.md#py-07) sustenta a comparação de
  nomes em `reference_data.py`; o vocabulário EN/PT é uma referência interna explícita.
- [PostgreSQL DATE — DB-02](referencias-bibliograficas.md#db-02) e
  [DateField — DJ-03](referencias-bibliograficas.md#dj-03) fundamentam a persistência;
  DD/MM/AAAA é escolha de apresentação do projeto, não formato interno do banco.
- A gramática `Mês D[D], AAAA`, a vírgula obrigatória, os aliases, a ordem brasileira
  e os códigos de auditoria são decisões internas nas regras `2.0.1`.
  A documentação Python não impõe esses formatos nem autoriza inferência ambígua.
- [test_month_first_dates.py](../tests/test_month_first_dates.py) relaciona
  conversão, tipo físico `date`, auditoria e preservação histórica; os mecanismos
  de teste são [pytest](referencias-bibliograficas.md#test-01) e
  [pytest-django](referencias-bibliograficas.md#test-02).
