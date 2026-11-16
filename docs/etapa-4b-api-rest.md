# Etapa 4B — API REST de leitura

> Registro histórico da Etapa 4B. A [Etapa 5A.2](etapa-5a2-api-revisao.md)
> acrescenta posteriormente listagem/detalhe de pendências e comandos REST de
> proposta/decisão; os endpoints de leitura abaixo mantêm seus contratos.

**Data:** 04/11/2026 · **Apresentação:** 01/12/2026.
**Referência inicial:** `93cba74`, branch existente `dev-rodrigo`.
**Validação da entrega:** 662 testes aprovados em PostgreSQL 17.11 isolado,
Django check e verificação de migrations sem problemas.

Esta etapa acrescenta consultas REST ao Django existente, conforme a
[ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) e o
[plano principal da Etapa 4A](etapa-4a/README.md). O recorte autorizado contém
somente health, importações e execuções. Angular e comandos REST de upload,
confirmação, tratamento e reprocessamento continuam futuros.

O catálogo `/arquivos/` da Etapa 4A era uma proposta. A primeira implementação
usa **`/api/v1/importacoes/`**, conforme o pedido da Etapa 4B; as telas existentes
continuam em `/importacoes/`, sem renomeação ou alteração de comportamento.

## Organização e dependências

O Django e o Compose permanecem na raiz. `apps/api/` concentra os adaptadores
HTTP, serializers explícitos, autorização e paginação. Os dados continuam nos
modelos de `apps.etl`, com as migrations `0001` a `0005` preservadas. Não há
novos modelos ou serviços de processamento nesta etapa.

```text
apps/api/
├── __init__.py
├── apps.py
├── urls.py
├── permissions.py
├── pagination.py
├── exceptions.py
├── serializers/
│   ├── __init__.py
│   ├── common.py
│   ├── importacoes.py
│   └── execucoes.py
└── views/
    ├── __init__.py
    ├── base.py
    ├── health.py
    ├── importacoes.py
    └── execucoes.py
```

| Local | Responsabilidade |
|---|---|
| `apps/api/` | Aplicação REST com URLs, views, serializers e políticas de leitura |
| [config/urls.py](../config/urls.py) | Montagem do prefixo `/api/v1/`, coexistindo com core, ETL e Admin |
| [config/settings.py](../config/settings.py) | Registro da aplicação e do DRF e configuração das políticas da API |
| [pyproject.toml](../pyproject.toml) e [uv.lock](../uv.lock) | Dependência DRF gerenciada pelo uv, sem substituir Django |
| [tests/test_api.py](../tests/test_api.py) | Contratos HTTP/JSON, sessão, propriedade, paginação e preservação das rotas existentes |

A dependência adicionada e instalada é **Django REST Framework 3.18.3**, com
faixa `djangorestframework>=3.18.3,<3.19` e resolução `3.18.3` em `uv.lock`.
É compatível com Python 3.12 e Django 5.2 segundo os requisitos oficiais.
Somente esse pacote foi acrescentado; Django e as demais versões foram
preservados. Para reproduzir o ambiente, utilizar `uv sync --locked`; não
instalar uma versão diferente de forma avulsa.

## Endpoints e métodos

| Método | Caminho | Acesso | Resposta de sucesso |
|---|---|---|---|
| GET | `/api/v1/health/` | Público | `200`, `{"status":"ok"}` |
| GET | `/api/v1/importacoes/` | Sessão autenticada; arquivos próprios | `200`, lista paginada |
| GET | `/api/v1/importacoes/{id}/` | Sessão autenticada; arquivo próprio | `200`, objeto de importação |
| GET | `/api/v1/execucoes/` | Sessão autenticada; execuções de arquivos próprios | `200`, lista paginada |
| GET | `/api/v1/execucoes/{id}/` | Sessão autenticada; execução de arquivo próprio | `200`, objeto de execução |

