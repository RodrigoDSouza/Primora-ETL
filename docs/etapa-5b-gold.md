# Etapa 5B — Projeção lógica Gold versionada

**Data:** 16/11/2026. **Branch:** `dev-rodrigo`. Implementação em
`apps/etl/services/gold.py`, sem tabelas, migrations, endpoints ou exportadores
novos. Mantém o trabalho local das Etapas 5A.1/5A.2 e seus contratos.

## Análise e responsabilidades

`ClienteTratado` é o snapshot automático, ligado ao `RegistroBruto` da importação
de origem. `ResultadoValidacao` preserva constatações e evidências; não representa
um estado de validação atualizado após revisão. `AlteracaoAuditada` registra
transformações automáticas e não deve ser reexecutada como lista de correções.
`PendenciaRevisao` e `DecisaoRevisao` acrescentam propostas/decisões sem atualizar
o tratado. A situação da pendência é operacional e pode mudar com a decisão.

Assim, Gold parte do snapshot selecionado, aplica decisões aprovadas válidas e
recalcula as regras locais sobre o **lote efetivo inteiro**, incluindo duplicidades.
As evidências postais persistidas são reavaliadas sem rede. As validações
históricas continuam intactas; a Gold não confunde sua presença com uma falha
ainda atual nem as descarta indiscriminadamente.

Há um cuidado com conversões: um valor incompatível pode ter virado `null` no
tratado. Revalidar apenas esse null ocultaria, por exemplo, `TIPO_INVALIDO` em
e-mail. Erros locais originais continuam bloqueantes quando o campo não recebeu
correção aprovada válida. Regras históricas desconhecidas não são resolvidas
implicitamente por uma alteração de outro campo.

## Política inicial `gold.1`

| Situação efetiva | Política |
|---|---|
| Qualquer ocorrência de severidade `erro` | Bloqueia. |
| Campo essencial ausente | Bloqueia: ID, razão social, CNPJ, CEP, UF, cidade, bairro e data. |
| `ID_DUPLICADO` no lote efetivo | Bloqueia todas as linhas envolvidas; nenhuma é excluída. |
| Pendência persistida sem decisão incluída no recorte | Obrigatória nesta política; bloqueia. |
| Decisão com evidência/contexto incompatível | Não aplicada; bloqueia a linha. |
| Conflito geográfico, localidade ou bairro ainda divergente | Bloqueia após reavaliação postal. |
| `EMAIL_DUPLICADO` | Alerta não bloqueante; repetição não prova duplicidade de clientes. |
| `BAIRRO_NAO_INFORMADO_API` | Alerta não bloqueante se o bairro local e os demais campos atendem às regras. |
| Consulta postal indisponível ou limitada | Alerta não bloqueante; não significa CEP inexistente. |
| CEP não encontrado ou fontes divergentes | Bloqueia. |
| Outro alerta, inclusive regra desconhecida | Bloqueia por padrão. |
| Informação (`info`) | Não bloqueia. |

Telefone, e-mail e vendedor vazios seguem as regras locais existentes, que não
exigem esses valores. Valores preenchidos tecnicamente inválidos continuam
bloqueantes. O contrato não acrescenta consulta cadastral de CNPJ, IBGE completo
ou deduplicação por CNPJ. A consulta postal não é obrigatória no perfil local;
um CEP de formato válido pode ser elegível com status
`formato_valido_nao_consultado`. Essas condições ficam explícitas na saída.

Uma rejeição não muda valores nem autoriza ignorar inconsistência: a ausência ou
divergência efetiva continua bloqueando. A revisão pode encerrar a pendência,
mas só as regras sobre os valores efetivos determinam elegibilidade. Aprovar um
bairro não remove erro matemático de CNPJ. As demais pendências em aberto também
continuam bloqueantes.

Uma mudança geográfica pode resolver o conflito original e revelar outro:
aprovar cidade/UF não autoriza aceitar um bairro ainda divergente. A revalidação
reutiliza as regras existentes em uma cópia de trabalho. Se elas identificarem
um novo preenchimento automático possível, Gold **não aplica esse preenchimento**:
mantém o campo ausente e registra `GOLD_PREENCHIMENTO_NAO_APLICADO`.

## Decisões aplicáveis

As decisões são lidas em ordem de `decidido_em`, depois UUID, igual ao serviço de
revisão. Para cada decisão, Gold verifica:

