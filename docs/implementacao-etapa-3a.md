# Registro de implementação — Etapa 3A

> **Registro histórico — entrega de 03/11/2026.** Resultados, homologações pendentes e situação das migrations abaixo referem-se àquela entrega, sem nova verificação operacional nesta revisão documental. A [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) planejam a transição para DRF/Angular, reutilizando esta integração e suas regras.

**Data:** 03/11/2026 · **Escopo:** ViaCEP e BrasilAPI CEP V2.

A Etapa 3A acrescenta consulta postal e enriquecimento conservador ao tratamento
existente. A normalização local continua nas regras `2.0.1`; o perfil externo
é identificado separadamente como `3a.1+local2.0.1` (sufixo `-2f` no cotejo
explícito de fontes). Os dados brutos, o arquivo e
os resultados das execuções anteriores são preservados. IBGE, aprovação/rejeição
humana e dashboard Gold permanecem fora desta entrega.

## Arquitetura e arquivos

- `apps/etl/services/cep/clients.py`: clientes ViaCEP/BrasilAPI, contrato interno
  de endereço/tentativa e transporte HTTP injetável.
- `apps/etl/services/cep/lookup.py`: política de habilitação, fallback, comparação
  de fontes, cache por execução e limites.
- `apps/etl/services/cep/__init__.py`: pacote da integração isolada.
- `apps/etl/services/cep_enrichment.py`: aplica decisões depois da normalização local,
  mantendo o pandas e as views sem requisições HTTP.
- `apps/etl/services/normalization.py`: `Issue.details` com padrão de dicionário
  vazio, para transportar decisões estruturadas; regras locais e versão preservadas.
- `apps/etl/services/processing.py`: seleciona o perfil, preserva idempotência,
  persiste evidências, decisões, alterações e métricas por execução.
- `apps/etl/models.py`, migration aditiva `0003_consultas_cep` e Admin: inspeção das evidências.
- `config/settings.py`, `.env.example` e comando `tratar_importacao`: configuração
  e ativação explícita.
- `templates/base.html`, `templates/core/home.html` e templates de detalhe/tratamento:
  textos de escopo e consulta das evidências, mantendo Django Templates/HTML/CSS.
- `docs/contrato-importacao-arquivos.md`, README, especificação CEP, ADRs e
  bibliografia: estado atualizado da Etapa 3A.
- `tests/test_cep_lookup.py`, `test_cep_processing.py` e `test_cep_migration.py`:
  respostas e falhas simuladas, sem internet.

O plano técnico apresentado antes das alterações previa clientes isolados,
orquestração após a normalização, ativação administrativa controlada e migration
aditiva de evidências. Essa estrutura foi mantida na implementação.