`id` é UUID de `ArquivoImportado` ou `ExecucaoETL`, serializado como string.
UUID malformado, inexistente ou fora do escopo autorizado retorna `404` em JSON.
Usar as URLs com a barra final. O prefixo fixa a versão HTTP `v1`; ele não altera
`versao_regras` dos snapshots ETL.

Health é **liveness da aplicação**, sem consultar banco, storage ou provedores.
Seu resultado não comprova readiness do PostgreSQL, disponibilidade das APIs
postais ou implantação em produção. Não informa versões, credenciais ou nomes
internos de ambiente.

As respostas da API usam JSON, com política que impede armazenamento em cache.
Não há escrita de dados de domínio, tratamento, HTTP postal ou novos eventos de
auditoria produzidos por essas consultas. HEAD e OPTIONS são métodos auxiliares
de leitura HTTP; POST, PUT, PATCH e DELETE não oferecem operações nesta etapa.

## Sessão, propriedade e CSRF

A API usa **`SessionAuthentication`** e exige autenticação nas quatro consultas
de domínio. O login existente em `/conta/entrar/` prepara a sessão; logout
continua em `/conta/sair/`, por POST. Não foram acrescentados endpoints JSON de
login, JWT, autenticação Google ou CORS aberto.

As listas filtram `ArquivoImportado.usuario` antes de contar, paginar ou
serializar. Os detalhes consultam o mesmo escopo e verificam a autorização do
objeto. Para execuções, a propriedade é a do **arquivo relacionado**; o campo
legado `ExecucaoETL.usuario` não determina sozinho quem pode consultá-las.
Staff, superusuário ou `etl.view_all_audit` não recebem acesso a importações e
execuções alheias por estes endpoints. A permissão global continua aplicável
somente à interface de auditoria já existente.

Com autenticação por sessão, uma consulta anônima ou com sessão inválida recebe
**403**, sem redirecionar para HTML. Um objeto alheio recebe **404**, sem confirmar
sua existência. O ID do usuário e seu nome aparecem somente em respostas de
objetos autorizados; e-mail, senha, grupos e permissões não são serializados.

GET não exige token CSRF porque não modifica o domínio. A proteção do login e
do logout Django permanece. Requisições autenticadas com método inseguro passam
pela validação CSRF: sem token válido podem retornar **403** antes da recusa do
método; com CSRF válido recebem **405**. Isso não disponibiliza gravação pela API.

## Paginação e ordenação

As duas listagens usam **25 itens fixos por página**, selecionada por `?page=2`.
Não há parâmetro para aumentar o tamanho da página. O envelope contém exatamente:

| Campo | Tipo | Significado |
|---|---|---|
| `count` | integer | Total de objetos no escopo autorizado |
| `next` | string ou null | URL da próxima página, quando existir |
| `previous` | string ou null | URL da página anterior, quando existir |
| `results` | array | Objetos da página atual |

Uma lista sem objetos retorna `count: 0` e `results: []`. Página inválida ou fora
do intervalo retorna `404`. Importações são ordenadas por `-enviado_em, -pk`;
execuções por `-iniciado_em, -pk`. O UUID desempata timestamps iguais. A
ordenação é determinística para um mesmo conjunto de dados, sem prometer um
snapshot estável entre páginas enquanto novas operações forem realizadas nas telas.

## Contrato de importações

Listagem e detalhe utilizam a mesma seleção explícita de sete campos:

| Campo | Tipo | Origem/semântica |
|---|---|---|
| `id` | string UUID | `ArquivoImportado.id` |
| `nome_original` | string | Nome recebido, somente ao proprietário autorizado |
| `formato` | string | `csv`, `xls`, `xlsx` ou `json` |
| `status_validacao` | string | `pendente`, `valido`, `invalido` ou `importado` |
| `enviado_em` | string datetime ISO 8601 | Instante de envio com fuso |
| `responsavel` | objeto de usuário | Proprietário persistido, não inferência de solicitante de uma execução |
| `total_linhas` | integer | Contagem persistida no arquivo, apurada pela pré-validação |

