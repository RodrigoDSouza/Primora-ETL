# Segurança 02 — HTTPS, proxy e preparação para Render

## Arquitetura e escopo

O desenho de homologação é navegador → ingresso HTTPS do Render → Django/WSGI e WhiteNoise → PostgreSQL. O navegador deve alcançar a aplicação, `/conta/` e `/api/v1/` pela mesma origem. WhiteNoise serve os assets coletados no build. Os originais enviados continuam privados. O proxy de desenvolvimento do Angular não é parte da implantação. A entrega do frontend pela mesma origem ainda precisa de validação.

Esta etapa trata SEC-03 e prepara R01, decorrente de SEC-02. Continuam relevantes SEC-01 para persistência, SEC-04 para privilégios e TLS do PostgreSQL, SEC-05 para capacidade, SEC-06 para retenção e logs e SEC-07 para dependências. [Segurança 01](seguranca-01-autenticacao.md) · [Estratégia de testes e deploy](arquitetura/estrategia-testes-deploy.md)

## Compatibilidade com a aplicação existente

O Angular usa URLs relativas. O fluxo atual obtém o cookie por `GET /conta/entrar/`, envia o formulário para `POST /conta/entrar/` e verifica a sessão em `GET /api/v1/importacoes/`. O serviço também prevê `POST /conta/sair/`. O Angular lê `csrftoken` e usa `X-CSRFToken`. Em desenvolvimento, o proxy encaminha `/api` e `/conta` ao Django. O login REST continua separado, e o Admin mantém a autenticação padrão do Django com a política da Segurança 01.

As opções novas de confiança HTTPS, redirect e HSTS ficam inativas com `DEBUG=True`, inclusive quando as variáveis de deploy estão presentes. As origens locais e o HTTP permanecem disponíveis. A comparação do OpenAPI 3.0.3 normalizado com o HEAD mostrou igualdade integral para as 24 operações. Os endpoints, o schema operacional e a integração Angular foram preservados.

Forçar HTTPS num Django local que oferece só HTTP impediria a navegação. Tornar `csrftoken` indisponível ao JavaScript quebraria o envio do header pelo Angular. Publicar o frontend em outra origem, confiar em headers sem comprovação ou ativar redirect quando o ingresso entrega o esquema incorreto também pode interromper a autenticação. Essas opções ficam fora da ativação nesta etapa. Uma topologia diferente requer validação no navegador antes de mudar o ambiente.

### Navegador e verificações pendentes no Render

O ensaio local passou no Edge headless, usando o Angular CLI a partir de uma cópia isolada do frontend, Django com `DEBUG=True` e PostgreSQL descartável. O proxy manteve as rotas originais e apontou para portas isoladas. O formulário Angular autenticou, navegou para importações e obteve HTTP 200 na API. Foram conferidos os atributos dos cookies em HTTP e a sessão após recarregar a página. Um POST de logout HTML feito no navegador, com o token CSRF, devolveu a API ao estado 403. O fluxo de logout foi exercitado pelo endpoint no navegador, pois o serviço Angular atual não tem um acionador de logout na interface.

Em um navegador autorizado pelo ingresso HTTPS real, verifique login, erro de credenciais e de CSRF, navegação para importações, persistência da sessão após recarga, upload sintético e logout. Verifique a cadeia de redirects e os atributos dos cookies, em perfil sem política HSTS anterior e depois com HSTS curto. A validação local por navegador cobre somente o caminho HTTP de desenvolvimento. Os testes Django sintéticos não reproduzem o comportamento do navegador sob o ingresso do Render.

## Configuração por ambiente

