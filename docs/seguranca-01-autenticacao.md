# Segurança 01 — Proteção dos pontos de login

## Diagnóstico

O REST limitava dez POSTs por minuto por par de rede direto, usando o throttle do DRF com cache em memória. O login HTML do Django e o do Admin não aplicavam esse limite. O Angular usa `GET` e `POST /conta/entrar/`, verifica a sessão pela API e termina a sessão em `POST /conta/sair/`. Também existe logout REST em `POST /api/v1/auth/logout/`. Não há rota pública de recuperação de senha. A troca de senha padrão do Admin permanece autenticada e sujeita à política de acesso do Admin.

## Política

| Entrada | Controle |
| --- | --- |
| `POST /api/v1/auth/login/` | CSRF do DRF, reserva por origem, validação do JSON, reserva por conta e origem, autenticação Django |
| `POST /conta/entrar/` | CSRF Django, mesmas reservas, formulário e sessão Django |
| `POST /admin/login/` | Política de rede do Admin e CSRF Django antes das reservas, formulário Django exige staff ativo |

A origem comporta 10 POSTs por janela. O par conta e origem comporta 5 submissões com nome de usuário válido como chave. As janelas duram 60 segundos a partir da primeira reserva de cada contador. A origem pode ser IPv4 ou o prefixo IPv6 `/64`. As reservas são feitas antes da verificação da senha e incluem tentativas bem-sucedidas. Isso limita a concorrência da autenticação e aplica a mesma política a contas existentes e inexistentes. Requisições limitadas não prorrogam a janela e recebem `429` com `Retry-After`. A origem pode ser debitada mesmo quando o par já está no limite. Outra origem tem seu próprio contador. Logout e requisições recusadas por CSRF ficam fora da contagem.

As chaves no cache são HMAC de origem e identificador normalizado, com domínio próprio e a chave Django. A normalização aplica NFKC, remove espaços nas extremidades e faz case folding para agrupar variações no limite. A verificação da senha continua com o Django e usa o identificador fornecido pelo formulário. Senhas não entram nos contadores nem nos logs desta proteção. Uma falha no armazenamento produz `503` genérico antes de verificar credenciais.

## Configuração por ambiente

| Ambiente | Contadores | Admin |
| --- | --- | --- |
| `DJANGO_DEBUG=True` | Alias LocMem separado, sincronizado no processo. Para uso local. | Ativo por padrão, com acesso em `127.0.0.1` e `::1`. |
| `DJANGO_DEBUG=False` | Tabela `core_loginattemptbucket` no PostgreSQL configurado. | Desativado por padrão. |

Antes de uma publicação futura, aplique as migrations no banco destinado ao deploy. A migration `core.0001_loginattemptbucket` cria a tabela de contadores, sua chave primária e o índice de expiração. A aplicação precisa de `SELECT`, `INSERT` e `UPDATE`. A identidade que executa a limpeza também precisa de `DELETE`. A chave primária e `ON CONFLICT DO NOTHING` serializam a criação da linha. `SELECT FOR UPDATE` serializa a decisão sobre cada contador. A instrução que aplica a janela usa o relógio PostgreSQL depois de adquirir o bloqueio. Uma recusa arredonda o tempo restante para cima, com mínimo de um segundo, e preserva a expiração.

A reserva usa `lock_timeout=250ms` e `statement_timeout=1s` por meio de configuração local à transação. O primeiro limita a espera por bloqueio, e o segundo limita cada instrução. O sucesso restaura os valores do chamador quando existe uma transação externa. O erro desfaz a operação e suas configurações por rollback da transação ou do savepoint. O login retorna `503` genérico após timeout. A reserva por origem pode ter sido gravada antes de uma falha na reserva por conta e origem. As duas mantêm sua atomicidade individual. O limite de conexão e o tempo total da requisição continuam sujeitos à configuração do ambiente. Mantenha os logins fora de transações externas longas, que podem reter os bloqueios além da reserva.

