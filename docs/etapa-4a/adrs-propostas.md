# ADRs propostas para a evolução arquitetural

**Data:** 04/11/2026. **Estado de origem dos registros abaixo:** propostas para revisão.
Os identificadores `4A-*` evitam renumerar ou sobrescrever as
[ADRs históricas](../decisoes-tecnicas.md). Nenhuma destas propostas altera código
ou registra aceitação pelo professor/equipe. O formato de contexto, decisão,
alternativas e consequências se baseia em
[Documenting Architecture Decisions](estudo-e-referencias.md#ar-02).

**Consolidação:** a [ADR-017 central](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017)
registra a direção DRF + Angular definida pelo usuário e a substituição parcial
da ADR-013. Os registros `4A-*` preservam o estudo de alternativas e os critérios
detalhados; não são novas ADRs concorrentes nem aprovação automática de cada
endpoint, versão, provedor ou procedimento proposto. A implementação continua
pendente e os critérios permanecem sujeitos à revisão da equipe.

## 4A-01 — Monólito modular com identidade de persistência preservada

**Contexto:** oito modelos e cinco migrations estão em `etl`; a equipe precisa
evoluir sem perder dados, auditoria ou testes antes de 01/12.

**Decisão proposta:** manter um backend implantável como unidade e separar
responsabilidades por contratos/pacotes. Manter inicialmente modelos, label `etl`,
tabelas e referências históricas em `apps.etl`. Não criar nove apps automaticamente.

**Alternativas:** microserviços; transferência imediata de models para apps de
domínio; permanecer sem limites explícitos. A primeira aumenta operação e a
segunda aumenta risco de migração sem necessidade para expor a API.

**Consequências:** reuso e menor risco de esquema; fronteira compartilhada de
persistência exige disciplina e testes de dependência. Não promete escalabilidade
independente por domínio. **Aceite:** imports sem ciclos novos e migrations sem
criação/exclusão indevida de tabelas. Fundamentos: [apps/migrations](estudo-e-referencias.md#dj-02),
[livro de arquitetura](estudo-e-referencias.md#lv-01) e [Fowler](estudo-e-referencias.md#ar-01).

## 4A-02 — Adaptadores REST versionados, sem reescrita do ETL

**Contexto:** serviços já implementam transações, idempotência, regras e auditoria;
views retornam HTML, mensagens e redirects.

**Decisão proposta:** criar `/api/v1/` com DRF após revisão, chamando esses serviços
e consultas. Usar comandos explícitos para confirmar/tratar/reprocessar e leitura
para brutos, snapshots e auditoria. Preservar execução síncrona inicialmente.

**Alternativas:** reescrever as regras em serializers; CRUD genérico de todos os
models; transformar em jobs assíncronos já na primeira API.

**Consequências:** novos contratos/testes têm custo, mas não duplicam regras.
HTTP atendido não significa ETL concluído: o contrato representa `status=falhou`
quando persistido. **Aceite:** mesmos efeitos no serviço pelas duas interfaces,
sem duplicação de eventos ou rollback da falha auditada pelo adaptador.
Fundamentos: [DRF](estudo-e-referencias.md#dr-01) e
[transações](estudo-e-referencias.md#dj-04).

## 4A-03 — Angular incremental com coexistência de Templates

**Contexto:** o alvo solicitado inclui Angular/TypeScript, mas onze templates
existentes já atendem importação, processamento e auditoria.

**Decisão proposta:** implementar uma fatia Angular em `/app/` sobre contratos
aprovados; manter rotas Django durante a paridade. A diretriz histórica ADR-013
foi parcialmente substituída pela
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017),
sem apagar seu conteúdo ou alterar as regras no backend. Nesta revisão documental
não instalar Angular, Node ou DRF.

**Alternativas:** substituir todas as telas de uma vez; manter somente Templates.

**Consequências:** permite aprender e demonstrar o alvo preservando contingência;
acrescenta toolchain, componentes e testes, além de manutenção temporária dupla.
**Aceite:** fluxo prioritário integrado à API real, sem regras de ETL em TS;
reavaliar o número de telas se exceder a capacidade. Comparação completa:
[Templates versus Angular](estudo-e-referencias.md#2-django-templates-versus-angular).

## 4A-04 — Sessão Django e CSRF sob a mesma origem

**Contexto:** já existem autenticação, proprietário e permissão de auditoria;
separar interfaces não exige automaticamente JWT ou modelo User novo.

**Decisão proposta:** sessão Django, URLs relativas e proteção CSRF explícita,
inclusive no login anônimo. Alinhar cookie/header do Angular ao Django. Autor e
decisor vêm do backend; listagens e detalhes aplicam o escopo de autorização.

**Alternativas:** JWT no armazenamento do navegador; desabilitar CSRF; abrir CORS
globalmente. Origem separada/OIDC só deve entrar com requisitos próprios.

**Consequências:** reaproveita identidade e logout, exige configuração e testes
de token/expiração. Guards não são controle de acesso. **Aceite:** sem CSRF não
há comando mutável; usuário A não acessa B; `view_all_audit` continua restrita à
auditoria. Fundamentos: [autenticação DRF](estudo-e-referencias.md#dr-02),
[permissões](estudo-e-referencias.md#dr-03) e [segurança Angular](estudo-e-referencias.md#ang-02).

## 4A-05 — Separar movimento físico de mudança funcional

**Contexto:** `BASE_DIR`, storage serializado, pytest e Compose dependem do layout;
mudar o projeto do Compose pode selecionar outro volume.

**Decisão proposta:** preparar `backend/`, `frontend/`, `infra/`, `docs/` e `data/`
como alvo. Só mover código numa etapa isolada, mantendo packages e dados. Adiar
essa etapa se concorrer com a homologação; não é requisito da primeira fatia REST.

**Alternativas:** movimento e mudança de models na mesma entrega; recriar banco
ou aplicar `--fake` para contornar diferenças sem investigação.

**Consequências:** adiciona um gate e testes de caminhos, mas reduz variáveis
simultâneas. Esforço estimado adicional no plano, não medido.
**Aceite:** mesmos arquivos, hashes, IDs, relações, permissões e volume físico,
com upgrade desde banco vazio e histórico aprovado. Controles completos:
[riscos de migração](migracao-e-equipe.md#3-viabilidade-e-riscos-de-mover-o-backend).

## 4A-06 — PostgreSQL, pandas e Medalhão lógico

**Contexto:** o projeto já preserva original, bruto e snapshots, com validação,
alterações e evidências. Gold completo não existe.

**Decisão proposta:** reaproveitar PostgreSQL e pandas, manter camadas lógicas e
seleção explícita de execução nas futuras agregações. Não introduzir Spark,
warehouse ou cópias físicas de camadas sem necessidade medida.

**Alternativas:** trocar banco/motor de ETL ou declarar as métricas atuais como
dashboard Gold completo.

**Consequências:** menor retrabalho; memória e locks permanecem limites a medir.
Não se presume que JSONB preserve bytes ou que o padrão garanta imutabilidade.
**Aceite:** regras/versões e bruto intactos; agregações não contam várias versões
do mesmo snapshot sem política declarada. Fundamentos: [PostgreSQL](estudo-e-referencias.md#pg-01),
[pandas](estudo-e-referencias.md#pd-01) e [Medalhão](estudo-e-referencias.md#de-01).

## 4A-07 — CI e deploy com recuperação verificável

**Contexto:** há regressão local e Compose de banco; não há CI ou deploy público
comprovado. O original privado precisa sobreviver à implantação.

**Decisão proposta:** pipeline de checks/testes PostgreSQL/build Angular, seguida
de homologação e aceite da implantação. Planejar mídia privada persistente,
HTTPS, segredos, backup coordenado de banco/arquivos e ensaio de restauro.

**Alternativas:** publicar com filesystem efêmero; considerar container como
backup; remover testes para caber no prazo.

**Consequências:** esforço operacional explícito e escolha de fornecedor ainda
pendente de custos. **Aceite:** evidência de pipeline, reinício sem perda do
original, restauro em ambiente separado e roteiro sintético ensaiado.
Fundamentos: [deployment Django](estudo-e-referencias.md#dj-05) e
[CI Python/PostgreSQL](estudo-e-referencias.md#ci-01).

## 4A-08 — IA assistiva com proveniência e revisão

**Contexto:** houve apoio de agentes de desenvolvimento; isso não implementa IA
no ETL e não mede ganho de produtividade ou custo.

**Decisão proposta:** registrar tarefa, ferramenta/agente, artefato, referências,
validação e revisão humana, mantendo dados privados fora dos prompts de estudo.
Toda sugestão exige verificação de fontes e efeitos no código. Não afirmar
modelo exato, fatura ou agente contratado sem evidência.

**Alternativas:** tratar saída do agente como aprovação; afirmar economia ou
funcionalidade de IA a partir do uso de um assistente.

**Consequências:** revisão e documentação têm custo; a contribuição fica
explicável ao professor. **Aceite:** [registro de IA e evidências](ia-e-evidencias.md)
separa execução comprovada, resultado anterior, hipótese e proposta, sem
aprovação acadêmica fictícia ou exposição de credenciais.
