# Relatório de Qualidade de Dados por Coluna e Execução

Base examinada: branch `dev/backend-rodrigo`, HEAD
`516d69442ecb66dfce2b08e9f412579fa2379189`. Este documento descreve as Entregas 1
(serviço) e 2 (CLI) já implementadas. A Entrega 3 acrescenta somente documentação.

## 1. Visão geral

O relatório reúne contagens por coluna para responder onde existem ausências,
ocorrências de validação e transformações **documentadas em um snapshot tratado**.
Evita contar manualmente os detalhes de cada registro e não atribui uma nota global
de qualidade. Seu resultado é um diagnóstico descritivo das evidências disponíveis,
não uma certificação de veracidade cadastral ou de cobertura de todas as regras.

| Camada lógica | Correspondência no projeto | Relação com o relatório |
| --- | --- | --- |
| Landing | Arquivo original privado e seus metadados em `ArquivoImportado` | Serve de contexto de propriedade; o relatório não abre o arquivo nem recalcula seu hash. |
| Bronze | `RegistroBruto.dados_originais` da execução de importação | Fonte das ausências na origem, por vínculo do tratado ao bruto. |
| Silver | `ClienteTratado`, `ResultadoValidacao` e `AlteracaoAuditada` | Snapshot e evidências que o relatório agrega. |
| Gold | Projeção lógica versionada de valores efetivos e elegibilidade | Não é chamada pelo relatório e não recebe alterações dele. |

