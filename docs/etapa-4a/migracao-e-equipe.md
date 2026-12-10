# Etapa 4A — Migração incremental, validação, esforço e equipe

**Análise:** 04/11/2026. **Apresentação informada:** 01/12/2026.
**Estado:** execução planejada da direção DRF + Angular definida pelo usuário na
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017);
escopo, contratos e disponibilidade ainda sujeitos à revisão. Sem implementação
nesta etapa documental.

Este plano complementa a [arquitetura-alvo](arquitetura-alvo.md). Não autoriza,
por si, mover arquivos, instalar DRF/Angular, alterar dados ou executar publicação.
A implementação começará depois da revisão arquitetural solicitada pelo usuário.
O marco antigo de 15/11/2026 é preservado como histórico; a apresentação informada
para este planejamento é 01/12/2026. O
[complemento de testes e deploy](../arquitetura/estrategia-testes-deploy.md)
detalha alternativas operacionais sem substituir este plano principal ou tornar
as metas de publicação já realizadas.

## 1. Escopo mínimo e estratégia

O produto já contém importação privada, regras de tratamento, snapshots,
reprocessamento e auditoria detalhada. A evolução deve acrescentar adaptadores
REST e a interface Angular sobre esses serviços, sem refazer o ETL. A existência
dos nove módulos-alvo não implica nove apps Django, nove tabelas novas ou nove
funcionalidades completas antes da apresentação.

O mínimo proposto é demonstrar login, upload/pré-validação/confirmação,
tratamento/reprocessamento e consulta de resultados/auditoria pela API versionada
e pelo Angular. As telas Django atuais permanecem operantes durante a transição.
Revisão humana, exclusão lógica, inteligência, exportação completa e analytics
novos não entram automaticamente nesse mínimo.

A primeira fatia deve atravessar autenticação, autorização, serviço existente,
persistência e uma tela Angular. Expandir essa fatia é mais seguro do que
reestruturar todos os diretórios, dividir modelos entre apps e trocar a interface
simultaneamente. A mudança física para `backend/` é um trabalho separado e
condicionado aos controles da seção 3.

## 2. Ordem das próximas etapas e critérios de passagem

Os nomes 4B–4F abaixo são propostas de organização, não etapas já executadas.

| Etapa | Trabalho após revisão | Critério verificável para avançar |
|---|---|---|
| 4A — revisão | Validar limites dos módulos, contratos, escopo de apresentação e disponibilidade da equipe | Decisões aceitas, pendências registradas e nenhuma mudança funcional atribuída a esta etapa documental |
| 4B — base e contratos | Consolidar manualmente a linha de base da branch atual, confirmar estado das migrations, especificar `/api/v1/`, sessão/CSRF, respostas e erros | Checkout de referência reproduzível, inventário de dados/arquivos autorizado, suíte existente aprovada e contrato REST revisado |
| 4C — fatia REST | Instalar DRF somente na implementação aprovada; adaptar serviços de importação, processamento e leitura auditada | Mesmas regras, proprietário, idempotência e histórico nas interfaces Django e REST; testes de autenticação/CSRF e falha confirmados |
| 4D — Angular incremental | Instalar a cadeia de ferramentas compatível apenas na implementação; construir shell, autenticação e telas prioritárias | Navegação integrada usando API real; ausência de regras de ETL duplicadas; erros e estados de execução visíveis |
| 4E — organização física opcional | Mover backend/Compose em uma mudança isolada, preservando packages, modelos e dados | Todos os controles da seção 3 aprovados antes e depois; nenhuma migration de criação/exclusão de tabelas causada apenas pelo movimento |
| 4F — homologação e apresentação | Integrar CI, ambiente de homologação, operação/backup, regressão e roteiro sintético | Pipeline verde, restauro ensaiado em ambiente separado, fluxo completo demonstrável e alternativa Django disponível |

Os trabalhos de contrato, layout Angular com dados sintéticos e desenho de CI
podem ocorrer em paralelo. A integração depende dos contratos de 4B. Se a mudança
física ameaçar a homologação, mantê-la para depois de 01/12: a API e o frontend
podem evoluir com o backend ainda na raiz. Isso preserva a direção arquitetural
sem tornar a reorganização de pastas um pré-requisito funcional da apresentação.