O transporte usa `urllib.request`/`urllib.error` da biblioteca padrão Python 3.12,
com HTTPS e validação TLS padrão, timeout, leitura limitada a 32 KiB e bloqueio
de redirecionamento. Não há retries automáticos nem dependência HTTP adicional.
Somente o CEP de oito dígitos ASCII é inserido nas URLs fixas dos provedores;
CNPJ, nome, e-mail, telefone e outros campos cadastrais não são enviados.
A [documentação de urllib](https://docs.python.org/3.12/library/urllib.request.html)
fundamenta o mecanismo HTTP; os limites são decisões internas do Primora.

## Ativação e limites

As consultas vêm desabilitadas. O administrador precisa configurar
`ETL_CEP_ENABLED=True` e usar `--consultar-cep`. As telas web e o comando sem essa
opção continuam locais, mesmo quando a variável está habilitada.

| Variável | Padrão | Limite da política |
|---|---:|---|
| `ETL_CEP_ENABLED` | `False` | Habilitação explícita |
| `ETL_CEP_TIMEOUT` | `3` | Mais de zero e até 10 segundos por operação bloqueante |
| `ETL_CEP_MAX_CEPS` | `5` | De 1 a 50 CEPs distintos por execução |
| `ETL_CEP_MAX_REQUESTS` | `10` | De 1 a 100 chamadas, incluindo fallback/cotejo |
| `ETL_CEP_BUDGET_SECONDS` | `30` | Mais de zero e até 120 segundos para iniciar chamadas |
| `ETL_CEP_INTERVAL_SECONDS` | `1` | Intervalo mínimo de 1 segundo entre chamadas |

O orçamento impede iniciar novas chamadas quando esgotado; o timeout do cliente
incide sobre operações bloqueantes e não constitui garantia rígida de duração
total incluindo DNS. O processamento continua síncrono e conserva o lock e a
transação existentes durante o tratamento. Os padrões pequenos reduzem o impacto;
uma fila de processamento e coordenação de limites entre processos ficam pendentes.

O [ViaCEP](https://viacep.com.br/) alerta sobre bloqueio por validação massiva de
bases. Os tetos do Primora não são autorização do provedor para varreduras.
O cache vale apenas para uma execução; não há cache compartilhado ou entre rodadas.
Ao atingir um limite, o cadastro continua tratado localmente e recebe a pendência
correspondente, sem exclusão de linhas.

## Consulta e interpretação

O serviço recebe o CEP já normalizado, preservando zeros. Clientes e orquestrador
também recusam valores diferentes de oito dígitos ASCII, ausentes ou zerados.

ViaCEP é consultado primeiro. Falha técnica, não encontrado, dados de bairro
incompletos ou genéricos permitem uma chamada à BrasilAPI. Com
`--verificar-fontes`, o cotejo também é solicitado para uma resposta completa,
sujeito ao orçamento; essa opção exige `--consultar-cep`.
No cotejo explícito, limite que impede a segunda tentativa gera `limite_consulta`;
qualquer fonte indisponível/inválida gera `consulta_indisponivel`. Nenhum desses casos
autoriza preencher o bairro, mesmo com a primeira resposta completa.
No fallback padrão, uma resposta válida da BrasilAPI após falha do ViaCEP pode
ser utilizada quando cumprir as demais regras de enriquecimento.

| Evidência | Tratamento |
|---|---|
| ViaCEP `erro: true` | Não encontrado naquela fonte; resultado distinto de indisponibilidade |
| Timeout, rede, HTTP inesperado, JSON incompatível ou campos essenciais inválidos | Indisponibilidade técnica, com código sanitizado |
| BrasilAPI HTTP 404 agregado (`service_error`) | Indisponibilidade com indicação de falha agregada; não comprova inexistência |
| Fontes encontradas com UF/cidade/bairro materialmente incompatíveis, ou encontrado × não encontrado | `fontes_divergentes`, sem escolher automaticamente |
| Bairro nulo/genérico | Evidência parcial; não autoriza preenchimento |
| CEP repetido | Reutiliza a mesma evidência e não realiza outro ciclo HTTP |

O [handler oficial BrasilAPI CEP V2](https://github.com/BrasilAPI/BrasilAPI/blob/master/pages/api/cep/v2/%5Bcep%5D.js)
mostra o erro agregado e a nulabilidade de bairro/logradouro. O
[OpenAPI oficial](https://github.com/BrasilAPI/BrasilAPI/blob/0c229b4e56d0c8f789e1162b6a71d6ea1d54fc8b/pages/docs/doc/cep.json)
descreve o contrato V2. O Primora valida os campos utilizados e ignora os extras;
coordenadas, fuso e códigos IBGE não são enriquecimento implementado nesta etapa.

## Decisões de enriquecimento

A consulta compara CEP, UF, cidade e bairro. UF e cidade existentes são preservadas;
as APIs não completam esses campos nesta entrega. A comparação textual ignora
acentos/caixa/espaços e usa somente equivalências locais aprovadas. Uma cidade do
DF diferente de Brasília não é automaticamente convertida em Brasília nem tratada
como prova de conflito municipal: a diferença exige revisão contextual.
Com ambas as UFs iguais a DF, cidade diferente da referência gera
`CEP_LOCALIDADE_DF_PENDENTE` no campo cidade, mantém `confirmado_api` para a
evidência postal e impede preenchimento automático do bairro.

O bairro só é preenchido quando todas as condições forem satisfeitas:

1. O valor bruto está ausente ou é texto vazio, e não um tipo inválido.
2. O CEP retornado coincide com o solicitado e não há divergência entre fontes.
3. A cidade e a UF do cadastro estão presentes e são coerentes com a resposta.
4. Há bairro específico e logradouro na evidência selecionada.

São genéricos, por política conservadora, valores como Centro, Zona Rural, nome
da própria cidade/UF e as regiões abrangentes Guará, Taguatinga e Águas Claras no
DF. A simples terminação numérica do CEP não define especificidade. Esse critério
é interno e não representa certificação postal ou administrativa.

Bairro existente nunca é substituído pelo retorno de API. Equivalência gera
validação; diferença material gera sugestão estruturada e alerta. Retorno genérico
compatível com o agrupamento valida parcialmente, preservando Guará I/II,
Taguatinga Norte/Sul e Norte/Sul (Águas Claras). Sem contexto suficiente ou
resposta específica, o valor é mantido e a pendência é registrada.

## Persistência, auditoria e compatibilidade

`ConsultaCEP` registra uma evidência por `(execucao, cep)`, com tentativas
normalizadas, fontes, horários, resultado e versão da regra. Não são armazenados
payload integral, mensagens arbitrárias do provedor nem dados pessoais do cadastro.
`consultado_em` fica nulo quando o limite impediu todas as tentativas; não se
registra um horário fictício de consulta que não aconteceu.
`ClienteTratado` recebe vínculo opcional à consulta reutilizada; clientes com o
mesmo CEP compartilham a evidência da própria execução.

`ResultadoValidacao.detalhes` armazena decisões e propostas sem fingir que foram
aplicadas. `AlteracaoAuditada` continua reservada às mudanças efetivas, com valor
original e tratado, regra, versão e horário. Consulta que confirma CEP sem mudar
o valor não gera alteração artificial. O preenchimento efetivo do bairro e a
derivação do agrupamento são auditados; ausências resolvidas deixam de produzir
o alerta local de bairro ausente.

A migration é aditiva: cria a tabela de consultas, adiciona a FK anulável ao
cliente e detalhes JSON com padrão vazio à validação, além dos estados novos de
CEP. Não reinterpreta execuções nem recalcula qualidade histórica. Registros antigos
continuam sem consulta e com os estados/versões originais. O perfil local mantém
o comportamento da Etapa 2; mudança de perfil ou nova consulta intencional deve
respeitar a política de reprocessamento explícito.

`ExecucaoETL.metricas["cep"]` registra configuração efetiva, requisições, CEPs
distintos, consultas com tentativas e bairros preenchidos. CEP confirmado pela API
não entra em `ceps_com_problemas`; os indicadores anteriores permanecem próprios
da execução que os produziu. Mudar entre perfil local/externo ou cotejo exige
`--reprocessar`; repetir o mesmo perfil concluído reutiliza o snapshot, sem HTTP.

Clientes, consultas, validações e alterações são persistidos na transação da nova
rodada. Falha de persistência desfaz os resultados parciais; requisições HTTP já
realizadas não podem ser desfeitas. Falha de provedor é evidência indisponível e
permite concluir o tratamento local com alerta.
Se houver rollback, a execução falha conserva em `metricas["cep"]` a configuração
e as contagens de requisições, CEPs e tentativas já realizadas, com zero bairros
persistidos. Consultas, clientes, validações e alterações parciais são desfeitos;
a página identifica o perfil externo também nessa falha.

## Testes e verificações

As verificações usam dados sintéticos e mocks de HTTP: CEP encontrado, não encontrado,
inválido/zerado sem rede, zeros iniciais, timeout/fallback, bairro nulo, divergências,
contexto geográfico, cache, limites, preservação de bruto/histórico, decisões e
auditoria. A suíte existente também passou no PostgreSQL temporário de testes.

**Resultado final em 03/11/2026: 489 testes passaram em 60,38 segundos, sem falhas
ou testes ignorados.**

| Grupo | Resultado |
|---|---:|
| Regressão existente das Etapas 1/2 | 303 passaram |
| Clientes, orquestração e limites de CEP | 142 passaram |
| Enriquecimento, persistência, auditoria, rollback e acesso | 43 passaram |
| Compatibilidade da migration com histórico | 1 passou |

Comando efetivamente executado, usando o Python 3.12 da `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .tools/pytest-stage3a-release
```

Django check, `makemigrations --check --dry-run` (sem alterações), Ruff check,
Ruff format (69 arquivos) e `git diff --check` passaram. Os registros históricos
das Etapas 1 e 2 foram preservados e não substituídos pelo resultado desta rodada.

```powershell
uv run pytest
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
git diff --check
```

Os testes automatizados não dependem de internet. Não houve consulta real de CEP
para homologar a implantação dos provedores, nem validação em produção.
A migration `0003_consultas_cep` foi exercitada no banco temporário de testes;
permanece **não aplicada ao banco de desenvolvimento** nesta entrega. Antes da
homologação manual, execute `migrate` conforme o roteiro abaixo.

## Roteiro de homologação real

1. Use ambiente local/homologação, PostgreSQL e arquivo sintético, com cópia dos
   identificadores das execuções anteriores para comparação.
2. Aplique `uv run python manage.py migrate` e mantenha os limites pequenos.
3. Configure `ETL_CEP_ENABLED=True` no `.env` privado. Importe poucos registros
   sintéticos, incluindo CEP repetido, bairro vazio e contexto divergente.
4. Execute `tratar_importacao UUID_DO_ARQUIVO --consultar-cep`. Caso já exista
   tratamento, acrescente `--reprocessar` para criar a rodada intencional.
5. Inspecione a nova execução, consultas no Admin, fontes/horários/códigos, sugestões
   e alterações; confira que arquivo, bruto e snapshots anteriores permanecem iguais.
6. Se necessário, repita com `--consultar-cep --verificar-fontes --reprocessar`,
   respeitando o limite e sem varrer a base. Registre divergências reais para revisão.
7. Volte `ETL_CEP_ENABLED=False` e confirme que o tratamento local continua disponível.
   Registre data, cenário, respostas normalizadas e limitações observadas.

Esse roteiro é uma pendência operacional, não uma afirmação de homologação
executada. Permanecem pendentes dimensionamento dos limites, política de uso em
escala, equivalências geográficas adicionais, cache entre execuções, fila,
aprovação/rejeição humana, IBGE, dashboard completo e hospedagem.
