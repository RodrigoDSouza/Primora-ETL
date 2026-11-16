# Etapa 5C — Exportação versionada de dados Gold

**Data:** 16/11/2026. **Branch:** `dev-rodrigo`. Serviço em
`apps/etl/services/exports.py`. Versão do contrato de exportação: `5c.1`.
Sem telas, endpoints, armazenamento permanente de artefatos ou dependências novas.

## Inspeção e decisão de persistência

A [Gold](etapa-5b-gold.md) já fornece valores efetivos, elegibilidade, motivos,
indicadores e referência reproduzível. Ela é a única autoridade para esses dados.
O exportador chama `project_gold()` com a referência selecionada e não normaliza,
revisa ou decide elegibilidade por conta própria.

`EventoAuditoria` já possui solicitante, instante, execução, encadeamento e
metadados técnicos JSON. Assim, **não foi criada tabela de exportação**.
Acrescentou-se a operação `exportacao_gerada` e um contrato de metadados exclusivo
dessa operação, sem liberar texto cadastral arbitrário na auditoria.

A migration aditiva `0007_evento_exportacao_gold` atualiza somente as `choices`
de `EventoAuditoria.operacao`. Não cria tabela, coluna, backfill ou evento
histórico. As migrations anteriores são preservadas. A necessidade foi
justificada antes da implementação: as operações antigas não representavam
semanticamente a geração de uma exportação.

O armazenamento privado atual não possui URL pública. Esta etapa retorna bytes
diretamente, sem persistir outro arquivo nesse storage e sem gerar links públicos.
`openpyxl` write-only utiliza XML temporário do próprio processo; o serviço limpa
esses intermediários também quando uma falha interrompe a escrita. Não exclui
originais, artefatos anteriores ou dados históricos.

Bibliotecas utilizadas: `csv`, `json`, `hashlib`, `zipfile`, `io` da biblioteca
padrão e `openpyxl` já disponível no projeto. pandas continua dentro da Gold.

## Contrato Python

```python
from apps.etl.services.gold import project_gold
from apps.etl.services.exports import export_gold

projection = project_gold(execucao_id=execucao.pk, user=request.user)

artifact = export_gold(
    execucao_id=execucao.pk,
    user=request.user,
    formato="csv",  # csv, xlsx ou json; somente minúsculas
    referencia_gold=projection["referencia"],
    somente_elegiveis=True,  # False inclui também os não elegíveis
)

content = artifact.conteudo      # bytes, sem arquivo público
filename = artifact.nome_arquivo
mime = artifact.content_type
sha256 = artifact.sha256
receipt = artifact.recibo
```

Todos os argumentos são nomeados. Referência e seleção são **obrigatórias**:
`None`, inteiro `1` no lugar de booleano ou formato não suportado são recusados.
O exportador não escolhe automaticamente a revisão mais recente nem aceita
projeção pronta fornecida pelo frontend.

Retorno: `ExportResult`, dataclass com os cinco atributos mostrados acima.
Nome de arquivo é gerado com prefixo fixo, UUID da execução, trecho do hash Gold,
seleção e extensão; não utiliza nome do original ou caminho enviado pelo usuário.

Exemplo de nome:
`primora-gold-22222222-2222-4222-8222-222222222222-aaaaaaaaaaaa-elegiveis.csv`.
O hash completo está no recibo; o nome amigável não é identificador único.

Exige usuário autenticado, persistido, ativo e proprietário. O arquivo deve ser
gerado **fora de transação externa**: a auditoria usa uma transação durável e
precisa estar confirmada antes de devolver bytes. Isso evita entregar conteúdo
cujo evento seria desfeito por rollback posterior do chamador. API futura com
`ATOMIC_REQUESTS` deverá usar uma view não atômica para esse comando.

Erros: `PermissionDenied` para identidade inválida/inativa;
`ExecucaoETL.DoesNotExist` para execução ausente/fora do dono; `ValidationError`
para referência, formato, seleção, limites, transação externa ou representação
incompatíveis. Falhas de banco/IO propagam sem devolver artefato parcial. O futuro
adaptador HTTP deve sanitizá-las conforme o padrão atual da API.

## Seleção e correspondência Gold

- `somente_elegiveis=True`: exporta somente linhas já marcadas elegíveis pela
  Gold; recibo informa o total, elegíveis, não elegíveis, exportados e excluídos.
