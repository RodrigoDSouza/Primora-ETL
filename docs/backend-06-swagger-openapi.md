# Backend 06 — Swagger e OpenAPI

| Rota | Resposta |
| --- | --- |
| `GET /api/docs/` | Swagger UI com arquivos estáticos locais |
| `GET /api/schema/` | OpenAPI 3.0.3 em YAML |
| `GET /api/schema/?format=json` | O mesmo contrato em JSON |

## Operações REST

Os caminhos abaixo são relativos a `/api/v1/`. O identificador `{pk}` é UUID, exceto em propostas, onde é o ID inteiro positivo da validação.

| Tag | Operações |
| --- | --- |
| Autenticação | `GET auth/me/`, `GET auth/csrf/`, `POST auth/login/`, `POST auth/logout/` |
| Importações | `GET importacoes/`, `GET importacoes/{pk}/`, `POST importacoes/upload/`, `POST importacoes/{pk}/prevalidar/`, `POST importacoes/{pk}/confirmar/`, `GET importacoes/{pk}/previa/` |
| Processamento ETL | `POST importacoes/{pk}/processar/`, `GET execucoes/{pk}/resultados/` |
| Execuções | `GET execucoes/`, `GET execucoes/{pk}/` |
| Revisão | `GET execucoes/{pk}/pendencias/`, `GET pendencias/{pk}/`, `POST validacoes/{pk}/propostas/`, `POST pendencias/{pk}/decisoes/` |
| Camada Gold | `GET execucoes/{pk}/gold/` |
| Exportações | `POST execucoes/{pk}/exportacoes/` |
| Auditoria | `GET auditoria/eventos/`, `GET auditoria/eventos/{pk}/`, `GET auditoria/execucoes/` |
| Monitoramento | `GET health/` |

## Geração do contrato

O drf-spectacular enumera o URLconf restrito a `/api/v1/`. `apps/api/openapi.py` associa metadados às views registradas, usa os serializers reais e descreve os envelopes montados manualmente pelas views. A geração usa metadados e dispensa consultas ao PostgreSQL. Os testes comparam os 24 pares de método e caminho com o roteamento Django, validam o documento e confrontam respostas HTTP reais com o contrato.

As listagens usam 25 itens por página e retornam `count`, `next`, `previous` e `results`. Os resultados incluem `execucao`. A Gold inclui identificadores, versão da política, hash e indicadores. O upload recebe `arquivo` via multipart e aceita `delimitador` e `aba`. As exportações usam `formato`, `sha256_gold` e `somente_elegiveis` no JSON. O formato escolhido determina o `Content-Type` do download. Use `Accept: application/json` para a negociação da requisição DRF. O schema descreve o anexo, seu tamanho, o recibo, os hashes e as contagens.

`Alteracao.valor_original` aceita texto, número, booleano e `null`. `RegistroResultado.tratado` e `Execucao.usuario_solicitante` aceitam o objeto referenciado ou `null`. No OpenAPI 3.0.3, cada ramo que aceita `null` declara `type` e `nullable` juntos. Nas referências de objeto, uma alternativa com `enum: [null]` restringe o ramo nulo a esse valor. A transformação também corrige referências aninhadas do drf-spectacular que combinariam `nullable` com `allOf`.

## Sessão e CSRF

No Swagger, execute `POST /api/v1/auth/login/` para criar a sessão. O navegador gerencia o cookie Django. O interceptor normaliza os cabeçalhos, descarta todas as capitalizações do token antigo e consulta `GET /api/v1/auth/csrf/` antes de cada POST. O login e o logout rotacionam o token. Clientes próprios devem usar o cookie da sessão e o `X-CSRFToken` atual. O schema representa ambos como esquemas de segurança e exige somente CSRF para login ou logout anônimos.

A UI bloqueia URLs de outra origem e redirecionamentos. As requisições usam `credentials: same-origin`, e a CSP restringe scripts e conexões à origem do Django. O bundle local dispensa CDN, validador externo e configuração pela query string. A autorização do Swagger fica em memória. A UI, o YAML e o JSON usam `Cache-Control: no-store`.

## Produção e Render

| Variável | Padrão em desenvolvimento (`DJANGO_DEBUG=True`) | Padrão em produção (`DJANGO_DEBUG=False`) |
| --- | --- | --- |
| `DJANGO_API_DOCS_ENABLED` | `True` | `False` |
| `DJANGO_API_DOCS_PUBLIC` | `True` | `False` |

Com a documentação desabilitada, as três rotas retornam 404. Para acesso restrito em produção, configure `DJANGO_API_DOCS_ENABLED=True` e `DJANGO_API_DOCS_PUBLIC=False`. Staff ativo pode iniciar sessão em `/conta/entrar/?next=/api/docs/`. As demais sessões recebem 403. Configure ambas as variáveis como `True` para publicar deliberadamente o contrato. A publicação aplica-se às páginas de documentação e as permissões REST são avaliadas em cada operação.

No build do serviço Django, instale o lockfile com `uv sync --locked --no-dev` e execute `uv run --no-sync python manage.py collectstatic --noinput`. O processo WSGI de `config.wsgi:application` deve usar o artefato do build com `STATIC_ROOT` preenchido. O WhiteNoise fornece os arquivos na mesma origem com `DEBUG=False`. Configure `DJANGO_ALLOWED_HOSTS` para os hosts do serviço e mantenha o HTTPS e os cookies seguros. Se a terminação TLS do proxy exigir uma origem CSRF explícita, adicione o endereço HTTPS exato em `DJANGO_CSRF_TRUSTED_ORIGINS`. Use o comando de inicialização WSGI e as configurações `POSTGRES_*` do ambiente do serviço. A verificação local abre um socket HTTP em loopback e busca o HTML, o CSS, o bundle e o interceptor com `DEBUG=False`. [Guia Django no Render](https://render.com/docs/deploy-django) · [WhiteNoise no Django](https://whitenoise.readthedocs.io/en/stable/django.html).

## Verificação

Use somente uma instância PostgreSQL local dedicada aos testes. O pytest cria e remove o banco de testes.

```text
uv run python manage.py check
uv run python manage.py spectacular --validate --fail-on-warn --file openapi.yaml
uv run python manage.py spectacular --validate --fail-on-warn --format openapi-json --file openapi.json
uv run pytest tests/test_openapi.py
uv run pytest
node --test tests/js/swagger.test.cjs
uv run ruff check .
uv run ruff format --check .
git diff --check
```

Os testes verificam paridade YAML/JSON, acesso público e restrito, cookie e rotação CSRF, formatos de download, campos nulos e não nulos, ausência de SQL e de segredos, entrega HTTP dos assets e comportamento do interceptor. Os arquivos OpenAPI gerados são artefatos de verificação. A verificação do ambiente Render fica para a etapa de deploy.

Para executar os testes JavaScript sem um Node.js no PATH, use `uvx --from nodejs-wheel node --test tests/js/swagger.test.cjs`.