`total_linhas` não comprova que Bronze foi confirmado. Um valor zero é o valor
persistido pelo modelo; a API não inventa uma contagem a partir de métricas ou
reprocessa o original para responder à consulta.

Exemplo sintético de `GET /api/v1/importacoes/` com uma importação autorizada:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "c6f3c8b2-f14d-46e4-9f25-c887635c66a1",
      "nome_original": "clientes-sinteticos.csv",
      "formato": "csv",
      "status_validacao": "importado",
      "enviado_em": "2026-11-04T10:00:00-03:00",
      "responsavel": {"id": 7, "nome_exibicao": "Ana Silva"},
      "total_linhas": 2
    }
  ]
}
```

`GET /api/v1/importacoes/c6f3c8b2-f14d-46e4-9f25-c887635c66a1/` retorna somente
o objeto dentro de `results`, sem o envelope de paginação.

## Contrato de execuções e identificação de pessoas

Listagem e detalhe selecionam exatamente os dez campos abaixo:

| Campo | Tipo | Origem/semântica |
|---|---|---|
| `id` | string UUID | `ExecucaoETL.id` |
| `arquivo` | objeto `{id, nome_original}` | Arquivo autorizado relacionado; sem bytes, URL ou caminho |
| `tipo` | string | `importacao` ou `tratamento` |
| `status` | string | `executando`, `concluido`, `concluido_com_alertas` ou `falhou` |
| `iniciado_em` | string datetime ISO 8601 | Início persistido com fuso |
| `finalizado_em` | string datetime ISO 8601 ou null | Conclusão persistida; null quando indisponível |
| `usuario_solicitante` | objeto de usuário ou null | Identidade comprovada pelos eventos canônicos da execução |
| `executor` | objeto `{tipo, nome_exibicao}` ou null | Origem comprovada pelos mesmos eventos; sem inventar autoria |
| `total_linhas` | integer | Contagem persistida da execução |
| `versao_regras` | string | Versão persistida; texto vazio continua vazio |

O objeto de usuário contém somente `id` inteiro estável e `nome_exibicao`.
O nome é `get_full_name().strip()`; se ficar vazio, usa o username. Esse fallback
não altera a conta nem transforma o username em nome civil verificado.

O solicitante é obtido dos eventos canônicos de **mesmo arquivo e execução**:
`importacao_confirmada` ou `execucao_falhou` para importação; `tratamento_iniciado`
para tratamento. Sem evidência, ou com autores conflitantes — inclusive a mistura
de autor conhecido e null — `usuario_solicitante` é null. Nunca se preenche esse
campo a partir do proprietário ou de `ExecucaoETL.usuario`.

`executor.tipo` é `sistema` para origem de sistema comprovada, com nome
`Sistema ETL`; ou `usuario`, com nome do solicitante comprovado. Ausência ou
conflito de origem conserva `executor: null`. Solicitar uma execução e executar
as transformações automaticamente são papéis diferentes. A CLI não autentica
um operador Django; o proprietário legado não vira solicitante humano por esse
motivo. Nenhum histórico é regravado ou completado pela serialização.

Exemplo sintético de `GET /api/v1/execucoes/{id}/`, com tratamento solicitado por
uma pessoa e realizado pelo sistema:

```json
{
  "id": "d735fc81-1aa8-4df1-af43-829bb7808524",
  "arquivo": {
    "id": "c6f3c8b2-f14d-46e4-9f25-c887635c66a1",
    "nome_original": "clientes-sinteticos.csv"
  },
  "tipo": "tratamento",
  "status": "concluido_com_alertas",
  "iniciado_em": "2026-11-04T10:02:00-03:00",
  "finalizado_em": "2026-11-04T10:02:01-03:00",
  "usuario_solicitante": {"id": 7, "nome_exibicao": "Ana Silva"},
  "executor": {"tipo": "sistema", "nome_exibicao": "Sistema ETL"},
  "total_linhas": 2,
  "versao_regras": "2.0.1"
}
```

`GET /api/v1/execucoes/` envolve esses objetos no mesmo envelope paginado das
importações. Em uma execução histórica sem os eventos necessários, os campos
de autoria podem ser null mesmo que o relacionamento legado `usuario` exista.

## Erros e minimização de dados

| HTTP | Situação |
|---|---|
| 200 | Consulta autorizada; health atendido |
| 403 | Sessão ausente/inválida ou CSRF recusado em método inseguro |
| 404 | UUID inválido, recurso inexistente/alheio ou página inválida |
| 405 | Método não disponibilizado, após autenticação/CSRF aplicáveis |
| 406 | Tipo de resposta solicitado incompatível com JSON |
| 500 | Falha inesperada na API, com mensagem genérica sanitizada |
| 503 | Falha de banco na API, com mensagem genérica sanitizada |

As mensagens de erro são apresentadas em JSON, sem traceback, SQL, credencial ou
texto arbitrário de exceção. O tratamento sanitizado é limitado ao adaptador da
API; não muda as respostas das telas existentes. Um HTTP 200 de consulta a uma
execução `falhou` informa um registro consultado com sucesso, não sucesso do ETL.

Não são serializados `FileField`, nome relativo de storage, caminho absoluto,
hash do original, bytes, dados cadastrais brutos/tratados, métricas integrais,
mensagem técnica de falha, payload postal ou campos arbitrários de auditoria.
O nome original continua potencialmente identificável e só é exposto no escopo
autorizado, conforme o contrato solicitado.

## Como consultar com a sessão existente

Health pode ser consultado no PowerShell após iniciar o Django:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/health/ -Method Get
```

