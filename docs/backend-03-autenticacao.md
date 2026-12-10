# Backend 03 — Autenticação REST e gerenciamento de sessão

## Diagnóstico e escopo

Base: branch `dev/backend-rodrigo`, HEAD `fa79d0a37aeabcdb8154106d9e0339aacdcbf561`, working tree inicialmente limpo. Django 5.2.18 e DRF 3.18.3 já utilizavam sessões Django, ModelBackend padrão, CsrfViewMiddleware, cookies de sessão HttpOnly e SameSite=Lax. Cookies Secure já dependiam de DEBUG=False. As rotas nativas `/conta/entrar/` e `/conta/sair/` usam LoginView e LogoutView do Django e foram preservadas.

A API anterior usava SessionAuthentication e IsAuthenticated, com autorização por proprietário e exceção explícita `etl.view_all_audit` na auditoria. Essas regras continuam iguais. O Angular existente usa login/logout HTML e verifica sessão consultando importações; tem nomes XSRF configurados e um arquivo de proxy. Nenhum arquivo Angular foi alterado.

Foram adicionados quatro endpoints REST, usando AuthenticationForm e login/logout nativos. Não há banco paralelo de senhas, JWT, cadastro automático, troca de permissões, OAuth manual ou serviço externo de identidade em execução.

## Endpoints e contratos

Todos os endpoints estão em `/api/v1/auth/`. As respostas não são armazenáveis em cache (`private`, `no-store`). JSON não inclui email, username separado, hash, chave de sessão, flags administrativas, grupos ou permissões internas.

| Método e caminho | Acesso | Resultado |
| --- | --- | --- |
| GET `csrf/` | Anônimo ou autenticado | 200, token CSRF mascarado e cookie csrftoken |
| GET `me/` | Sessão autenticada ativa | 200, resumo público do usuário; anônimo recebe 403 JSON |
| POST `login/` | CSRF obrigatório, inclusive anônimo | 200 com usuário e token CSRF após rotação |
| POST `logout/` | CSRF obrigatório, inclusive anônimo | 204 sem corpo; idempotente para anônimo com token válido |

GET/HEAD não iniciam login nem logout: retornam 405. `me` e `csrf` aceitam GET/HEAD; OPTIONS segue o DRF, salvo preflight interceptado pelo middleware CORS. A autenticação/permissão pode recusar a requisição antes de avaliar um método proibido.

GET csrf:

```json
{"csrf_token": "<token-CSRF-mascarado-de-64-caracteres>"}
```

POST login exige Content-Type application/json e somente os campos abaixo:

```json
{"username": "importador", "password": "<senha-fornecida-pelo-usuario>"}
```

Username tem limite de 150 caracteres; password de 1024. A verificação é delegada ao formulário/backend nativo Django. Campos adicionais, inclusive `id_token`, `is_staff` ou permissões, são recusados. Senhas não têm espaços removidos pelo serializer. JSON inválido, chaves duplicadas e constantes não finitas são recusados pelo parser compartilhado.

Exemplo ilustrativo de sucesso no login:

```json
{
  "usuario": {
    "id": 1,
    "nome_exibicao": "Importador",
    "permissoes": []
  },
  "csrf_token": "<novo-token-CSRF-mascarado>"
}
```

GET me retorna somente o objeto externo `usuario`, com a mesma estrutura. Nome de exibição usa nome completo ou username como fallback. `permissoes` é uma projeção controlada: nesta versão contém somente `etl.view_all_audit` quando `user.has_perm` confirma a concessão direta, via grupo ou superusuário. A lista vazia não significa ausência de acesso às operações próprias: elas continuam autorizadas pelo proprietário. Não é uma listagem de todas as permissões Django nem um perfil de administrador/analista/visualizador.

Credenciais incorretas, conta inexistente ou inativa retornam igualmente:

```json
{"detail": "Credenciais invalidas."}
```

CSRF recusado retorna:

```json
{"detail": "Verificacao CSRF recusada."}
```

| HTTP | Significado |
| --- | --- |
| 200 | Bootstrap CSRF, sessão identificada ou login válido |
| 204 | Logout concluído, sem corpo |
| 400 | Credenciais inválidas, campos inválidos/adicionais ou JSON inválido |
| 403 | me sem sessão válida; verificação CSRF/origem recusada |
| 405 | Método não permitido, após autenticação/CSRF aplicáveis |
| 415 | Content-Type não suportado no login |
| 429 | Limite local de tentativas excedido, com Retry-After |
| 503 | Erro de banco sanitizado pelo handler REST existente |
| 500 | Falha inesperada sanitizada pelo handler existente |

Erros de schema seguem o DRF, com listas de mensagens por campo. Campos adicionais retornam `detail` como string (`Campos nao permitidos.`); JSON inválido também usa `detail`. Clientes devem tratar status/estrutura, sem depender do texto traduzido das mensagens de validação.

## Sessão, CSRF e cookies

1. GET csrf recebe token mascarado e define csrftoken; não cria uma sessão autenticada.
2. POST login envia cookies e header `X-CSRFToken` com o token recebido. Não basta enviar credenciais corretas: Django valida token/cookie e Origin/Referer conforme o contexto HTTP/HTTPS.
3. O login aplica o ciclo/flush de sessão do Django e rotaciona o segredo CSRF. A resposta inclui um token correspondente ao novo segredo. O token anterior deixa de ser válido.
4. GET me consulta a sessão; não autentica por parâmetros, Authorization Bearer ou ID token Google.
5. POST logout envia o token atual. A sessão é invalidada no servidor e o cookie de sessão é removido. O segredo CSRF é novamente rotacionado; obter novo token antes de uma próxima operação anônima.