| Ajuste | Desenvolvimento | Homologação e futura publicação |
| --- | --- | --- |
| `DJANGO_DEBUG` | `True` no exemplo local | `False`, com cookies de sessão e CSRF marcados `Secure`. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Hosts exatos, sem esquema ou porta. Wildcards e padrões por sufixo são recusados com debug desativado. Confirme também o host do health check. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` e `DJANGO_CORS_ALLOWED_ORIGINS` | Origens locais existentes | Vazios por padrão. Quando necessários, informe origens HTTPS exatas, com porta se aplicável. |
| `DJANGO_HTTPS_PROXY_NETWORKS` | Vazio | Vazio até homologar o esquema encaminhado e os CIDRs dos pares imediatos. |
| `DJANGO_LOGIN_TRUSTED_PROXY_NETWORKS` | Vazio | Vazio até homologar o IP do cliente independentemente do esquema. |
| `DJANGO_SECURE_SSL_REDIRECT` | `False` | Começa em `False` quando a borda comprovar redirecionamento HTTPS. Ative em Django somente após conferir o esquema e a ausência de loops. |
| `DJANGO_SECURE_HSTS_SECONDS` | `0` | Começa em `0`. Após confirmar HTTPS, ensaie um valor curto, como `300`, e aumente gradualmente. `includeSubDomains` e `preload` permanecem desativados. |
| Swagger e Admin | Padrões da Segurança 01 | Desabilitados por padrão. Se precisar do Swagger, habilite modo restrito a staff ativo. Mantenha o Admin desativado no ingresso público. |

A sessão segue `HttpOnly` e `SameSite=Lax`. O cookie CSRF segue legível pelo JavaScript para o cliente atual e usa `SameSite=Lax`. CORS com credenciais fica restrito à API e às origens explícitas. CORS e a origem confiável de CSRF não substituem o token nem tornam cookies Lax disponíveis entre sites. Com terminação TLS no proxy e esquema HTTP no Django, a origem HTTPS legítima pode exigir configuração explícita em `DJANGO_CSRF_TRUSTED_ORIGINS`. A inspeção de Referer do Django para POST HTTPS sem Origin depende de o Django reconhecer HTTPS. [Checklist Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) · [CSRF Django](https://docs.djangoproject.com/en/5.2/ref/csrf/)

O middleware valida Host antes de SecurityMiddleware e WhiteNoise. Host e porta encaminhados são ignorados. Com uma allowlist HTTPS explícita, o middleware aceita o valor exato `https` de um par direto autorizado e o converte em um marcador interno. Django consulta esse marcador com `SECURE_PROXY_SSL_HEADER`. O header HTTP bruto, listas e valores ambíguos não recebem confiança. A allowlist de esquema não habilita confiança em `X-Forwarded-For`.

O servidor WSGI/ASGI também precisa respeitar essa fronteira. Confirme se ele traduz headers brutos em esquema ou endereço antes de Django. Em um eventual Gunicorn, use `secure_scheme_headers = {}` se a tradução de esquema ficar com Django e verifique o comportamento da versão escolhida. Ativar redirect no Django enquanto o ingresso envia HTTPS como HTTP pode gerar loop. O Render documenta redirecionamento na borda. Isso não comprova os headers recebidos pelo projeto. [Proxy no Django](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header) · [Gunicorn](https://gunicorn.org/reference/settings/#secure_scheme_headers) · [TLS no Render](https://render.com/docs/tls)

## Checklist de homologação autorizada

1. Use contas e arquivos sintéticos. Comece sem allowlists de proxy, redirect Django ou HSTS. Verifique o salto HTTP → HTTPS na borda, o hostname, o health check e a entrega HTTP de CSS e JS do WhiteNoise após `collectstatic`.
2. Observe o `REMOTE_ADDR` visto pelo Django e se `X-Forwarded-Proto` e `X-Forwarded-For` estão ausentes, contêm um valor ou contêm uma cadeia. Use diagnóstico temporário, restrito ao operador. Guarde somente o formato, a indicação de CIDR correspondente e rótulos de origem pseudonimizados com chave efêmera. Descarte a chave e o diagnóstico após a verificação. Mantenha IPs completos, cookies, tokens e senhas fora de logs públicos e relatórios.
3. Use dois clientes controlados em redes diferentes. Confirme se o último proxy remove ou sobrescreve os valores fornecidos pelo cliente com um esquema e um IP únicos e verificados. Confirme os pares diretos autorizados e que nenhum caminho até o backend contorna esse ingresso. Uma cadeia exige uma camada confiável que a normalize antes de chegar ao Django.
4. Com a evidência, configure as allowlists separadamente. Valide HTTPS no Django, cookies e CSRF. Atingir a quota com a primeira origem deve preservar a segunda. Um header fornecido pelo cliente não pode mudar a origem efetiva nem obter nova quota. Verifique logout após `429` e Admin indisponível.
5. Antes de ativar redirect no Django, verifique HTTP, HTTPS e health check pelo ingresso real. Depois de confirmar estabilidade, ensaie HSTS curto por host. Para retirar uma política já armazenada, aguarde seu vencimento ou envie `max-age=0` por uma camada HTTPS controlada. Configurar zero no Django interrompe o envio do header.

**R01 permanece aberto.** Se todo cliente compartilhar o mesmo `REMOTE_ADDR`, a quota também será compartilhada. Uma cadeia inválida de um par já declarado confiável pode gerar `503` no login. Esses resultados exigem rever o ingresso antes de ampliar a confiança.

## PostgreSQL e manutenção a R$ 0

1. Provisione um banco separado com dados descartáveis. Configure `POSTGRES_*` e TLS segundo o provedor. Prefira `PGSSLMODE=verify-full` com host e CA compatíveis, usando `PGSSLROOTCERT` quando necessário. Verifique a identidade do servidor no caminho efetivo da aplicação.
2. Aplique as migrations com o papel de migração. Em seguida, confira as permissões mínimas do papel de execução. A quota precisa de `SELECT`, `INSERT` e `UPDATE` em `core_loginattemptbucket`. O papel de manutenção também precisa de `DELETE` nessa tabela. Confira ainda os privilégios necessários nas tabelas de sessão e aplicação.
3. Ative a versão depois de migração e conferência dos privilégios. Confirme sessão, logout, quota compartilhada pelos workers e independência entre origens. Com a tabela ausente, os novos logins podem retornar `503`. [TLS libpq](https://www.postgresql.org/docs/17/libpq-ssl.html) · [Deploy no Render](https://render.com/docs/deploys)

Comece com execução manual controlada de `uv run python manage.py limpar_quotas_login --max-batches 20`, de um ambiente que já tenha acesso autorizado, TLS verificado e papel limitado. Uma automação gratuita já disponível pode executar o mesmo comando futuramente com frequência limitada e monitoramento. Se o banco só aceitar conexões privadas e a infraestrutura não fornecer um executor autorizado, a manutenção fica bloqueada. O plano não pressupõe shell remoto, job avulso, scheduler pago ou exposição pública do banco para limpeza. [Render Free](https://render.com/docs/free)

O filesystem do Web Service Free é efêmero. O PostgreSQL Free do Render expira em 30 dias e não tem backups gerenciados. O desenho atual é adequado apenas para uma demonstração descartável com dados sintéticos. Dados reais exigem armazenamento privado durável, retenção e restauração verificável. [Render Free](https://render.com/docs/free)

## Alternativas e verificação

Redirect na borda reduz o risco inicial de loop e exige evidência do ingresso. O uso direto do header bruto do Django foi descartado por dispensar a filtragem por par e formato. A mesma origem simplifica cookies, CSRF e rotas Angular. Publicar sites separados exige validação própria. A manutenção manual permite conferir acesso e privilégios sem contratar um executor.

Os testes locais exercitam defaults, HTTPS direto e por proxy sintético, Host, redirect, HSTS, CORS, CSRF, cookies, Swagger restrito, Admin e independência da confiança de esquema e da quota de IP. A regressão de sessão e quota usa PostgreSQL descartável. O `check --deploy` preserva avisos de redirect e HSTS no perfil de borda. O perfil sintético com HSTS mantém a política deliberadamente limitada ao host.

A regressão final passou com **166 testes** no PostgreSQL 17 descartável, com PBKDF2 reduzido somente no processo de testes. O teste concorrente da quota retornou `LoginUnavailable` na execução que coincidiu com o preparo ou execução do frontend. Em isolamento, ele passou com as configurações do HEAD e com as atuais. A regressão inteira passou novamente depois de encerrar o navegador. A causa específica da oscilação não foi confirmada e a política da quota foi preservada.

Ruff, formatação e `git diff --check` passaram. Com `DEBUG=False` e dados de configuração sintéticos, `check --deploy` emitiu `W004` e `W008` no perfil inicial de borda. No perfil sintético com redirect e HSTS de 300 segundos, emitiu `W005` e `W021` porque os subdomínios e o preload continuam desativados. Nenhum aviso foi silenciado.