- `False`: exporta todas, com `elegivel` e motivos explícitos por linha.
- Zero elegíveis: arquivo válido vazio de registros, com cabeçalho em CSV/XLSX,
  e recibo mostrando quantos não elegíveis ficaram fora.
- Ordem: a ordem retornada pela Gold (`numero_linha`, depois PK). Não ordenar
  por CNPJ, nome ou ID recebido, nem deduplicar registros.
- Mesma referência anterior continua reproduzível após novas decisões, sem
  aplicar silenciosamente a revisão atual.

As contagens de elegibilidade vêm dos indicadores Gold. A seleção não apaga
linhas do banco. O consumidor deve mostrar as exclusões ao usuário, inclusive
quando o arquivo estiver vazio. CSV/XLSX devem ser consumidos junto do recibo,
que contém a referência completa e o hash da projeção; JSON também os incorpora.

## Colunas e tipos

Ordem fixa de 16 colunas:

```text
execucao_id;numero_linha;id_cliente;razao_social;cnpj;telefone;email;
bairro_informado;cep;cidade;uf;data_cadastro;vendedor_responsavel;
bairro_agrupamento;elegivel;motivos_nao_elegibilidade
```

Identificadores de negócio continuam strings, inclusive zeros iniciais e CNPJ
alfanumérico. `numero_linha` é inteiro e `elegivel` é booleano no JSON/XLSX.
No CSV, esses dois campos usam representação textual decimal e `true`/`false`.

Motivos incluem somente pares `campo`/`codigo`, ordenados e sem duplicação. Não
incluem bruto completo, valores anteriores, justificativas, payload postal,
mensagens internas, usuários, PK de cliente ou caminhos de storage.

## CSV

- UTF-8 com BOM; separador `;`; final de linha CRLF; escape pela biblioteca `csv`.
- Datas em `DD/MM/AAAA`. CNPJ/CEP/ID/telefone são escritos como texto, sem conversão
  numérica e sem fórmulas do tipo `="00123"`.
- Null é `\N`. Texto que começa com barra invertida recebe uma barra adicional,
  permitindo distinguir um `\N` literal do null. Texto vazio permanece vazio.
- Para neutralizar fórmulas, strings cujo primeiro caractere significativo é
  `=`, `+`, `-` ou `@` recebem apóstrofo inicial. A análise ignora espaços e
  controles/caracteres invisíveis Unicode iniciais. TAB/CR/LF iniciais também
  recebem proteção. Isso inclui telefone válido começando com `+`.
- Um apóstrofo literal inicial é duplicado para manter a proteção reversível.
  A contagem `celulas_protegidas` registra essas transformações textuais.

Decodificação contratual por célula: primeiro `\N` exato vira null; depois,
remover um apóstrofo inicial ou uma barra de um prefixo de duas barras; em seguida,
interpretar tipos das colunas conhecidas. Não aplicar esses escapes ao JSON.

Exemplo de transporte, não de alteração no banco:

| Valor efetivo | Texto na célula CSV após escape |
|---|---|
| null | `\N` |
| `+5511912345678` | `'+5511912345678` |
| `=1+1` | `'=1+1` |
| `'Texto` | `''Texto` |
| `\N` literal | `\\N` |
| `00017` | `00017` |

Um consumidor que infira tipos ao abrir CSV pode remover zeros. Importar essas
colunas como texto ou preferir XLSX. Colocar aspas em CSV não controla a inferência
de todos os programas de planilha.

## XLSX

Uma aba `Dados Gold`, gerada em modo write-only. Strings são explicitamente
`data_type="s"` e formato `@`, inclusive texto começando com `=` ou igual a
`#N/A`. Não há fórmulas recebidas, hyperlinks automáticos, macros ou links externos.
Não é necessário acrescentar apóstrofo aos valores XLSX.

Datas são células de data, com apresentação `DD/MM/YYYY`; null é célula vazia.
IDs, CNPJ e CEP são células textuais. Motivos são JSON compacto na célula.

Para determinismo, propriedades de criação/modificação são fixadas em
01/01/2000, e o ZIP é reescrito em ordem fixa, com timestamps de entradas em
01/01/1980. Esses horários são técnicos, **não o instante real de exportação**,
que consta no evento/recibo. A serialização usa o writer já utilizado pelo
openpyxl, sem `Workbook.save()` sobrescrever a propriedade de modificação.

## JSON