- Cliente, bruto, execução e validação pertencem ao mesmo snapshot autorizado.
- Contrato de revisão e versão local são suportados.
- Usuário e autoria do evento correspondem ao proprietário; evento registra a
  operação, resultado, entidade e execução corretos.
- Justificativa, proposta e evidência têm contrato válido.
- Proposta postal corresponde à consulta persistida e sua versão; proposta
  manual corresponde a uma ausência explicitamente suportada.
- Contexto anterior ainda corresponde aos campos e dependências geográficas.
- Valores aprovados e evidência de validação correspondem ao resultado dos
  validadores Python existentes, sem erros técnicos nos campos afetados.

Reutiliza helpers do serviço de revisão e `normalize_records`; não reimplementa
algoritmos de CNPJ, telefone, data ou normalização geográfica. Uma decisão inválida
não é aplicada e gera `GOLD_DECISAO_INAPLICAVEL`. Nenhuma linha some por esse motivo.

## Contrato Python

```python
from apps.etl.services.gold import project_gold

projection = project_gold(
    execucao_id=execucao_tratamento.pk,
    user=request.user,
    versao_politica="gold.1",
)

# Guardar essa referência junto ao futuro artefato de exportação:
reference = projection["referencia"]

# Reproduzir o mesmo recorte, mesmo após propostas/decisões posteriores:
same_projection = project_gold(
    execucao_id=execucao_tratamento.pk,
    user=request.user,
    versao_politica="gold.1",
    referencia=reference,
)
assert projection == same_projection
```

Argumentos são nomeados. Retorno é um `dict` composto por tipos JSON, sem lazy
querysets ou objetos Django. Datas efetivas usam ISO `AAAA-MM-DD`; IDs de execução,
pendência e decisão são strings UUID. Cliente/bruto e número de linha são inteiros.

O serviço exige usuário autenticado, persistido, ativo e proprietário do arquivo;
staff/superusuário não ampliam o acesso. Execução inexistente/fora do proprietário
gera `ExecucaoETL.DoesNotExist`; autenticação inválida gera `PermissionDenied`.
Execução de importação, tratamento não concluído, contagens/vínculos incoerentes,
versões/referência incompatíveis ou evidência estruturalmente inválida geram
`ValidationError`. O futuro adaptador REST deverá validar IDs e mapear esses erros.

O resultado inclui **todos** os registros, elegíveis ou não. Consumidores devem
examinar `elegivel` e apresentar contagens/motivos antes de selecionar registros
para publicação. Não interpretar `status_cnpj=valido` isoladamente como elegibilidade.

## Estrutura de saída e exemplos

Chaves superiores: `execucao_id`, `execucao_origem_id`, `arquivo_id`,
`versao_politica`, `referencia`, `registros`, `indicadores`, `sha256_projecao`.

Entrada ilustrativa: snapshot com `bairro_informado="Bairro informado"`, referência
postal `"Sé"` e demais campos válidos. Antes de decidir, a linha permanece na
saída com bloqueios `GOLD_PENDENCIA_ABERTA` e `BAIRRO_API_DIVERGENTE`.

Após aprovação válida, um registro fictício tem esta representação:

```json
{
  "cliente_id": 50,
  "registro_bruto_id": 40,
  "numero_linha": 1,
  "execucao_id": "22222222-2222-4222-8222-222222222222",
  "valores_snapshot": {
    "id_cliente": "00017",
    "razao_social": "Empresa Sintética",
    "cnpj": "12ABC34501DE35",
    "telefone": "+5511912345678",
    "email": "contato@example.com",
    "bairro_informado": "Bairro informado",
    "cep": "01001000",
    "cidade": "São Paulo",
    "uf": "SP",
    "data_cadastro": "2026-02-01",
    "vendedor_responsavel": "Pessoa de Teste",
    "bairro_agrupamento": "Bairro informado"
  },
  "valores_efetivos": {
    "id_cliente": "00017",
    "razao_social": "Empresa Sintética",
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
  "status_cep": "confirmado_api",
  "elegivel": true,
  "motivos_nao_elegibilidade": [],
  "ocorrencias": [
    {
      "campo": "bairro_informado",
      "codigo": "BAIRRO_API_EQUIVALENTE",
      "severidade": "info",
      "mensagem": "Bairro equivalente à referência postal; detalhe atual preservado.",
      "origem": "postal_reavaliado",
      "referencia_id": "10",
      "bloqueante": false
    },
    {
      "campo": "cep",
      "codigo": "CEP_CONSULTA_EXTERNA",
      "severidade": "info",
      "mensagem": "Resultado da consulta postal: confirmado_api. Existência postal não comprova o endereço do cliente.",
      "origem": "postal_reavaliado",
      "referencia_id": "10",
      "bloqueante": false
    }
  ],
  "pendencias": [{"id": "11111111-1111-4111-8111-111111111111", "situacao": "aprovada"}],
  "decisoes_aplicadas": ["33333333-3333-4333-8333-333333333333"],
  "decisoes_rejeitadas": []
}
```