O DRF padrão valida CSRF apenas em sessões autenticadas. O adaptador local de SessionAuthentication exige as mesmas verificações Django também nos métodos inseguros anônimos de autenticação. Não há desativação de CSRF. Motivos técnicos da rejeição não são devolvidos. A distinção do login é necessária conforme a [documentação de autenticação do DRF](https://www.django-rest-framework.org/api-guide/authentication/).

| Cookie | HttpOnly | SameSite | Secure |
| --- | --- | --- | --- |
| sessionid | Sim | Lax | Sim quando DEBUG=False |
| csrftoken | Não, preservando integração XSRF existente | Lax | Sim quando DEBUG=False |

O CSRF token é um mecanismo público contra falsificação de requisições, não um access token ou uma credencial de sessão. A senha e o sessionid não são retornados no JSON. O endpoint devolve o token mascarado para permitir o uso por clientes que não conseguem ler o cookie do host da API. Não se recomenda armazenar senha, sessão ou token CSRF em localStorage.

A proteção inicial contra tentativas repetidas usa throttle DRF de 10 requisições POST por minuto por REMOTE_ADDR no login REST, incluindo payloads/credenciais válidos ou inválidos que passem por autenticação/CSRF. Métodos diferentes de POST não criam nem alteram a chave de throttle. X-Forwarded-For não é aceito como identidade confiável. O cache padrão é local a cada processo; o throttle não é um bloqueio de conta nem proteção distribuída e pode limitar usuários atrás do mesmo proxy/NAT. Antes de produção, definir limitação confiável no gateway/cache compartilhado e política de proxy. O login HTML existente mantém seu comportamento anterior e não recebeu esse throttle.

## Angular e origens distintas

O caminho preferencial para desenvolvimento é usar URLs relativas através do proxy existente. Sua ativação deve ser conferida pelo responsável do frontend: `proxy.conf.json` existe, mas o script atual `npm start`/configuração serve não o seleciona explicitamente. Exemplo de ativação futura: `npx ng serve --proxy-config proxy.conf.json`. Nenhuma configuração Angular foi modificada nesta entrega.

Para acesso direto entre `http://localhost:4200` e `http://localhost:8000`, utilizar `withCredentials: true` em bootstrap, login, me e logout. Enviar explicitamente `X-CSRFToken` nas operações POST, com o valor retornado por csrf e depois com o novo valor retornado por login. O interceptor XSRF padrão não deve ser presumido para uma URL absoluta de outra origem; essa limitação consta na [documentação Angular](https://angular.dev/best-practices/security#httpclient-xsrf-csrf-security).

Exemplo conceitual para implementação futura no frontend:

```text
GET  http://localhost:8000/api/v1/auth/csrf/   [withCredentials]
POST http://localhost:8000/api/v1/auth/login/  [withCredentials, X-CSRFToken, JSON]
GET  http://localhost:8000/api/v1/auth/me/     [withCredentials]
POST http://localhost:8000/api/v1/auth/logout/ [withCredentials, token atual]
```

Usar o mesmo hostname nos dois lados: localhost com localhost ou 127.0.0.1 com 127.0.0.1. Misturar localhost e 127.0.0.1 é cross-site; CORS não contorna as regras SameSite dos cookies. Portas distintas com o mesmo esquema/hostname são origens distintas, mas preservam o cenário same-site. Testes Django verificam headers/servidor; ainda falta smoke em navegador real para política de cookies e integração Angular.

Não apontar o fluxo HTML atual para uma origem distinta esperando CORS: as permissões CORS desta entrega abrangem somente `/api/v1/`. Usar proxy para o fluxo legado ou consumir os novos endpoints REST. CORS autoriza leitura pelo navegador; não substitui CSRF nem autorização por proprietário.

## Configuração por ambiente e dependências

Nova dependência: `django-cors-headers>=4.9,<5`, resolvida no lock como 4.9.0. Seus requisitos já estavam presentes (Django e asgiref); nenhuma versão anterior foi atualizada. O middleware fica depois de SecurityMiddleware e antes dos middlewares de sessão/CommonMiddleware. A biblioteca fornece o tratamento de CORS/preflight com suporte ao Django usado pelo projeto, conforme o [projeto oficial](https://github.com/adamchainz/django-cors-headers).

| Variável | Uso |
| --- | --- |
| DJANGO_SECRET_KEY | Segredo Django existente; obrigatório; não versionar valor real |
| DJANGO_DEBUG | Desenvolvimento local; manter False em produção |
| DJANGO_ALLOWED_HOSTS | Hosts do backend, sem esquemas/portas, conforme configuração existente |
| DJANGO_CORS_ALLOWED_ORIGINS | Lista de origens completas separadas por vírgula |
| DJANGO_CSRF_TRUSTED_ORIGINS | Lista independente de origens confiáveis para POST, separadas por vírgula |
| POSTGRES_* | Configuração de banco existente |

Quando DEBUG=True e as listas não forem definidas, ambas permitem exatamente `http://localhost:4200` e `http://127.0.0.1:4200`. Quando DEBUG=False, ambas têm padrão vazio. Valor vazio explícito também desabilita a lista em desenvolvimento. Exemplo local de origem única: definir ambas as variáveis como `http://localhost:4200`.

`CORS_ALLOW_ALL_ORIGINS=False`, `CORS_ALLOW_CREDENTIALS=True`, sem regex permissiva de origens. Não definir wildcard com credenciais. O backend só devolve Access-Control-Allow-Origin para uma origem permitida. Configurar HTTPS, ALLOWED_HOSTS e as duas listas explícitas com domínios aprovados para produção. A configuração não relaxa Secure/SameSite para acomodar cenários cross-site.

Nenhum modelo ou migration foi criado ou alterado. django-cors-headers não requer migrations próprias. Nenhuma migration foi aplicada em banco existente. Um ambiente Python independente foi criado em `.venv` deste worktree, ignorado pelo Git, usando `uv sync --frozen`.

## Google Login: decisão e preparação, sem ativação

A opção recomendada é django-allauth para fluxo server-side de Authorization Code/OIDC, preservando sessão Django e sem OAuth implementado manualmente. A biblioteca informa suporte a Django 4.2+ e às versões Python do projeto em seus [requisitos oficiais](https://docs.allauth.org/en/latest/installation/requirements.html). O [provider Google](https://docs.allauth.org/en/latest/socialaccount/providers/google.html) documenta seu cadastro, callback e opção de PKCE; há também um [provider OIDC genérico](https://docs.allauth.org/en/latest/socialaccount/providers/openid_connect.html).

**Estado atual:** django-allauth não foi instalado nem registrado. Não há rota Google, callback, SocialApp, criação/vinculação de conta ou validação de ID token nesta entrega. As URLs propostas abaixo retornam 404. Os campos `GOOGLE_OIDC_CLIENT_ID`, `GOOGLE_OIDC_CLIENT_SECRET` e `GOOGLE_OIDC_CALLBACK_URL` estão apenas reservados/comentados no `.env.example`; não são consumidos pelo código. Preenchê-los não ativa autenticação. Não há fluxo funcional simulado.

Faltam decisões necessárias para ativação:

- Domínio/esquema público do backend e origem de retorno Angular; definição de proxy e HTTPS.
- Projeto Google, consent screen, client ID e segredo fornecidos fora do repositório.
- Política de admissão: contas previamente aprovadas ou cadastro aberto, domínios permitidos e tratamento de contas existentes.
- Política de vinculação explícita, com reautenticação da conta local; email coincidente não basta.
- Revisão e fixação da versão da biblioteca e escolha entre provider Google e OIDC genérico para cumprir integralmente os requisitos de state, nonce e validação de tokens.

URLs candidatas, **ainda não implementadas**, se for adotado o provider Google no prefixo `/accounts/`:

- Desenvolvimento: `http://localhost:8000/accounts/google/login/callback/` ou `http://127.0.0.1:8000/accounts/google/login/callback/`, conforme hostname escolhido e cadastro exato no Google.
- Produção: `https://<dominio-publico-do-backend>/accounts/google/login/callback/`.
- Origem JavaScript a registrar conforme o fluxo adotado: origem Angular aprovada, por exemplo `http://localhost:4200`.

Se for escolhido o provider OIDC genérico, a biblioteca usa outra família de URLs; o callback final deverá ser obtido por reverse e cadastrado exatamente, sem reutilizar automaticamente o exemplo do provider Google. O retorno pós-login ao Angular deverá ter destino fixo/allowlist, sem redirecionamento arbitrário fornecido pelo cliente.

Na implementação futura, carregar segredos por ambiente/cofre e condicionar a inclusão do provider/rotas à configuração completa e validada. Não duplicar a configuração do mesmo cliente em settings e SocialApp. Manter ModelBackend e as views nativas existentes. A adoção de allauth introduzirá dependências e migrations de account/socialaccount, exigindo revisão e plano de aplicação separado; nada disso foi aplicado aqui.

Requisitos de segurança para liberar o fluxo: usar state vinculado à sessão e consumido uma única vez; gerar/validar nonce conforme o provider/versão adotado; habilitar PKCE quando suportado; validar emissor, audiência, expiração e assinatura conforme o fluxo e a biblioteca; rejeitar callbacks trocados/repetidos e tokens adulterados. Não aceitar ID token do frontend como atalho. A validação negativa desses requisitos deve fazer parte dos testes de ativação: ela **não foi comprovada nesta entrega**, pois o provider permanece ausente.

Manter `SOCIALACCOUNT_EMAIL_AUTHENTICATION=False`, `SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT=False`, `SOCIALACCOUNT_LOGIN_ON_GET=False` e `SOCIALACCOUNT_STORE_TOKENS=False`, salvo decisão posterior revisada. Essas opções são recomendadas para a futura configuração, não settings ativos desta aplicação. O risco de login/vinculação por email e o início por POST são descritos na [configuração oficial do allauth](https://docs.allauth.org/en/latest/socialaccount/configuration.html). Contas externas nunca devem receber is_staff, is_superuser, grupos ou `etl.view_all_audit` automaticamente.

## Perfis futuros e limites de implantação

Administrador, analista e visualizador ainda não são perfis implementados. Grupos Django podem organizar concessões futuras, mas um visualizador somente leitura exige regras de autorização por operação nos endpoints de comando, além do isolamento por proprietário. Não basta retornar um rótulo em me. Nenhuma mudança estrutural de permissões foi feita.

Antes de produção: revisar hosts, TLS e confiança no proxy, rate limiting distribuído, duração/expiração de sessão, política de cookies para o domínio real e smoke no navegador. Não habilitar SameSite=None nem desabilitar CSRF para resolver integração. Cookies HttpOnly não eliminam o risco de XSS realizar ações na sessão; o frontend deve manter suas proteções de renderização.

A implantação não foi realizada. Não há promessa de Google Login pronto, testes com provedor real ou configuração cross-site de terceiros. As rotas REST estão preparadas para revisão e consumo futuro sem modificar Angular.

## Validação

Os testes de `tests/test_auth_api.py` usam Client com enforce_csrf_checks=True, login/logout reais, cookies e PostgreSQL isolado. Cobrem anonimato, payloads e JSON inválidos, conta inativa, sessão/CSRF rotacionados, cookie antigo e sessão expirada, ausência de privilégios novos, projeção pública, permissões diretas/grupos, compatibilidade com login HTML, isolamento operacional/auditoria, CORS/preflight/origens recusadas, Secure/HttpOnly/SameSite, throttle e Google sem rotas mesmo com variáveis reservadas preenchidas.

Na validação inicial, o PostgreSQL temporário foi `primora-backend03-auth-tests-20261124`, porta 55439, banco `primora_auth_b03`, sem volumes e com dados em tmpfs. Pytest cria seu próprio banco de testes; nenhum banco preexistente foi modificado. Os testes não chamam Google ou outro provedor externo.

Com um banco exclusivo configurado por POSTGRES_*, executar no worktree:

```powershell
uv sync --frozen
.\.venv\Scripts\python.exe -m pytest tests/test_auth_api.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
git diff --check
```

### Validação inicial, antes das correções finais

Validação em 24/11/2026, com Python 3.12.16, Django 5.2.18, DRF 3.18.3 e PostgreSQL 17 isolado:

| Verificação | Resultado |
| --- | --- |
| Testes específicos de autenticação | 62 aprovados em 35,88 s |
| Suíte completa | 1.159 aprovados em 364,23 s |
| Django check | Sem problemas |
| `makemigrations --check --dry-run` | Nenhuma alteração detectada |
| Ruff e formatação dos arquivos Python/documentação desta entrega | Aprovados |
| `git diff --check` | Aprovado |
| Lock de dependências | Apenas django-cors-headers 4.9.0 adicionado; versões anteriores preservadas |

Nenhuma regressão foi detectada nos testes executados. Os checks globais de estilo permanecem com pendências anteriores, preservadas: I001 em `apps/api/views/importacao_commands.py` e formatação nesse arquivo, em `tests/test_api_import_commands.py` e em um bloco Python de `docs/etapa-5c-exportacao-gold.md`. Esses três arquivos continuam idênticos ao HEAD.

Arquivos da entrega: `.env.example`, `apps/api/urls.py`, `config/settings.py`, `pyproject.toml`, `uv.lock`, `apps/api/views/auth.py`, `tests/test_auth_api.py` e esta documentação. O contêiner PostgreSQL exclusivo é encerrado e removido após a validação, sem remover bancos ou volumes preexistentes. O ambiente `.venv` do worktree fica disponível para revisão. Não houve commit, push, merge, rebase, alteração Angular ou aplicação de migrations em banco existente.

Veredito: autenticação REST por sessão concluída e validada para revisão técnica; Google permanece somente planejado e desabilitado. A implantação e o consumo pelo Angular exigem as decisões e o smoke de navegador descritos acima. Nenhuma publicação foi autorizada ou executada nesta etapa.

## Correções finais após revisão de segurança

A implementação e os oito arquivos anteriores foram preservados. Nesta rodada mudam somente `apps/api/views/auth.py`, `tests/test_auth_api.py` e esta documentação. O login HTML, Angular, modelos, migrations e contratos JSON não foram modificados.

### Ordem das verificações e cota por método

Na view REST, o DRF executa autenticação e CSRF, permissões e throttle antes do handler. O parser e a validação do payload são acionados no handler POST. Assim, a ordem efetiva para um login normal é:

1. SessionAuthentication explícita da view e verificação CSRF Django, inclusive para anônimos; token, cookie, origem/referer conforme HTTP/HTTPS.
2. Permissão da view; login usa AllowAny, sem dispensar o CSRF anterior.
3. Throttle: somente POST recebe uma chave. GET, HEAD, OPTIONS, PUT, PATCH e DELETE não consomem a cota.
4. Handler permitido; leitura de JSON, validação de campos e AuthenticationForm.
5. Se as credenciais forem válidas, login Django e rotação de CSRF/sessão conforme suas regras existentes.

POST sem CSRF válido retorna 403 antes de consultar/consumir a cota, mesmo quando ela já está esgotada. Portanto, o 403 não permite concluir se há cota disponível. Não é um bypass de credenciais: o formulário não é processado. POST com CSRF válido, mas cota esgotada, retorna 429 antes de verificar payload ou senha. POST com CSRF válido e cota disponível consome uma tentativa mesmo se o payload/JSON estiver inválido; nenhuma validação de credenciais é executada após schema inválido.

| Método em `/api/v1/auth/login/` | Com cota disponível | Com cota esgotada | Consome cota? |
| --- | --- | --- | --- |
| GET / HEAD | 405 | 405 | Não |
| OPTIONS | 200 | 200 | Não |
| PUT / PATCH / DELETE, CSRF válido | 405 | 405 | Não |
| Método inseguro sem CSRF válido | 403 | 403 | Não |
| POST com CSRF válido | 200, 400 ou erro aplicável | 429 | Sim, se admitido pelo throttle |

OPTIONS de preflight CORS pode ser respondido pelo middleware antes da view, conforme a origem configurada, sem consumir cota nem autenticar. Nenhum GET/HEAD inicia ou encerra autenticação. A chave continua `throttle_auth_login_<REMOTE_ADDR>`; não foi introduzida confiança em X-Forwarded-For ou outros headers controláveis pelo cliente.

A janela é de 60 segundos. O teste usa relógio controlado: uma cota preenchida no instante 1000 permanece bloqueada em 1059,999 e admite novo POST em 1060, sem sleeps reais. O throttle mantém as limitações de concorrência do SimpleRateThrottle: um cache compartilhado, sozinho, não torna atômica sua sequência de leitura/modificação/escrita.

### Testes de campos adicionais, cache e sessão

Os casos anteriores de `is_staff`/`id_token` agora usam credenciais válidas. Casos adicionais fazem controle positivo do login sem campos extras, exigem 400 com os campos proibidos, verificam conta integralmente preservada e impedem que o fluxo chegue ao formulário de autenticação. Não é criado usuário, sessão autenticada, grupo ou permissão; tokens Google diretos não são processados. O provider continua ausente.

O throttle nos testes usa um LocMemCache próprio, com namespace aleatório por teste, ligado apenas à classe LoginThrottle durante sua execução. A limpeza final atinge somente esse namespace, nunca o cache padrão da aplicação. O teste de isolamento usa também um backend padrão temporário próprio, mantém sentinelas em namespaces distintos e verifica sua preservação durante o throttle e após a limpeza do namespace interno. Nenhum teste precisa limpar um cache compartilhado de implantação.

A regressão de sessão verifica sete rotas protegidas de importação, execução e auditoria antes e depois do logout REST, incluindo tentativa de reutilizar o cookie antigo. O comando de processamento permanece recusado após logout sem escrita ETL. A troca de conta invalida a chave anterior, elimina dados da primeira sessão e troca corretamente o escopo de propriedade. Desativar o usuário autenticado impede acesso na próxima requisição. Falhas de credenciais preservam o segredo CSRF, a sessão anterior quando existente e os dados da conta; o mesmo token continua utilizável até um login válido rotacioná-lo.

Os testes também relaxam em memória os defaults globais de autenticação/permissões do DRF e confirmam que as views explícitas continuam exigindo CSRF e autenticação. Todos os 62 casos anteriores foram preservados e fortalecidos quando necessário.

### Limites que permanecem obrigatórios antes de produção

O throttle atual é **somente uma proteção inicial de desenvolvimento**. O login HTML não tem a mesma limitação e não foi alterado. O cache local não oferece controle distribuído. A identificação de IP exige configuração confiável do proxy; agrupar pelo IP do proxy/NAT pode bloquear usuários legítimos. Proteção abrangente contra brute force, incluindo os caminhos HTML e REST, contadores/políticas adequados, concorrência, monitoramento e política de proxy, continua sendo requisito de produção.

A integração Angular ainda exige teste em navegador real para cookies, CORS, withCredentials e renovação de X-CSRFToken; Client do Django não comprova essas políticas do navegador. Google Login permanece desabilitado, sem rotas ou validação simulada de tokens. Esta entrega não declara prontidão para produção.

### Resultado da validação final

Executada em 24/11/2026 na branch `dev/backend-rodrigo`, mantendo o HEAD `fa79d0a37aeabcdb8154106d9e0339aacdcbf561`:

| Verificação | Resultado |
| --- | --- |
| Testes específicos Backend 03 | 92 aprovados em 56,63 s; 62 anteriores preservados e 30 casos adicionais |
| APIs Backends 01 e 02, execução separada | 322 aprovados em 189,10 s |
| Suíte completa | 1.189 aprovados em 425,14 s |
| Django check | Sem problemas |
| `makemigrations --check --dry-run` | Nenhuma alteração detectada |
| Ruff e formatação da entrega | Aprovados |
| `git diff --check` | Aprovado |

A suíte completa inclui os testes específicos; as contagens das linhas não devem ser somadas como casos distintos. As APIs anteriores foram verificadas explicitamente com `test_api.py`, `test_api_import_commands.py`, `test_api_processamento.py`, `test_api_processamento_reliability.py`, `test_review_api.py` e `test_audit_api.py`.

A rodada final usa somente o contêiner exclusivo `primora-backend03-final-tests-20261124`, PostgreSQL 17, porta 55439, sem volumes persistentes e com dados em tmpfs. O banco-base temporário `primora_auth_b03_final` foi usado para autenticação/suíte completa; `primora_api_b03_final`, também criado nesta rodada, isolou a execução separada das APIs anteriores. Pytest usou bancos de teste próprios. O contêiner é encerrado e removido após a validação; bancos e volumes anteriores à tarefa permanecem preservados.

A revisão final não identificou bypass de CSRF/autorização nos caminhos inspecionados e testados. Não houve regressão detectada nem falha remanescente. Permanecem as pendências preexistentes de estilo nos três arquivos já registrados; eles não foram modificados. O resultado não substitui validação em navegador nem certifica produção.

Veredito: correções concluídas e prontas para revisão e autorização de commit. Permanecem sem commit e sem publicação. A proteção de brute force para produção, o proxy confiável, a integração Angular no navegador e a futura ativação de Google continuam sujeitos às pendências documentadas.