UTF-8 sem BOM, Unicode preservado, chaves ordenadas, separadores compactos,
sem números não finitos. Datas ISO, strings identificadoras e null nativo.
Envelope contém versão, execução, referência Gold, política, hash Gold, seleção,
contagens e registros. Não contém evento/instante variável, preservando os bytes
em uma repetição do mesmo recorte.

Trecho fictício de um registro no array `registros`:

```json
{
  "execucao_id": "22222222-2222-4222-8222-222222222222",
  "numero_linha": 1,
  "id_cliente": "00017",
  "razao_social": "Empresa São João",
  "cnpj": "12ABC34501DE35",
  "telefone": "+5511912345678",
  "email": null,
  "bairro_informado": "Sé",
  "cep": "01001000",
  "cidade": "São Paulo",
  "uf": "SP",
  "data_cadastro": "2026-02-01",
  "vendedor_responsavel": null,
  "bairro_agrupamento": "Sé",
  "elegivel": true,
  "motivos_nao_elegibilidade": []
}
```

## Auditoria e falhas

O arquivo é gerado e tem seu SHA-256 calculado antes de registrar sucesso.
`exportacao_gerada` registra solicitante da sessão, instante real, arquivo/execução,
regra `EXPORTACAO_GOLD`, versão `5c.1` e vínculo ao evento real de conclusão do
tratamento quando disponível.

Metadados autorizados exclusivamente para essa operação:

- Referência Gold completa e versão da política.
- Versão do exportador, formato e seleção.
- Contagens total/elegíveis/não elegíveis/exportados/excluídos.
- Tamanho em bytes, hash do conteúdo, hash Gold e células CSV protegidas.

O recibo retornado acrescenta `evento_id`, `usuario_id` e `gerado_em`. A auditoria
valida tipos, UUIDs, hashes, versões e coerência das contagens, recusando chaves
extras ou dados cadastrais. A sanitização das demais operações não foi relaxada.

Antes de registrar, o serviço revalida propriedade e atividade do usuário. Falha
de escrita, limite, geração ou auditoria não retorna bytes ao chamador. Se a
escrita do evento falhar, a transação desfaz o evento parcial. Cada solicitação
bem-sucedida cria seu próprio evento, mesmo com bytes/hash idênticos.

O evento comprova geração, **não entrega ao navegador**. Falha posterior de rede
ou do futuro adaptador HTTP não deve ser interpretada como corrupção do histórico.

## Limites e reprodução

- Até `min(ETL_MAX_ROWS, 50000)` linhas; limite aplicado antes de chamar a Gold.
- Até `ETL_MAX_CELLS`, considerando as 16 colunas e todas as linhas da projeção.
- Conteúdo textual selecionado limitado por `ETL_MAX_EXPANDED_BYTES` (50 MiB
  padrão); o pacote XLSX descompactado também respeita esse limite.
- Arquivo final e ZIP intermediário limitados por `ETL_MAX_EXPORT_BYTES`:
  **20 MiB padrão**, configurável no ambiente e documentado em `.env.example`.
- Até 32767 caracteres por célula; controles não representáveis em XML, nulos
  Unicode e surrogates são recusados em todos os formatos, sem truncamento.

O orçamento de buffers não é um limite absoluto de RSS: a Gold já materializa
projeção/evidências, e o processo também mantém estruturas do Python. CSV e JSON
são escritos incrementalmente em buffers limitados; XLSX usa escrita de linhas
e temporários do openpyxl, sem manter uma grade inteira de células em memória.

Mesma referência, formato, seleção, contrato e versões do ambiente produzem os
mesmos bytes/hash; o recibo varia por solicitação. A reprodução requer conservar
evidências/código e o lock de dependências, inclusive openpyxl e o ambiente de
compressão. CSV/XLSX têm escapes/apresentações próprios; a equivalência entre
formatos é semântica após interpretar os tipos e o escape CSV documentado.

Não há retenção/download posterior do conteúdo nesta etapa. O chamador recebe
bytes e recibo; uma futura política de artefatos privados exigirá contrato próprio.

## Contrato proposto para futura API (não implementado)

`POST /api/v1/execucoes/{uuid}/exportacoes/`, com sessão Django, proprietário e
CSRF. Payload estrito, sem proprietário/solicitante enviado pelo frontend:

```json
{
  "formato": "csv",
  "referencia_gold": {
    "execucao_id": "22222222-2222-4222-8222-222222222222",
    "versao_politica": "gold.1",
    "versao_normalizacao": "2.0.1",
    "versao_revisao": "5a.1",
    "dependencias": {"pandas": "2.3.3", "phonenumbers": "9.0.42", "email-validator": "2.3.0"},
    "pendencias_ids": [],
    "decisoes_ids": [],
    "sha256_base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "sha256_revisoes": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  },
  "somente_elegiveis": true
}
```

Os UUIDs/hashes do exemplo são fictícios. Em requisição real, usar integralmente
a referência retornada pela Gold; não construir ou editar esses hashes no Angular.

Proposta de sucesso: 200 com corpo binário, MIME correspondente,
`Content-Disposition: attachment`, `Cache-Control: no-store`, identificador do
evento e hashes em headers técnicos. Um `GET /api/v1/exportacoes/{evento_uuid}/`
poderá retornar recibo JSON sob autorização por proprietário, sem regenerar
arquivo em GET. A interface deverá apresentar contagens/exclusões e disponibilizar
o recibo, inclusive em exportações vazias.

Erros devem seguir o padrão atual: 400 para contrato/referência/limites, 403 para
sessão/CSRF, 404 fora do proprietário ou inexistente, 503 para banco indisponível,
500 sanitizado para falha inesperada. Ainda é necessário um contrato de consulta
Gold para seleção/visualização da referência no Angular. Nada disso adiciona rotas
nesta entrega.

## Testes e resultados

`tests/test_exports.py`: arquivos reais dos três formatos, seleção explícita,
revisão/referência anterior, identificadores, Unicode, nulls/datas, fórmulas,
consistência semântica, hashes, limites, autorização, rollback, temporários,
ausência de artefatos públicos e contrato restrito de auditoria.
`tests/test_exports_migration.py`: preservação de tabelas/dados/eventos sem backfill.

Verificações executadas em 16/11/2026:

| Verificação | Resultado |
|---|---|
| Rodada focada de exportação | 71 testes passaram em 61,12 s. |
| Suíte completa final | **917 testes passaram em 284,09 s**, incluindo 72 casos novos de exportação/migration. |
| `manage.py check` | Sem problemas. |
| `manage.py makemigrations --check --dry-run` | Nenhuma alteração pendente além da migration `0007` criada. |
| Ruff em `apps`, `config`, `tests` e `manage.py` | Sem problemas. |
| `ruff format --check` nos sete arquivos Python novos/alterados desta etapa | Verificado. |
| `git diff --check` | Sem erros de whitespace. |
| Exemplos JSON deste contrato | Dois blocos parseados com sucesso. |

Ambiente: Python 3.12.16, Django 5.2.18, openpyxl 3.1.5 e PostgreSQL 16.15.
Foi inicializado um cluster novo em `.tools/stage5c-validation/pgdata`, somente
em `127.0.0.1:55454`, com base/usuário sintéticos `primora_stage5c`, reutilizando
os binários disponíveis. O pytest criou e removeu sua própria base de testes.
Fontes postais foram simuladas e os arquivos foram gerados/abertos realmente
pelas bibliotecas de cada formato.

Os testes do exportador são transacionais com commits reais, sem a transação
externa padrão de `TestCase`, para verificar a entrega somente após auditoria
durável. Incluem falha depois de inserir o evento, revalidação da atividade do
usuário e limpeza de temporários após falha do writer.

Variáveis de conexão/chave foram sobrescritas apenas nos processos de teste.
`.env`, banco de desenvolvimento e originais reais não foram alterados. Os
temporários de pytest ficaram em `.tools/stage5c-validation/pytest-full`. Foi
necessário acesso adequado às pastas temporárias e ao PostgreSQL isolado. O
servidor foi encerrado ao final sem excluir seus arquivos ou qualquer histórico.

Arquivos criados: `exports.py`, migration `0007`, dois arquivos de testes e este
contrato. Alterados: enum em `models.py`, serviço de auditoria, configuração/
`.env.example`, README e plano de testes. Trabalho local anterior preservado.
Gold, normalização, revisão, migrations anteriores e `frontend/` não foram
modificados nesta etapa. Sem nova branch, instalação, commit, push ou merge.

A migration `0007` foi exercitada somente no PostgreSQL isolado. Para uso em
outro ambiente, aplicar pelo procedimento habitual de migrations do projeto.