Se o CNPJ efetivo fosse `11111111111111`, a aprovação de bairro seria preservada,
mas `elegivel=false`, `status_cnpj=verificador_invalido` e os motivos incluiriam
`CNPJ_SEQUENCIA_REPETIDA`. Na rejeição de bairro, os valores permaneceriam os do
snapshot e `BAIRRO_API_DIVERGENTE` continuaria bloqueante.

`ocorrencias` informa campo, código, severidade, mensagem, origem, referência e
`bloqueante`. `motivos_nao_elegibilidade` contém o subconjunto bloqueante. Origens:
`local_reavaliado`, `postal_reavaliado`, `historico_preservado`, `gold`. A lista é
ordenada para estabilidade. Não inclui caminhos privados ou bruto completo;
`registro_bruto_id` preserva o vínculo para consulta autorizada/auditoria.

## Indicadores

| Campo | Significado |
|---|---|
| `total_registros` | Todas as linhas do snapshot. |
| `elegiveis`, `nao_elegiveis` | Partição exata do total. |
| `registros_com_erros` | Linhas com ao menos uma ocorrência `erro`, inclusive inconsistência da revisão. |
| `registros_com_alertas` | Linhas com alerta, bloqueante ou não. |
| `pendencias_abertas` | Sem decisão incluída no recorte; não usa a situação atual mutável. |
| `decisoes_consideradas` | Todas as decisões selecionadas. |
| `decisoes_aprovadas_aplicadas` | Aprovações válidas efetivamente aplicadas. |
| `decisoes_rejeitadas` | Rejeições válidas; não alteram valores. |
| `decisoes_inaplicaveis` | Decisões recusadas por integridade/contrato/contexto. |
| `registros_bloqueados_por_codigo` | Quantidade de linhas afetadas por código, sem contar duas vezes o mesmo código na mesma linha. |

Esses indicadores são calculados em memória. `ExecucaoETL.metricas` e os
indicadores originais de processamento não são sobrescritos.

## Referência reproduzível

`referencia` contém: execução, versão da política, versão local (`2.0.1`),
contrato de revisão (`5a.1`), versões de pandas/phonenumbers/email-validator,
listas ordenadas de IDs de pendências/decisões, `sha256_base` e `sha256_revisoes`.

`sha256_base` identifica a execução, origem, brutos, tratados, validações e
consultas usados. `sha256_revisoes` identifica as propostas/decisões selecionadas
e seus eventos. Exclui a situação operacional mutável da pendência: seu estado
nesse recorte é reconstruído pelas decisões incluídas. `sha256_projecao` é o
SHA-256 do resultado sem esse próprio campo, em JSON canônico UTF-8, com chaves
ordenadas e separadores compactos, sem números não finitos.

Não há horário de geração variável no resultado. Mesmas evidências, recorte,
política e dependências produzem o mesmo resultado/hash. Novas propostas/decisões
não mudam uma referência anterior: elas são excluídas ao reproduzi-la. Evidência
alterada/indisponível, dependência diferente, IDs repetidos, referências de outro
snapshot ou versão desconhecida são recusados explicitamente. Hashes identificam
conteúdo; não são assinatura digital nem autorização.

A implementação suporta snapshots locais `2.0.1` e postais
`3a.1+local2.0.1`/`3a.1+local2.0.1-2f`. Outras versões exigem suporte deliberado
e testes; não se aplicam regras atuais silenciosamente a um snapshot desconhecido.

## Consistência, segurança e limites

Na captura, uma transação bloqueia os clientes selecionados em ordem de PK,
coordenando-se com os mesmos locks dos comandos de revisão. Depois lê todas as
evidências e decisões e materializa os dados. Não grava valores ou eventos. O
cálculo posterior usa os objetos capturados, sem rede e sem buscar novas decisões.
Assim, uma decisão que confirma depois da captura não é misturada à projeção.