Antes da instalação futura do frontend, prever no `.gitignore` os diretórios
`frontend/node_modules/`, `frontend/dist/`, `frontend/.angular/` e arquivos de
segredos locais. O lockfile escolhido deve ser versionável; arquivos de ambiente
do Angular contêm somente configuração pública. Essas são alterações planejadas,
não realizadas na Etapa 4A.

## 3. Viabilidade e riscos de mover o backend

**Parecer:** viável, mas não é um simples movimento de pastas. O backend pode
ocupar `backend/` preservando os caminhos Python `config.*` e `apps.etl.*`, desde
que o diretório de execução/importação seja configurado. Não adotar
`backend.apps.etl` como novo nome de app só por mudar sua localização física.

O [registro de apps do Django](https://docs.djangoproject.com/en/5.2/ref/applications/)
e as [migrations históricas](https://docs.djangoproject.com/en/5.2/topics/migrations/)
explicam por que nome de pacote, `AppConfig.label` e referências serializadas
precisam continuar resolvíveis. A avaliação abaixo deriva da leitura do código.
As classificações indicam impacto técnico, sem estimar probabilidade estatística.

| Elemento atual | Risco concreto | Controle planejado e prova de aceitação |
|---|---|---|
| `config/settings.py`: `BASE_DIR = ...parent.parent` | Ao descer um nível, `.env`, templates, estáticos e uploads passam a apontar para locais diferentes | Definir explicitamente raiz do repositório e raiz do backend; testar valores resolvidos e acessos antes/depois |
| `.env` e variáveis de processo | Carregar outro arquivo ou perder variáveis pode conectar banco ou armazenamento errados | Preservar o arquivo privado existente; documentar localização e precedência sem imprimir segredos; validar identidade do ambiente antes de migrations |
| `PRIVATE_UPLOAD_ROOT` e `FileField.name` | O padrão atual é `BASE_DIR/data/private_uploads`; mudar a raiz pode tornar originais existentes inacessíveis | Manter `data/` fora de `backend/` e o mesmo diretório privado absoluto; preservar nomes relativos `originais/...`; verificar disponibilidade e hash em amostra autorizada sem publicar conteúdo |
| `apps.etl.storage` na migration `0001` | O carregamento de migrations pode falhar se `PrivateUploadStorage` ou `private_upload_path` forem renomeados/removidos | Manter o módulo e os símbolos históricos ou uma compatibilidade explícita; executar migração desde banco vazio e sobre estado antigo |
| Label `etl`, tabelas, FKs, permissões e migrations `0001`–`0005` | Dividir modelos entre apps pode gerar novas tabelas/content types, quebrar permissões e perder vínculos | Manter modelos/migrations no app `etl`; módulos novos começam como pacotes/fachadas; nenhuma renomeação de label ou customização tardia de usuário nessa mudança |
| `manage.py`, ASGI/WSGI e `DJANGO_SETTINGS_MODULE` | Comandos e implantação podem deixar de importar `config.settings` e `apps.*` | Estabelecer um contrato único de CWD/Python path; verificar `check`, comandos administrativos e inicialização ASGI/WSGI a partir dele |
| `pyproject.toml`, `uv.lock`, `.python-version`, `.venv` | Descoberta de projeto, caminho `readme`, ambiente e versões podem divergir | Escolher conscientemente projeto Python em `backend/` ou configuração na raiz; preservar lock/versões; reconstruir ambiente quando necessário, sem mover cegamente a `.venv` |
| pytest e imports `tests.*` | `testpaths`, fixtures, imports e diretório de execução podem mudar a coleta ou mascarar falhas | Definir novo comando de testes e configuração antes do movimento; comparar coleta e resultados; manter testes originais e suas fixtures sintéticas |
| Templates, estáticos e namespaces `core:`/`etl:` | Django legado pode deixar de renderizar ou links podem quebrar | Preservar arquivos e nomes de URLs até paridade; manter rotas Django e `/api/v1/` coexistindo |
| `compose.yaml` na raiz, sem nome de projeto fixo | Mover para `infra/` pode mudar o projeto e criar outro volume, aparentando um banco vazio | Identificar projeto e nome físico do volume existentes; preservar ambos por configuração explícita; validar o mesmo banco e contagens antes/depois |
| Caminhos relativos de Compose e contexto de build | `infra/` muda a base dos caminhos, a descoberta do `.env` e futuros mounts/builds | Declarar `--project-directory`/`--env-file` ou contrato equivalente; validar configuração resolvida sem expor credenciais; testar montagem persistente |
| README e comandos de operação | Equipe pode iniciar app, banco ou testes no local antigo | Atualizar o roteiro apenas junto à mudança aprovada e ensaiar em máquina/checkout independente |

O Compose atual possui apenas o serviço PostgreSQL, com volume lógico
`postgres_data`; não existe Dockerfile do backend ou pipeline de deploy mantido
no repositório. O nome físico desse volume em um ambiente em execução não foi
consultado nesta análise e não deve ser adivinhado. A configuração futura deve
preservá-lo, sem recriação ou remoção de dados. O efeito de projeto/diretório é
documentado pelo Docker em [nomes de projeto](https://docs.docker.com/compose/how-tos/project-name/),
[volumes](https://docs.docker.com/reference/compose-file/volumes/) e
[opções do Compose](https://docs.docker.com/reference/cli/docker/compose/).
A [precedência de variáveis](https://docs.docker.com/compose/how-tos/environment-variables/envvars-precedence/)
também deve entrar no roteiro operacional.

### Controles antes e depois da mudança física futura

Antes: referência Git conhecida, inventário dos arquivos privados, backup de
banco e uploads com restauro validado, estado das migrations registrado e suíte
existente verde. A fotografia inicial tinha alterações locais da auditoria ainda
não incluídas em commit, como registra o [diagnóstico inicial](diagnostico.md).
Em cada execução futura, conferir o Git novamente e incluir quaisquer alterações
locais aplicáveis; `HEAD` sozinho não representa necessariamente todo o workspace.

Depois: mesmos IDs, tabelas, relações, permissões, versões de regra, hashes e
snapshots; mesmos arquivos privados acessíveis; `makemigrations --check --dry-run`
sem mudanças inesperadas; testes de migration e regressão aprovados. Um movimento
físico não deve exigir criar tabelas equivalentes em novos apps.

Reversão: restaurar a disposição e a configuração anteriores e manter as rotas
Django. Não desfazer migrations antigas nem restaurar um banco sobre gravações
posteriores sem procedimento de recuperação específico. A alteração física
proposta não contém transformação de dados; se passar a conter, deve ser
replanejada como outra mudança.

## 4. Semântica de API, autenticação e transação

Os adaptadores REST chamam os serviços existentes. Upload aceito pode retornar
`201`; confirmação, tratamento e reprocessamento continuam síncronos e retornam
`200` com o estado terminal da execução, inclusive `falhou`. Entradas inválidas,
conflitos de estado e indisponibilidade de infraestrutura terão contratos
distintos, conforme a [arquitetura-alvo](arquitetura-alvo.md). Não anunciar
`202`/jobs em fila sem implementar essa infraestrutura e sua rastreabilidade.

Uma falha tratada pelo serviço já é gravada depois do rollback do savepoint.
Não adicionar uma transação externa ou `ATOMIC_REQUESTS` e então lançar uma
exceção REST que desfaça a execução e seu evento de falha. O teste do adaptador
deve confirmar a persistência por outra conexão após a resposta. A API não
deve emitir evento duplicado quando o serviço já audita a operação.

Preservar Django Authentication, proprietário e a permissão explícita
`etl.view_all_audit`; não converter staff em acesso global a dados. Preferir
Angular e API sob a mesma origem com sessão e CSRF. Atores vêm do usuário
autenticado no backend. O cliente não escolhe autor, executor nem decisor por
JSON. Regras de normalização, limites de upload e autorização permanecem no
backend, inclusive quando o Angular também valida a forma de entrada.

## 5. Estratégia de testes e critérios de aceite

O documento [Auditoria detalhada](../auditoria-detalhada.md#arquivos-e-verificações)
registra **591 testes aprovados em 04/11/2026**, em PostgreSQL 16.15 temporário.
Esse é um resultado histórico da entrega anterior, não uma nova execução da
Etapa 4A nem validação no PostgreSQL 17 do Compose. O antigo
`docs/plano-de-testes.md` contém planejamento inicial e não representa sozinho
a cobertura atual.

| Camada | Reaproveitar e acrescentar na implementação | Aceite |
|---|---|---|
| Regras locais | Suíte de leitores, normalização, datas, telefone, CNPJ e CEP | Mesmas saídas e preservação de bruto; nenhuma regra portada para TypeScript |
| Banco e migrations | PostgreSQL real, migrations antigas, constraints/FKs, JSONB e snapshots | Upgrade desde estados antigos e banco vazio sem mudar autores/valores; não substituir por SQLite |
| Serviços e auditoria | Falha após inserção parcial, concorrência, reprocessamento, replay e autoria | Sem lote parcial, eventos duplicados, atribuição humana automática ou rollback indevido da falha |
| Contratos REST | Serialização, versão, paginação, filtros, códigos e comandos | Tipos e nulos estáveis; IDs/CNPJ/CEP/telefone sem conversão numérica indevida; nenhum caminho privado ou payload integral exposto |
| Autenticação e autorização | Sessão, CSRF inclusive no login, escopo de listagens/detalhes e autoria | Login obrigatório; POST sem CSRF recusado; usuário A não lê/processa dados de B; autor forjado ignorado/recusado |
| Angular | Componentes, serviços HTTP, rotas e estados de tela | Consome contrato; distingue falha/alerta/conclusão, vazio/nulo/desconhecido; lida com sessão expirada e página vazia |
| Integração ponta a ponta | Fluxo sintético de importar, tratar, reprocessar e abrir auditoria | Mesmo arquivo/bruto e versões anteriores preservados; antes/depois e solicitante corretos |
| Integrações externas | Mocks e limites dos clientes atuais | Testes não dependem de internet; nenhuma chamada postal por GET de listagem ou por lógica do Angular |
| Operação | Caminhos, mídia privada, restart, backup/restauro e estáticos | Reiniciar/reimplantar preserva original e banco; uploads sem URL pública; restauração ensaiada fora do ambiente de origem |

Mensagens e respostas de teste devem usar dados sintéticos. Não persistir
segredos em artefatos de CI. O teste de tela Django continua necessário durante
a coexistência; a sua remoção depende de uma decisão futura de descontinuação,
não da simples existência de uma tela Angular.

## 6. Desenvolvimento, CI e deploy propostos

| Ambiente | Organização proposta | Verificação mínima |
|---|---|---|
| Desenvolvimento | PostgreSQL em Compose; backend Python local; Angular local com proxy da API, depois de instalado na etapa aprovada | Um roteiro de inicialização, variáveis privadas por ambiente e mesmo contrato de sessão/CSRF |
| Testes locais | Banco PostgreSQL descartável distinto do banco de trabalho; fixtures e uploads temporários | Regressão, migrations e testes REST antes de integrar mudanças |
| CI | Runner Linux com Python fixado/lock e serviço PostgreSQL 17; job Angular separado com versões e lock definidos posteriormente | Checks, coleta, suíte, build Angular e artefatos sem dados pessoais; nenhuma implantação automática nesta etapa |
| Homologação | Build Angular estático, processo Django de produção, proxy HTTPS/same origin, banco separado e armazenamento privado persistente | Fluxo completo, CSRF/cookies, fallback Django, backup e restauração testados |
| Apresentação | Dados sintéticos, contas preparadas e ambiente validado; cópia local funcional como contingência | Ensaio do roteiro sem depender de chamadas externas ou de serviços recém-criados |

Pipeline futuro: checkout da referência autorizada → dependências reproduzíveis
→ lint/formatação → Django check e verificação de migrations → testes com
PostgreSQL → testes/build Angular → empacotamento → homologação → aceite manual
da implantação. O armazenamento dos originais precisa sobreviver a redeploy;
diretório efêmero de um processo/container não atende a esse requisito.
Banco e arquivo privado exigem recuperação coordenada, não apenas backup SQL.
O [PostgreSQL](https://www.postgresql.org/docs/17/backup.html) documenta mecanismos
de backup/restauro; a política e o ensaio são responsabilidade do projeto.

A proposta de CI pode usar [GitHub Actions para Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
e [serviço PostgreSQL](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
Não há criação de workflow, execução remota, instalação ou publicação nesta
etapa. As cotas e condições do serviço precisam ser confirmadas antes da adoção.

## 7. Estimativa de esforço e capacidade

**Estimativas de engenharia, não horas medidas.** Premissas: os três
desenvolvedores dominam o básico de Python/Django e ao menos um domina Angular;
serviços e modelos existentes são reutilizados; sem migração de esquema de
domínio, fila, IA ou revisão humana; API e telas focam o fluxo mínimo da seção 1.
Dependências/provedor ainda serão escolhidos. Aprendizado, mudanças de contrato
ou exigências de hospedagem podem ampliar estes intervalos.

| Trabalho do mínimo proposto | Pessoa-hora estimada | Motivo do intervalo |
|---|---:|---|
| Revisão, base reproduzível e contratos | 8–14 | Depende da consolidação das mudanças locais e das decisões de autenticação |
| Adaptadores REST e testes de serviço/contrato | 24–40 | Reutiliza o ETL; ainda exige serializers, permissões, erros e testes HTTP |
| Shell Angular e fluxo prioritário | 28–48 | Novas telas e sessão/CSRF; não é apenas converter templates automaticamente |
| CI, configuração e homologação/deploy | 12–24 | Varia com provedor, mídia persistente e familiaridade da equipe |
| Integração, segurança e regressão ponta a ponta | 12–20 | Verifica coexistência, dados preservados e permissões em interfaces diferentes |
| Documentação, roteiro e ensaios | 6–10 | Preparação de contas/amostras, narrativa e plano de contingência |
| **Subtotal** | **90–156** | Trabalho distribuído, não duração de calendário |

Reservar **20–30% de contingência** sobre esse subtotal produz aproximadamente
**108–203 pessoa-hora**. Uma mudança física isolada para `backend/` acrescentaria
estimativamente **8–20 pessoa-hora**, fora do subtotal; não é condição do mínimo.
Não converter esses valores em promessa de entrega nem somar trabalho paralelo
como se três desenvolvedores eliminassem todas as dependências.

Entre 04 e 30/11 há 19 dias de segunda a sexta, antes da apresentação, sem
descontar feriados, outras disciplinas ou compromissos. Como cenário de
capacidade, três pessoas dedicando 2–4 horas/dia forneceriam 114–228 pessoa-hora
brutas; num cenário conservador, reservando 25% para compromissos de agenda e
coordenação fora das atividades técnicas estimadas, restariam cerca de 86–171.
Essa redução de disponibilidade é distinta da contingência de esforço por
integração/defeitos; confirmar as premissas na revisão para não contar a mesma
reserva duas vezes.
A disponibilidade real precisa ser confirmada. O cenário inferior não comporta
o mínimo estimado com contingência: reduzir telas para a fatia essencial e usar
o Django existente nos fluxos restantes, sem reduzir os controles de acesso.

## 8. Custos e decisões de infraestrutura

Não foram levantadas faturas, preços vigentes, créditos, volume real de uso ou
cotação de hospedagem. Logo, não há valor mensal em reais aprovado. A opção
gratuita de um serviço não pode ser assumida como suficiente para PostgreSQL,
processamento pandas e retenção privada dos arquivos.

O [estudo complementar de deploy](../arquitetura/estrategia-testes-deploy.md)
acrescenta referências públicas posteriores de preços e limites gratuitos, com
datas e premissas próprias. Essas consultas não são faturas, orçamento dimensionado
ou contratação; não substituem a cotação do ambiente que será efetivamente usado.

| Cenário | Custos a avaliar | Premissas e limites |
|---|---|---|
| Desenvolvimento/demonstração local | Computador, energia, internet e tempo da equipe | Incremento de licença/hospedagem pode ser R$ 0 se recursos e licenças adequados já existirem; isso não torna trabalho e operação gratuitos |
| Homologação hospedada | Processo backend, banco, persistência privada, frontend/proxy, tráfego e backups | Exige cotação e teste de restart; considerar pausa/inicialização e limites de memória/CPU, sem assumir cotas de plano gratuito |
| Operação contínua | Itens da homologação, domínio/TLS conforme solução, observabilidade, retenção e suporte | Depende do uso e da política de recuperação; não é equivalente a hospedar somente arquivos estáticos Angular |

Modelo de orçamento: **custo do trabalho = soma(horas por pessoa × taxa
acordada)**; **custo de implantação = trabalho de configuração + serviços
iniciais**; **custo mensal = app + banco + armazenamento privado + tráfego +
backup + observabilidade + demais serviços contratados**. Se houver cobrança em
outra moeda, registrar data da cotação, moeda, conversão e encargos aplicáveis,
sem fixá-los aqui. Na revisão, comparar a cotação com memória/CPU do ETL medidos,
tamanho/retenção dos arquivos, usuários concorrentes e tempo aceitável de carga.

O padrão configurável de 50 mil linhas e o limite padrão de upload não são
benchmark de capacidade ou garantia de custo; valores efetivos do ambiente não
foram aferidos nesta análise. Antes de escolher o plano, medir
tempo e pico de memória em dados sintéticos representativos, incluindo pandas,
leitores Excel e CEP opt-in. Arquivos e backups privados continuam excluídos do
Git e dos artefatos públicos de build.

## 9. Calendário proposto até a apresentação

Este calendário supõe revisão rápida e disponibilidade compatível com a seção 7.
Se um critério de passagem falhar, ajustar escopo e datas; não avançar escondendo
regressões. Feriados e disponibilidade ainda não foram descontados.

| Período | Marco proposto | Limite de escopo |
|---|---|---|
| 04–06/11 | Revisão 4A, base e contratos de 4B | Sem reorganização física ou funcionalidades futuras |
| 09–13/11 | Primeira fatia REST com autorização; shell Angular em paralelo | Priorizar importação/execução e sessão; validar pipeline mínimo |
| 16–20/11 | Integração Angular dos fluxos prioritários e auditoria | Reutilizar regras e manter consulta Django como alternativa |
| 23–25/11 | Regressão, homologação e estabilização de contratos | Congelar esquema e escopo; adiar movimento físico se não estiver validado |
| 26–27/11 | Ensaios, correção de bloqueadores e recuperação | Sem módulos novos ou mudanças amplas de arquitetura |
| 28–30/11 | Reserva e preparação final | Manter ambiente e amostra sintética reproduzíveis |
| 01/12 | Apresentação no IFB | Executar roteiro já ensaiado; não depender de deploy inédito no dia |

## 10. Divisão entre três desenvolvedores

As designações são papéis propostos, sem atribuir nomes ou disponibilidade que
não foram informados. Cada frente deve ter uma entrega demonstrável e revisão
cruzada; o backend segue sendo um monólito modular, não três serviços.

| Frente | Responsável primário | Entregas e limites | Revisão cruzada |
|---|---|---|---|
| A — backend e dados | Dev A | Contratos e adaptadores REST; serviços existentes, sessão/CSRF, proprietário e idempotência. Coordena qualquer mudança em modelos/migrations/settings | Dev C revisa auditoria, transações e regressão; Dev B valida consumo do contrato |
| B — frontend | Dev B | Angular core/shared/features/environments; autenticação, importação, resultados e auditoria. Não implementa ETL ou autorização de negócio no navegador | Dev A revisa requisições/erros; Dev C valida cenário ponta a ponta e acessibilidade básica |
| C — qualidade e operação | Dev C | CI, banco de testes, fixtures sintéticas, homologação, armazenamento privado, backup/restauro e roteiro. Reaproveita serviços de consulta para validar auditoria | Dev A revisa config e integridade; Dev B valida build e navegação do artefato |

O contrato de cada endpoint é combinado antes de alterar consumidor e produtor.
Dev A concentra alterações sensíveis a `models.py`, migrations e transações;
Dev C concentra Compose/configuração operacional. Os três combinam janelas para
arquivos compartilhados e registram mudanças de contrato. A estratégia de
integração e versionamento fica sob as regras do usuário: esta etapa não cria
branches nem executa `git add`, commit, push ou merge. A referência reproduzível
precisa incluir o estado funcional e quaisquer mudanças locais aplicáveis antes
de outra pessoa assumir que o repositório remoto já contém tudo; o inventário
inicial não é uma afirmação sobre publicação posterior.