O padrão usa `REMOTE_ADDR`. Configure `DJANGO_LOGIN_TRUSTED_PROXY_NETWORKS` apenas para os CIDRs específicos dos pares diretos sob controle da implantação. Esses proxies precisam **sobrescrever** `X-Forwarded-For` com um único IP verificado. Se o par estiver na lista e o IP encaminhado estiver ausente, for inválido ou for do próprio conjunto de proxies confiáveis, o login recebe `503` e o Admin fica indisponível para esse acesso. Headers encaminhados por outros pares são ignorados. Sem configuração de confiança, clientes que compartilham o mesmo proxy também compartilham a quota de origem.

Para habilitar o Admin fora do desenvolvimento, configure `DJANGO_ADMIN_ENABLED=True` e `DJANGO_ADMIN_ALLOWED_NETWORKS` com os CIDRs específicos da rede de gerenciamento. O controle se aplica às rotas do Admin, inclusive a usuários já autenticados. Evite usar redes de ingresso público do proxy como redes de gerenciamento. Mantenha o Admin desativado em uma demonstração pública sem rede administrativa verificável.

## Revisão independente e homologação

| Achado | Tratamento |
| --- | --- |
| R01 | A aplicação conserva a política explícita de pares confiáveis, rejeita endereços inválidos e ignora o header de pares fora da lista. A identidade recebida no Render ainda precisa ser homologada. |
| R02 | As instruções de reserva passaram a ter limites locais de espera e execução. Os testes forçam ambos os timeouts e verificam rollback e restauração da conexão. |
| R03 | Os limites de 10 por origem e 5 por conta e origem foram mantidos. IPv4 mapeado compartilha a quota IPv4 e IPv6 compartilha o prefixo `/64`. Bloqueio colateral na mesma rede e tentativas distribuídas continuam possíveis. |
| R04 | A decisão pela janela ocorre depois do bloqueio da linha, inclusive na corrida de criação. O teste controla uma expiração enquanto outra conexão espera. |
| R05 | A limpeza foi retirada do caminho de autenticação. O comando de manutenção usa lotes idempotentes, transações curtas e `SKIP LOCKED`. |
| R06 | Admin permanece desativado por padrão em produção. A troca de senha padrão ainda verifica a senha atual fora desta quota e exige sessão de staff, rede permitida e CSRF. Esse é um risco residual de sessão administrativa comprometida. |

Em um ambiente de homologação autorizado com dados sintéticos, mantenha o Admin desativado e comece com `DJANGO_LOGIN_TRUSTED_PROXY_NETWORKS` vazio. Use informação temporária de diagnóstico restrita ao operador para identificar o par direto e se `X-Forwarded-For` está ausente, contém um IP ou contém uma cadeia. Limite a coleta a metadados de rede e descarte-a ao concluir. Faça as verificações de dois clientes controlados em redes distintas. Confirme se o último componente confiável sobrescreve o valor recebido do cliente com um único IP que ele próprio verificou. Confirme também que o backend só recebe tráfego do ingresso esperado e que Django reconhece HTTPS, aceita o CSRF legítimo e mantém cookies seguros.

Preencha a allowlist de proxies somente após confirmar esses requisitos. Valide que cada origem controlada tem seu próprio contador e que um header fornecido pelo cliente não altera a origem observada. Se o ingresso só fornecer cadeias ou não houver como garantir a sobrescrita, a configuração atual não pode assumir esse contrato. Trate a quota compartilhada por par direto ou o `503` de formato inválido como bloqueadores de homologação. Nenhuma configuração do Render foi ativada nesta etapa.

## Manutenção gratuita

Execute `uv run python manage.py limpar_quotas_login --max-batches 20` em uma sessão operacional autorizada com acesso ao banco de destino. Em desenvolvimento, use um PostgreSQL descartável para ensaiar. O comando remove até 256 linhas expiradas por transação, pula linhas ocupadas e encerra ao processar um lote incompleto ou atingir o máximo. Uma nova execução pode remover linhas que estavam ocupadas. A limpeza tem limites próprios por instrução. Uma falha preserva os lotes já confirmados. O comando pode ser executado manualmente ou por uma automação gratuita já disponível e autorizada, com as credenciais mantidas no ambiente. Se a infraestrutura gratuita não oferecer um caminho operacional para executá-lo, registre isso antes de aceitar tráfego real.