São camadas lógicas adaptadas pelo Primora, sem exigir Databricks, lakehouse ou
outro armazenamento. A terminologia segue a ADR-007 e a referência conceitual
[PLAN-04](referencias-bibliograficas.md#plan-04).

O fluxo é: original → importação Bronze → tratamento Silver → diagnóstico do
snapshot; a revisão humana e a projeção Gold seguem seus próprios contratos.
O relatório consulta evidências persistidas: **não normaliza novamente, não aplica
decisões humanas e não calcula elegibilidade Gold**. Uma revisão pode tornar a Gold
elegível enquanto o relatório continua mostrando a ausência do snapshot original.
A [Gold](etapa-5b-gold.md) reavalia os valores efetivos; a
[exportação](etapa-5c-exportacao-gold.md) usa seu recorte e gera recibo próprio.
Diagnóstico, elegibilidade e exportabilidade são conceitos distintos.

Estado disponível: serviço Python reutilizável e comando Django. O módulo não
oferece endpoint REST de qualidade, dashboard, execução contínua ou IA.

## 2. Escopo e origem dos dados

### 2.1 Fontes e pré-condições

| Fonte | Uso efetivo |
| --- | --- |
| `ArquivoImportado.usuario` | Determina o proprietário autorizado da execução. |
| `ExecucaoETL` | Tipo, estado, origem, versão e quantidade declarada. `metricas` não substitui os agregados do relatório. |
| `ClienteTratado` | Universo de registros e valores persistidos no tratamento selecionado. |
| `RegistroBruto` | Origem associada a cada tratado, sem carregar colunas extras arbitrárias. |
| `ResultadoValidacao` | Campo, código, severidade e vínculo ao cliente/execução. Mensagens, `resultado` e `detalhes` livres não são publicados. |
| `AlteracaoAuditada` | Contagem de linhas de evidência e clientes afetados por campo, sem carregar valores anteriores/posteriores. |
| `ConsultaCEP` | A relação opcional deve pertencer à mesma execução; endereços e tentativas não são carregados pelo relatório. |

Modelos: [apps/etl/models.py](../apps/etl/models.py). Núcleo:
[quality_report.py](../apps/etl/services/quality_report.py), funções `_build()` e
`build_quality_report()`. Colunas: [readers/base.py](../apps/etl/services/readers/base.py),
constante `REQUIRED_COLUMNS`.

Somente execuções `tratamento` em `concluido` ou `concluido_com_alertas` são aceitas.
A importação de origem precisa estar concluída, no mesmo arquivo e proprietário.
O serviço confere quantidades, vínculos dos brutos, tratados, consultas e evidências,
além das severidades permitidas. O JSON bruto associado precisa ser objeto.
Inconsistência recusa o relatório inteiro, em vez de omitir silenciosamente linhas.

O usuário deve estar persistido e ativo, inclusive no banco. Staff, superusuário e
`etl.view_all_audit` não ampliam este escopo. Uma execução inexistente e uma execução
fora do proprietário têm a mesma resposta pública de indisponibilidade.

O original e os snapshots não são alterados. As ausências na origem referem-se ao
**Bronze persistido**, não a uma nova leitura dos bytes do arquivo. Os leitores já
podem serializar tipos e preencher uma chave ausente com `null`; o relatório não
reconstrói essa distinção nem verifica novamente o SHA-256 do original.

### 2.2 Colunas e versões

A ordem de `colunas` é a do contrato, independentemente da ordem do arquivo:

`id_cliente`, `razao_social`, `cnpj`, `telefone`, `email`, `bairro_informado`,
`cep`, `cidade`, `uf`, `data_cadastro`, `vendedor_responsavel`.

Cabeçalho obrigatório não significa valor obrigatoriamente preenchido em todas
as linhas. `bairro_agrupamento` é derivado e não integra os comparativos iniciais.

A versão própria do relatório é `qualidade_snapshot.1`. As versões históricas
reconhecidas exatamente por `KNOWN_VERSIONS` são `2.0.0`, `2.0.1`,
`3a.1+local2.0.1` e `3a.1+local2.0.1-2f`. Reconhecer a versão não certifica cobertura
nem equivale a suporte da Gold àquela versão. Sem reconhecimento, a versão publicada
é `null` e `versao_historica_reconhecida` é `false`; as contagens factuais continuam
possíveis se o snapshot for estruturalmente coerente. Não há aplicação de regras
atuais ao histórico nem inferência de autoria.

## 3. Dicionário dos indicadores

### 3.1 Convenções de contagem

Seja `T` o conjunto de clientes tratados coerentes da execução e `N = |T|`.
Um registro significa um `ClienteTratado`, não uma pessoa ou empresa única.
Uma ocorrência significa uma linha de evidência persistida. Uma regra é identificada
pelo código publicado e pela severidade no contexto do campo; não representa uma
lista de todas as regras que poderiam ter sido executadas.

Ausência é `value is None` ou string para a qual `value.strip()` é vazia.
Chave ausente no JSON bruto também resulta em ausência. `0`, `false`, objetos e
listas, inclusive vazios, não são ausência. Isso não os torna tipos válidos.
A existência de espaços invisíveis não é adivinhada: vale a semântica de `strip()`.

### 3.2 Envelope e identificação

| Chave exata | Definição, fonte e limite |
| --- | --- |
| `versao_relatorio` | Constante do serviço: `qualidade_snapshot.1`. |
| `escopo` | Constante `snapshot_tratado`; não representa valores efetivos revisados. |
| `execucao_id` | UUID da execução de tratamento, serializado como texto. |
| `execucao_origem_id` | UUID da importação de origem validada. |
| `versao_regras_execucao` | Versão persistida quando pertence ao catálogo; `null` caso contrário. Não é versão de regra individual. |
| `versao_historica_reconhecida` | Booleano de pertinência ao catálogo de versões; não é aprovação dos registros. |
| `cobertura` | Constante `ocorrencias_persistidas`; não certifica execução de todas as validações. |
| `total_registros` | `N`, obtido de `ClienteTratado` e confrontado com brutos e totais declarados. Contagem absoluta, sem denominador. |
| `colunas` | Onze objetos na ordem de `REQUIRED_COLUMNS`. |
| `evidencias_fora_das_colunas` | Agregado de evidências cujo campo não está nessas onze colunas; detalhado abaixo. |

### 3.3 Indicadores de cada objeto em `colunas`

Para um campo `f`, todas as prevalências por registro têm como base `N`. O JSON
publica explicitamente `denominador` somente nos objetos de ausência; as demais
chaves abaixo são contagens, sem percentual ou taxa calculada.

| Chave exata | Fonte e regra de contagem | Interpretação e limites |
| --- | --- | --- |
| `campo` | Um nome permitido de `REQUIRED_COLUMNS`. | Não é um cabeçalho arbitrário extraído do arquivo. |
| `ausentes_origem.quantidade` | Número de tratados cujo bruto associado tem ausência em `f`. | Ausência na origem persistida; cada tratado conta no máximo uma vez. |
| `ausentes_origem.denominador` | `N`. | Base da contagem anterior; não significa quantidade avaliada por uma regra. |
| `ausentes_tratado.quantidade` | Número de tratados com ausência em `f`. | Pode incluir entrada incompatível convertida em nulo. Não mede apenas faltas na origem. |
| `ausentes_tratado.denominador` | `N`. | Base do snapshot tratado selecionado. |
| `tipos_incompativeis_registrados` | Clientes distintos com `ResultadoValidacao.campo=f` e `codigo_regra=TIPO_INVALIDO`. | Não reavalia tipos. Pode sobrepor-se a ausências no tratado e a erros/alertas; sem evidência, zero não prova compatibilidade. |
| `registros_com_erro` | Clientes distintos com validação de `f` e severidade `erro`. | Vários erros no campo não multiplicam o registro. Base `N`. |
| `registros_com_alerta` | Clientes distintos com validação de `f` e severidade `alerta`. | Pode incluir os mesmos clientes que a contagem de erros. Base `N`. |
| `registros_com_erro_ou_alerta` | Clientes distintos na união dessas duas severidades em `f`. | Não é a soma das contagens anteriores. Base `N`. |
| `alteracoes_automaticas.eventos` | Quantidade de linhas de `AlteracaoAuditada` para `f` na execução. | Evento aqui é evidência de alteração, não `EventoAuditoria`; múltiplas alterações contam separadamente. |
| `alteracoes_automaticas.registros` | Clientes distintos com pelo menos uma dessas alterações. | Base `N`; conversão de tipo também pode ser alteração, mesmo com representação JSON igual. Não garante correção ou validade. |
| `duplicidades_identificadas.aplicavel` | `true` somente para `id_cliente` e `email`. | Indica os campos cobertos pelo contador de achados, não cobertura histórica comprovada. |
| `duplicidades_identificadas.registros` | Clientes distintos com `ID_DUPLICADO` no campo ID ou `EMAIL_DUPLICADO` no campo e-mail. Nos demais campos, `null`. | Base `N` quando aplicável. Conta linhas envolvidas, não grupos nem entidades; não recalcula duplicidades ou elimina registros. |
| `nao_avaliados.quantidade` | Sempre `null` nesta versão. | Não se consegue derivar a quantidade de não avaliados pela ausência de ocorrências, inclusive em versões reconhecidas ou snapshot vazio. |
| `nao_avaliados.motivo` | Constante `cobertura_nao_persistida`. | Não existem comprovantes individuais de execução/aprovação para todas as regras. |
| `regras` | Grupos de validações por campo publicado, código publicado e severidade persistida. | Pode conter `info`, que não entra nos contadores de erro/alerta. Nenhuma severidade é atualizada pela política Gold. |

### 3.4 Objetos de `regras` e evidências fora das colunas

| Chave exata | Fonte e contagem | Limite |
| --- | --- | --- |
| `regras[].codigo` | `codigo_regra` quando está em `VALIDATION_CODES`; caso contrário, `REGRA_NAO_PUBLICADA`. | Código não publicado não é refletido como identificador privado. |
| `regras[].severidade` | Severidade persistida: `erro`, `alerta` ou `info`. | Severidade incompatível recusa o relatório por integridade. |
| `regras[].ocorrencias` | Quantidade de validações no grupo. | É contagem de evidências, não de tentativas nem de regras avaliadas com sucesso. |
| `regras[].registros` | Clientes distintos no mesmo grupo. | Base `N`. Vários códigos desconhecidos podem ser agrupados no mesmo código público: ocorrências podem exceder registros. |
| `evidencias_fora_das_colunas.validacoes` | Quantidade de validações cujo campo está fora das onze colunas. | Não é contagem de clientes distintos; os nomes desses campos não são publicados. |
| `evidencias_fora_das_colunas.alteracoes` | Quantidade de alterações cujo campo está fora das onze colunas. | Inclui, por exemplo, a derivação de `bairro_agrupamento`. Não é automaticamente indício de erro. |

Um código desconhecido **em campo permitido** continua no objeto daquele campo,
agrupado como `REGRA_NAO_PUBLICADA`; não é deslocado para
`evidencias_fora_das_colunas`. `CAMPO_NAO_PUBLICADO` é um agrupamento SQL interno,
não uma coluna adicional publicada.

As listas de regras são ordenadas por código/severidade. As agregações independentes
evitam o produto entre alterações e validações do mesmo cliente. Um cliente com
dois erros e um alerta no mesmo campo contribui uma vez para cada contagem de
registros e uma vez para a união; suas ocorrências continuam separadas por regra.
Também não se somam os campos como se fossem clientes distintos.

Uma execução vazia coerente publica contagens zero e denominadores zero. Não há
percentuais publicados, e a razão sobre zero é indefinida. `null` de cobertura ou
de duplicidade não aplicável não deve ser convertido em zero. Isso não altera a
recusa de arquivos vazios pelos leitores de importação.

## 4. Estrutura JSON

Exemplo **inteiramente sintético**, construído em memória para ilustrar o contrato,
sem leitura do banco e sem valores cadastrais. Os UUIDs não identificam execuções
reais. O cenário supõe dois tratados coerentes, um CNPJ ausente no bruto e no
tratado, duas linhas com achado persistido de e-mail repetido, duas conversões de
data auditadas e duas derivações de `bairro_agrupamento` fora das colunas iniciais.
O exemplo contém as onze colunas e todas as chaves reais; não representa uma nova
execução ou uma evidência de homologação.

```json
{
  "versao_relatorio": "qualidade_snapshot.1",
  "escopo": "snapshot_tratado",
  "execucao_id": "11111111-1111-4111-8111-111111111111",
  "execucao_origem_id": "22222222-2222-4222-8222-222222222222",
  "versao_regras_execucao": "2.0.1",
  "versao_historica_reconhecida": true,
  "cobertura": "ocorrencias_persistidas",
  "total_registros": 2,
  "colunas": [
    {
      "campo": "id_cliente",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": true, "registros": 0},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "razao_social",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "cnpj",
      "ausentes_origem": {"quantidade": 1, "denominador": 2},
      "ausentes_tratado": {"quantidade": 1, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 1,
      "registros_com_erro_ou_alerta": 1,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": [{"codigo": "CNPJ_AUSENTE", "severidade": "alerta", "ocorrencias": 1, "registros": 1}]
    },
    {
      "campo": "telefone",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "email",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 2,
      "registros_com_erro_ou_alerta": 2,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": true, "registros": 2},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": [{"codigo": "EMAIL_DUPLICADO", "severidade": "alerta", "ocorrencias": 2, "registros": 2}]
    },
    {
      "campo": "bairro_informado",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "cep",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "cidade",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "uf",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "data_cadastro",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 2, "registros": 2},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    },
    {
      "campo": "vendedor_responsavel",
      "ausentes_origem": {"quantidade": 0, "denominador": 2},
      "ausentes_tratado": {"quantidade": 0, "denominador": 2},
      "tipos_incompativeis_registrados": 0,
      "registros_com_erro": 0,
      "registros_com_alerta": 0,
      "registros_com_erro_ou_alerta": 0,
      "alteracoes_automaticas": {"eventos": 0, "registros": 0},
      "duplicidades_identificadas": {"aplicavel": false, "registros": null},
      "nao_avaliados": {"quantidade": null, "motivo": "cobertura_nao_persistida"},
      "regras": []
    }
  ],
  "evidencias_fora_das_colunas": {"validacoes": 0, "alteracoes": 2}
}
```

As duas linhas com alerta de e-mail já incluem a linha com CNPJ ausente. Somar
os alertas de campos produziria três, embora o total de registros seja dois.
O exemplo não oferece nota, percentual, classificação de elegibilidade ou valores
que permitam reconstruir os cadastros.

## 5. Manual de utilização

### 5.1 Pré-requisitos e parâmetros

Utilizar a raiz do projeto, com Python/Django e dependências do ambiente já
preparados conforme o [README](../README.md). O PostgreSQL e seu schema existente
devem estar disponíveis, com permissão operacional para as leituras necessárias.
O relatório não instala dependências nem executa migrations.

O operador precisa estar autorizado a consultar aquele proprietário e já conhecer
seu ID e o UUID de seu tratamento concluído. O comando não procura automaticamente
o dono da execução nem oferece consulta global.

```text
uv run python manage.py relatorio_qualidade --execucao UUID --proprietario-id ID
```

Substituir `UUID` e `ID` por identificadores autorizados do ambiente; os UUIDs do
exemplo JSON são somente ilustrativos.

| Parâmetro | Validação |
| --- | --- |
| `--execucao` | Obrigatório; formato reconhecido por `uuid.UUID`. Precisa identificar um tratamento aceito pelo serviço. |
| `--proprietario-id` | Obrigatório; inteiro positivo até `2**63 - 1`. Texto exige de 1 a 19 dígitos ASCII, sem sinal ou espaços; zeros iniciais são aceitos. O usuário precisa existir e estar ativo. |

Zero, negativos, decimais, texto incompatível e opções desconhecidas são recusados.
Os dois formatos são validados antes das consultas do comando. O validador e
`handle()` conferem o intervalo de inteiros Python antes de convertê-los para texto,
inclusive para números arbitrariamente grandes. O próprio Django pode converter
kwargs de `call_command()` antes do parser: esse comportamento do framework não foi
alterado. Não há opção para todos os proprietários ou ampliação por staff/superusuário.

**O ID do proprietário estabelece escopo, mas não autentica o operador do terminal.**
O acesso ao terminal e às credenciais do banco deve ser controlado externamente;
escolher um ID não concede autorização organizacional para consultar outra pessoa.
Esse parâmetro não equivale a login, sessão ou delegação administrativa.

### 5.2 Saída, erros e consumo seguro

Em sucesso, o comando Django emite um único JSON em stdout, com chaves ordenadas,
indentação de dois espaços, newline final e rejeição de números não finitos.
O conteúdo é serializado integralmente antes da emissão; há uma escrita e flush
explícito. Não há banner do comando, mensagem de migrations ou check automático:
`manage.py check` é uma verificação separada do ambiente. `--help` é uma operação
informativa normal do Django, não a emissão de um relatório JSON.

| Situação da CLI | Saída |
| --- | --- |
| Relatório emitido e flush concluído | Código 0; JSON em stdout. |
| Erro tratado do proprietário, serviço, serialização ou saída | `CommandError` sanitizado em stderr e código 1. |
| Erro de parsing na CLI | Uso/mensagem sanitizada em stderr e código 2 do parser. |
| `KeyboardInterrupt` ou `SystemExit` externo | Propaga conforme o runtime; não é convertido em sucesso nem em `CommandError`. |

As mensagens públicas incluem `Proprietário indisponível.`,
`Execução indisponível para este proprietário.` e
`Não foi possível concluir o relatório de qualidade.`. Erros conhecidos do serviço
usam o catálogo `ERRORS`, nunca o texto livre da exceção recebida. Falhas anteriores
ao processamento do comando, como inicialização inválida do Django, continuam
sujeitas ao runtime/framework. Mensagens próprias do executador `uv` não devem ser
mescladas ao documento JSON.

Na interface Python, `call_command()` mantém o padrão Django: levanta `CommandError`;
a escrita em stderr/status de processo é responsabilidade de `run_from_argv()` na
CLI. Não interpretar um teste programático sem stderr como falha desse contrato.

Para um consumo PowerShell, definir `$execucaoId` e `$proprietarioId` com os
identificadores que o operador está autorizado a consultar e executar:

```powershell
$saida = & uv run python manage.py relatorio_qualidade --execucao $execucaoId --proprietario-id $proprietarioId
$codigo = $LASTEXITCODE
if ($codigo -ne 0) {
    throw "Relatório não concluído; descarte a saída recebida."
}
$relatorio = ($saida -join [Environment]::NewLine) | ConvertFrom-Json
```

Não usar `2>&1` para juntar erros ao JSON. Verificar o código **antes** de interpretar
ou publicar a saída. Pode haver prefixo já emitido ou até JSON completo quando o
flush falha; um documento parseável sozinho não comprova sucesso. O comando não
repete a escrita nem recupera bytes enviados. A codificação do stream é a do ambiente;
consumidores devem configurar/decodificar UTF-8 de forma compatível. Os testes em
subprocessos fixam `PYTHONIOENCODING=utf-8`; não comprovam todos os terminais possíveis.

## 6. Arquitetura e segurança

O [serviço](../apps/etl/services/quality_report.py) expõe
`build_quality_report(execucao_id=..., user=...)` e retorna dicionário JSON-safe.
A [CLI](../apps/etl/management/commands/relatorio_qualidade.py) valida argumentos,
resolve o proprietário carregando apenas PK e `is_active`, delega uma vez ao serviço
e serializa a resposta. Não duplica o cálculo nem autentica uma sessão.

O núcleo usa exclusivamente o alias de conexão `default` e PostgreSQL. Recusa
transação externa ou autocommit já desabilitado. Em sua transação própria, define
`REPEATABLE READ, READ ONLY` antes da primeira consulta. Autorização e contagens do
serviço observam o mesmo recorte; a resolução inicial do usuário pela CLI é um SELECT
anterior, e o núcleo confirma novamente o estado ativo. Não há `SELECT FOR UPDATE`.
Leituras normais ainda adquirem os locks usuais do PostgreSQL; não se promete ausência
absoluta de locks. `READ ONLY` impede escritas persistentes nas tabelas consultadas, sem tornar os dados
imutáveis contra outras conexões ou privilégios administrativos.

Validações e alterações são agregadas separadamente, com registros distintos onde
apropriado. A projeção principal seleciona somente os onze campos tratados e as
onze chaves correspondentes do JSON bruto. Usa cursor com `BATCH_SIZE=500`;
não materializa o lote inteiro em pandas. Os grupos de saída ficam limitados pelos
catálogos publicados. O serviço recusa `DISABLE_SERVER_SIDE_CURSORS` ativo antes das
consultas do relatório, pois o Django pode materializar o iterador sem esses cursores.
Lote de 500 não significa teto de 500 registros, orçamento de bytes ou garantia de RSS.

Não são criadas tabelas, migrations, snapshots, métricas persistidas, eventos ou
arquivos de relatório. Não há chamada a ViaCEP, BrasilAPI ou outras APIs externas;
há somente consultas ao PostgreSQL configurado. Originais,
Bronze, tratados, decisões e trilha de auditoria são preservados. O resultado não
publica mensagens livres, valores cadastrais, nomes de usuários, credenciais,
metadados, endereços de APIs ou versões desconhecidas arbitrárias. Agregados também
exigem controle de acesso; a restrição por proprietário não é anonimização universal.

Falhas de banco são sanitizadas e não retornam dicionário parcial. A CLI controla
falhas de serialização, escrita/codificação e flush (`OSError`/`ValueError`, incluindo
`UnicodeError`). `KeyboardInterrupt` e `SystemExit` continuam propagando.
Para falha operacional no stdout real da CLI, o helper tenta redirecionar somente
o descritor 1 para `os.devnull`, evitando nova falha do buffer no encerramento do
processo. Não altera sinais do processo nem redireciona/fecha streams de biblioteca
fornecidos pelo chamador. A limpeza é best effort: não pode desfazer bytes, garantir
recursos indisponíveis do sistema operacional ou confirmar a recepção pelo consumidor.

## 7. Testes e evidências

Fontes primárias: [test_quality_report.py](../tests/test_quality_report.py) e
[test_quality_report_command.py](../tests/test_quality_report_command.py).

| Conjunto inspecionado | Comportamentos efetivamente verificados pelos testes |
| --- | --- |
| Núcleo de qualidade | Ausência sem confundir tipos, chaves JSON projetadas, registros distintos, múltiplas ocorrências, sobreposição de severidades e alterações múltiplas. |
| Históricos e integridade | Versões conhecidas/desconhecidas, cobertura nula, códigos privados agrupados, snapshot vazio, estados recusados e vínculos inconsistentes. |
| Autorização | Proprietário persistido/ativo, usuário desativado no banco e ausência de exceções para staff, superusuário ou auditor global. |
| PostgreSQL | Modos transacionais reais, recusa de transação externa, bloqueio de escrita acidental, concorrência intercalada e restauração da conexão. |
| Cursor e consultas | Volumes de 1, 9 e 501 registros; até dez consultas de negócio do núcleo, contando SELECT e DECLARE; uma projeção de 22 campos permitidos. FETCH/controle transacional não são esse orçamento de consultas. |
| Interrupção de leitura | Cursor real invalidado após lote processado, FETCH com SQLSTATE 34000, fechamento, ausência em `pg_cursors`, erro sanitizado e preservação de interrupção externa. |
| CLI | Validação antes das consultas, chamada ao serviço, JSON determinístico, proprietário inexistente/inativo, execução inexistente/de terceiros/inconsistente e falhas técnicas/de serialização. |
| Saída CLI | Writers controlados antes/depois de prefixo, flush, codificação, streams fechados, ausência de retry e propagação de interrupções; subprocessos reais para sucesso/erros, pipe fechado e descritor fechado. |
| Preservação | Comparação de tabelas ETL, decisões humanas, projeções/referências/hashes Gold e schema OpenAPI antes/depois das consultas. |

A última execução completa **informada para as entregas implementadas** aprovou
1.557 testes, incluindo 68 casos do núcleo e 96 do comando. Essas contagens se
sobrepõem: os específicos integram a suíte e não devem ser somados ao total.
Os números não são um benchmark nem prova de homologação em produção.

**Nesta etapa documental não foram executados pytest, Django check, migrations,
comandos de relatório contra banco ou testes PostgreSQL.** A validação desta etapa
é documental/estática: confronto com código, conferência do JSON e de links, escopo
Git e whitespace. O exemplo foi construído em memória, sem consultas. Não há nova
medição de latência, memória, carga, navegador ou implantação.

## 8. Limitações e evolução

- Contagens descrevem o snapshot e suas ocorrências, não a realidade cadastral nem
  aprovação universal. Nenhuma taxa global ou score é publicado.
- Não há contagem geral demonstrável de não avaliados; a avaliação postal detalhada
  não foi acrescentada nesta versão.
- Não há diagnóstico de exportabilidade: a Gold e os exportadores têm políticas
  próprias. O relatório não garante download bem-sucedido.
- Não há recálculo de duplicidades, agrupamento de empresas por CNPJ, aplicação de
  revisão humana, comparação automática entre execuções ou monitoramento contínuo.
- Campos derivados e extras ficam fora dos onze comparativos; só suas evidências
  fora do catálogo de campos entram no resumo. Valores extras não são publicados.
- A consistência vale dentro de cada chamada. Sem garantias adicionais contra
  alterações privilegiadas no banco, o UUID sozinho não fixa eternamente o conteúdo.
  Não há hash próprio, recibo ou horário variável de geração neste contrato.
- Transações longas podem reter versões MVCC; a leitura em lotes não substitui
  medição de capacidade nem homologação de concorrência/carga do ambiente.
- O módulo de qualidade não entrega endpoint REST, dashboard ou IA. Evoluções
  possíveis dependem de decisão, contrato, autorização e testes próprios; não há
  promessa de entrega dessas funcionalidades nesta documentação.

### Observações para revisão documental geral posterior

O README conserva instruções históricas de branch `dev-rodrigo`, marcos/contagens
de etapas antigas e afirmações de APIs Gold/exportação ainda futuras. O código
atual já contém essas rotas em [apps/api/urls.py](../apps/api/urls.py), documentadas
no [Backend 04](backend-04-gold-exportacoes.md). As Etapas 5B/5C também preservam
contratos e contexto de suas datas, anteriores aos adaptadores REST. Essas notas
não reclassificam o relatório como endpoint e não alteram documentos dos demais
integrantes. A atualização pontual do README nesta entrega limita-se à visão geral
da funcionalidade e ao link técnico; a consolidação histórica fica para outra revisão.

## 9. Fundamentação técnica e acadêmica

As fontes abaixo já existem no projeto e foram conferidas quanto à pertinência
para este texto. Não foram reconsultadas externamente nesta etapa. As datas de
acesso e versões bibliográficas são as dos registros originais, não novas visitas.

| Fonte existente | Pertinência e limite da fundamentação |
| --- | --- |
| [Decisões técnicas: ADRs 001, 002, 007, 008, 012, 016 e 017](decisoes-tecnicas.md) | Propriedade, determinismo, camadas lógicas, preservação, contrato de onze colunas, separação das evidências e adaptadores. Os estados históricos das ADRs não substituem o código atual. |
| [DJ-01 — autenticação Django](referencias-bibliograficas.md#dj-01) | Distinção entre identidade de usuário, permissões e escopo; informar ID na CLI não autentica seu operador. |
| [DJ-02 — consultas ORM](referencias-bibliograficas.md#dj-02) | Filtros, projeções e consultas. A definição dos indicadores e sua política de contagem são internas. |
| [DJ-03 — campos de modelos](referencias-bibliograficas.md#dj-03) e [DB-01 — JSONB](referencias-bibliograficas.md#db-01) | Representação persistida e vínculos; JSONB não conserva os bytes/formatação do arquivo original. |
| [DJ-04 — transações](referencias-bibliograficas.md#dj-04) e [DB-03 — psycopg](referencias-bibliograficas.md#db-03) | Mecanismos transacionais e driver; os modos reais, cursores e restauração usados aqui são evidenciados pelos testes do núcleo e pelo código instalado. |
| [PLAN-04 — arquitetura Medallion](referencias-bibliograficas.md#plan-04) | Inspiração conceitual da separação Bronze/Silver/Gold, sem afirmar adoção de Databricks ou requisitos de um lakehouse. |
| [TEST-01 — pytest](referencias-bibliograficas.md#test-01) e [TEST-02 — pytest-django](referencias-bibliograficas.md#test-02) | Parametrização, fixtures e testes transacionais em banco separado. Não conferem, por si, certificação estatística ou capacidade de produção. |

O dicionário deste documento é o contrato interno de medição: nomes, numeradores,
denominadores e limitações são definidos pelo código e seus testes. As referências
sustentam os mecanismos empregados; não impõem pesos, nota global ou uma norma de
qualidade que o Primora não implementou.