As contagens e os IDs são conferidos contra a importação de origem. Ausência de
linhas ou vínculos entre snapshots/proprietários recusam a projeção inteira,
em vez de ocultar registros. Uma consulta postal ausente/incompatível gera motivo
de bloqueio, sem simular uma execução local que nunca usou aquela evidência.

O serviço materializa o lote limitado pelos limites de importação atuais. Não
tem cache, processamento distribuído ou paginação. Os locks duram a captura;
se o chamador já estiver em uma transação externa, duram até ela terminar.
Futuros adaptadores devem preferir chamar a projeção fora de transações de
gravação e não manter esses locks durante geração/download de arquivos.

A proteção de histórico segue os serviços existentes; SQL/ORM privilegiado fora
deles pode contorná-la. Reprodução exige conservar as evidências e as versões
de código/dependências. Um futuro exportador deverá persistir referência,
política e hash junto do artefato, sem necessidade de duplicar os cadastros agora.

## Testes e verificação

`tests/test_gold.py` cobre execução sem decisões; aprovação/rejeição; pendências;
erros perdidos na conversão para null; decisões adulteradas/incompatíveis;
geografia/agrupamento; preenchimento não autorizado; duplicidades; política de
alertas; regras desconhecidas; isolamento entre usuários e execuções;
reprocessamento; referência/hash/determinismo; indicadores; ausência de escrita
e rede; captura concorrente à revisão.

Verificações executadas em 16/11/2026:

| Verificação | Resultado |
|---|---|
| Primeira rodada Gold focada | 53 testes passaram em 26,63 s. |
| Suíte completa final | **845 testes passaram em 193,58 s**, incluindo 59 novos casos Gold. |
| `manage.py check` | Sem problemas. |
| `manage.py makemigrations --check --dry-run` | Nenhuma alteração detectada; nenhuma migration nova nesta etapa. |
| Ruff em `apps`, `config`, `tests` e `manage.py` | Sem problemas. |
| `ruff format --check` nos dois arquivos Python novos | Verificado. |
| `git diff --check` | Sem erros de whitespace. |
| Exemplo JSON do contrato | Parseado com sucesso. |

Uma rodada intermediária encontrou erro no dado sintético do teste de severidade
desconhecida: o texto excedia o `varchar(8)` existente, antes de alcançar o
comportamento Gold testado. O dado foi corrigido para um valor desconhecido dentro
do limite, sem alterar schema. A execução final completa acima inclui a correção
e os dois casos adicionais de integridade postal; a rodada com falha não foi
considerada aprovada.

Ambiente: Python 3.12.16, Django 5.2.18, pandas 2.3.3, phonenumbers 9.0.42,
email-validator 2.3.0 e PostgreSQL 16.15. Um cluster novo foi inicializado com os
binários já disponíveis em `.tools/stage5b-validation/pgdata`, somente em
`127.0.0.1:55453`, base/usuário sintéticos `primora_stage5b`. O pytest criou e
removeu sua base separada de testes nesse servidor. Provedores postais foram
simulados; os casos concorrentes usaram conexões PostgreSQL distintas.

Variáveis foram sobrescritas somente nos processos de teste. `.env`, banco de
desenvolvimento e arquivos originais reais não foram alterados. Os temporários
ficaram em `.tools/stage5b-validation/pytest-final`. Foi usada execução com acesso
adequado às pastas temporárias e ao PostgreSQL isolado. O servidor isolado foi
encerrado após as verificações, sem excluir seus arquivos ou dados históricos.

Arquivos desta etapa: serviço Gold, testes Gold, este contrato, README e nota de
atualização no plano de testes. Models, migration `0006`, serviços de revisão e
processamento e API das etapas anteriores foram preservados. Não houve alteração
em `frontend/`, normalização central ou migrations anteriores, instalação de
dependências, criação de branch, commit, push ou merge.

## Próximos incrementos

API Gold, exportadores, armazenamento de artefatos e interface Angular ficam
fora desta etapa. Não há exclusão automática, fusão de clientes entre uploads,
reconsideração de decisões ou alteração dos serviços de revisão/normalização.
Novas políticas devem receber versão própria, exemplos e testes, preservando os
contratos usados para reproduzir resultados anteriores.