## Alternativas e limites

- O throttle do DRF cobre suas próprias views e o cache local é separado por processo. Por isso é inadequado como limite compartilhado de produção.
- Um bloqueio só por nome de usuário permitiria a terceiros esgotar a quota de uma conta a partir de qualquer origem. O par conta e origem limita esse efeito, mas usuários da mesma rede podem compartilhar limites e tentativas distribuídas ainda exigem controle na borda.
- Redis compartilhado dispensaria escrita no PostgreSQL. O PostgreSQL disponível no projeto atende ao caso sem um serviço adicional. A proteção adiciona até duas reservas por login e depende da disponibilidade do banco. Um controle na borda ainda é útil para limitar tráfego e custo de processamento antes do Django.
- Timeouts globais afetariam consultas do ETL, sessões e outras tarefas. A configuração local limita somente as transações da proteção. A aquisição explícita do bloqueio requer mais instruções que o UPSERT anterior, mas permite iniciar a janela depois de adquirir a linha. Cada reserva em uma linha existente configura os limites e executa um bloqueio e uma atualização condicional. Se for recusada, consulta também o tempo restante.
- A limpeza oportunista mantinha uma operação de deletar registros no caminho de login. Executar a limpeza como comando torna o custo do login mais previsível. O operador passa a ser responsável pela frequência da manutenção.
- No Render Free, é necessário confirmar o contrato de encaminhamento dos IPs e testar as quotas pelo proxy real. O PostgreSQL Free do Render tem expiração e restrições de capacidade. O uso de LocMem em desenvolvimento não representa o comportamento de múltiplos workers. [Render Free](https://render.com/docs/free) · [Render e proxies confiáveis](https://render.com/articles/how-to-proxy-analytics-through-your-own-domain)

## Verificação

`tests/test_login_security.py` cobre respostas genéricas nas três entradas, repetição de falhas, expiração sem espera, contas e origens distintas, encaminhamento confiável, recusa do Admin fora da rede permitida, CSRF, sessão, logout e isolamento dos dados de upload. Os testes PostgreSQL verificam consumo compartilhado entre entradas, atomicidade entre conexões, recuperação por expiração, limpeza e falha fechada no acesso ao armazenamento. Os testes REST existentes continuam verificando o contrato do login, CSRF e os códigos de resposta.

Execute a suíte somente com PostgreSQL local descartável. A leitura de arquivos em desenvolvimento e os testes podem usar cache local. A migração e os testes da política compartilhada devem usar o banco descartável.

```text
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest tests/test_login_security.py tests/test_auth_api.py tests/test_openapi.py
```

Referências técnicas. [Transações Django](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) · [Cache Django](https://docs.djangoproject.com/en/5.2/topics/cache/) · [CSRF Django](https://docs.djangoproject.com/en/5.2/ref/csrf/) · [Admin Django](https://docs.djangoproject.com/en/5.2/ref/contrib/admin/) · [Timeouts PostgreSQL](https://www.postgresql.org/docs/17/runtime-config-client.html) · [Relógios PostgreSQL](https://www.postgresql.org/docs/17/functions-datetime.html) · [Bloqueio de linhas e SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html).

O PostgreSQL 17 descartável passou nos 17 testes específicos com o custo padrão de senha e nos 1.356 testes da suíte completa com PBKDF2 reduzido para 2.000 iterações apenas no processo do pytest. Django check, consistência da migration e validação OpenAPI também passaram.

Após a revisão, a validação no PostgreSQL 17 descartável passou em 7 testes PostgreSQL específicos, 141 testes direcionados e 1.370 na suíte completa. Os testes direcionados e a suíte completa usaram PBKDF2 de 2.000 iterações somente no processo do pytest. A contenção real produziu SQLSTATE `55P03` e a instrução lenta controlada produziu `57014`. Foram verificados o `503` sanitizado, o rollback, a restauração dos parâmetros locais, a expiração após espera, o `Retry-After` e a limpeza de registros expirados. Django check, consistência de migrations, OpenAPI sem avisos, Ruff e `git diff --check` passaram.