Para uma consulta protegida, entrar primeiro em `/conta/entrar/` no navegador.
No mesmo navegador/origem, uma chamada do cliente web pode usar:

```javascript
fetch('/api/v1/importacoes/?page=1', {
  credentials: 'same-origin',
  headers: {Accept: 'application/json'}
}).then(response => response.json());
```

O exemplo ilustra o transporte do futuro cliente; não implementa Angular nem
executa ETL em JavaScript. Não copiar cookies ou senhas para a documentação.
Em outra porta local, ajustar a origem de todos os endereços ao `runserver`.

## Verificações desta entrega

Os resultados abaixo foram observados nesta entrega, após implementar a API.
Nenhum resultado da Etapa 3D ou 4A é reinterpretado como execução de 4B.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m pytest -q
```

| Verificação | Resultado observado nesta entrega |
|---|---|
| Instalação/versionamento da dependência | DRF 3.18.3 confirmado pela coordenação; faixa e lock atualizados; demais versões preservadas |
| Django check | Passou, sem problemas identificados, observado pela coordenação |
| Migrations sem mudanças | `makemigrations --check --dry-run`: `No changes detected` |
| Testes novos da API | 71 casos; execução focalizada anterior: 71 passaram em 28,46 s; os mesmos casos estão incluídos na suíte final |
| Suíte completa preservada e ampliada | **662 passaram em 111,96 s**: 591 existentes + 71 novos, após os ajustes finais de cache, CSRF e sanitização sob DEBUG |
| Qualidade estática | `ruff check .` e `ruff format --check` nos arquivos Python novos/alterados passaram |
| Reprodutibilidade | `uv lock --check --offline` passou; DRF foi o único pacote acrescentado e nenhuma versão existente do lock foi alterada |
| Documentação | 583 links locais/âncoras válidos nos 34 Markdown examinados; os dois exemplos JSON de 4B são sintaticamente válidos |

**Ambiente:** Python 3.12, Django 5.2.18 e DRF 3.18.3; PostgreSQL **17.11** em
container temporário `postgres:17-alpine`, exposto somente em localhost, sem
montar volumes ou arquivos do projeto. O pytest-django criou seu banco de testes
separado nesse servidor; as migrations existentes foram exercitadas ali. O banco
de desenvolvimento, seu `.env` e os originais reais não foram alterados.
O container temporário foi encerrado ao terminar as verificações.

Para a execução, as variáveis `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`,
`POSTGRES_USER` e `POSTGRES_PASSWORD` foram sobrescritas somente no processo,
direcionando ao ambiente descartável; não se publicou credencial. A suíte usou
`--basetemp=.tools/pytest-stage4b-full-verified` para isolar os arquivos sintéticos.
A primeira tentativa sob sandbox encontrou restrição de acesso à pasta
temporária; a execução com acesso adequado passou. Isso foi uma limitação do
ambiente, não um resultado funcional aprovado da tentativa interrompida.

Na comparação SHA-256 com a captura inicial, **110 arquivos preexistentes
permaneceram idênticos**, inclusive todos os modelos, cinco migrations, serviços,
views/templates existentes e testes anteriores. As alterações em nove arquivos
preexistentes ficam restritas a configurações, dependências e documentação; os novos arquivos
são os adaptadores API, seus testes e este registro. Nenhum arquivo foi removido.

Os testes cobrem health, sessão real e ausência de autenticação, listas,
detalhes, propriedade incluindo staff/auditor global, UUIDs, paginação/ordenação,
nomes e fallback, autoria ausente/conflitante, recusa de escrita/CSRF, JSON sem
dados sensíveis e coexistência das URLs Django. Utilizam dados sintéticos e
banco descartável; a conferência não autoriza alterar dados de usuários.

## Limites e continuidade

Esta API não substitui importação, confirmação, processamento, CEP, auditoria,
login ou Admin existentes. Ela também não expõe ainda os detalhes de registros,
evidências de auditoria, download ou comandos de gravação em REST. Não há Angular,
JWT, autenticação Google, Redis, Celery, CI ou deploy implementados por esta etapa.

Próximos incrementos exigem contrato e testes próprios: autenticação JSON segura
quando necessária ao Angular; comandos REST reutilizando os serviços e seus
savepoints; primeira tela Angular; CI e homologação. Preferir mesma origem ou
proxy local, URLs relativas e cookie `csrftoken`/header `X-CSRFToken` alinhados ao
Django. Não desabilitar CSRF nem abrir CORS para facilitar o cliente futuro.

Como a etapa não transforma dados nem muda schema, uma reversão de aplicação
pode retirar os adaptadores e o roteamento REST, preservando o Django e os dados
atuais. Isso depende de revisão do código/configuração, sem restaurar banco
antigo sobre operações posteriores nem remover migrations históricas.

O apoio de IA desta implementação utiliza Codex no workspace: coordenação,
`api_contract_review` para revisão de contrato/segurança, `api_tests` para os casos
de API e `api_docs` para documentação. Esses agentes apoiam o desenvolvimento;
não são funcionalidades do ETL. Revisão humana e aceite acadêmico permanecem
responsabilidades posteriores, sem custo ou produtividade inferidos.

## Fontes oficiais

Consultadas em 04/11/2026; fundamentam mecanismos do DRF, sem comprovar sozinhas
a implementação ou a aprovação dos testes do Primora:

- Django REST framework, Tom Christie e colaboradores: [visão geral e requisitos](https://www.django-rest-framework.org/).
- Django REST framework: [SessionAuthentication e CSRF](https://www.django-rest-framework.org/api-guide/authentication/#sessionauthentication).
- Django REST framework: [permissões e limites da checagem por objeto](https://www.django-rest-framework.org/api-guide/permissions/#limitations-of-object-level-permissions).
- Django REST framework: [PageNumberPagination](https://www.django-rest-framework.org/api-guide/pagination/#pagenumberpagination).
- Django REST framework: [testes com validação CSRF](https://www.django-rest-framework.org/api-guide/testing/#csrf-validation).

A comparação arquitetural e a bibliografia anterior continuam na
[Etapa 4A](etapa-4a/estudo-e-referencias.md), sem duplicar suas fichas ou modificar
os contratos históricos de dados.
