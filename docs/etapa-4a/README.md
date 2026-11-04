# Etapa 4A — Relatório de estudo e planejamento da arquitetura

**Projeto Integrador — IFB** · **Análise:** 04/11/2026 · **Apresentação:** 01/12/2026.
**Estado consolidado em 04/11/2026:** direção Django REST Framework + Angular
definida pelo usuário e registrada na
[ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
Contratos detalhados e execução permanecem pendentes; a decisão não demonstra
implementação nem aceite acadêmico. A documentação anterior foi preservada.

**Evolução posterior — Etapa 4B:** a [API REST de leitura](../etapa-4b-api-rest.md)
acrescenta DRF, health e consultas autenticadas de importações/execuções, mantendo
o Django na raiz. Os diagnósticos, contagens e resultados de 4A abaixo permanecem
fotografias históricas; Angular, comandos REST, CI e deploy continuam futuros.
O registro de 4B distingue sua validação da suíte histórica da Etapa 3D.

Este conjunto é a **referência principal da arquitetura-alvo**. O
[diagnóstico inicial](diagnostico.md) conserva a fotografia da primeira análise;
o [diagnóstico posterior](../arquitetura/diagnostico-atual.md) e os demais
[complementos de revisão](../arquitetura/arquitetura-alvo.md) acrescentam evidências,
comparações e alternativas de deploy, sem definir uma arquitetura concorrente.

## Parecer

O Primora já tem um backend Django com serviços de importação, processamento,
CEP e auditoria detalhada, sobre PostgreSQL e pandas. A evolução para DRF e
Angular é a direção adotada, com reaproveitamento desses serviços. A recomendação é começar
por contratos e uma fatia vertical de API/interface, conservando models,
migrations, dados e telas Django. Mover o backend e dividir a persistência em
novas apps ao mesmo tempo acrescentaria riscos sem ser necessário à apresentação.

O checkout inclui **oito modelos no app `etl`, cinco migrations e 591 casos de
teste coletáveis**. DRF, Angular, CI e deploy público não estão implementados no
repositório examinado. `dashboard` é uma reserva. Não foram criados esses
componentes, instaladas dependências ou movidos arquivos nesta tarefa.

## Documentos e requisitos do professor

| Documento | Conteúdo e evidência |
|---|---|
| [Diagnóstico inicial](diagnostico.md) | Arquitetura comprovada, organização, dependências, models/migrations, operação, testes e mudanças locais daquela fotografia |
| [Arquitetura-alvo](arquitetura-alvo.md) | Árvore backend/frontend/infra/docs/data, nove módulos-alvo, contratos, autenticação e diagramas Mermaid de componentes, dados e implantação |
| [Estudo e referências](estudo-e-referencias.md) | Django, Templates versus Angular, DRF, PostgreSQL, pandas, pytest e Docker; benefícios, limites, livros, artigos e URLs verificadas |
| [ADRs propostas](adrs-propostas.md) | Oito propostas detalhadas preservadas; a direção DRF/Angular foi consolidada na ADR-017 central, que substitui parcialmente a ADR-013 |
| [IA e evidências](ia-e-evidencias.md) | Agentes/ferramentas da preparação inicial, plataformas não aferidas, governança e distinção entre apoio ao desenvolvimento e IA no produto |
| [Migração e equipe](migracao-e-equipe.md) | Etapas, riscos de backend/, testes/CI/deploy, estimativas, custos, critérios de aceite, cronograma e três papéis de desenvolvimento |

### Matriz de rastreabilidade dos requisitos do professor

Esta é a matriz canônica; os demais documentos remetem a ela. Os estados abaixo
distinguem material para avaliação, evidência implementada e trabalho futuro.

| Requisito informado | Documentos e artefatos rastreáveis | Evidência disponível e pendência |
|---|---|---|
| R1 — Estudar arquitetura Django e bibliotecas, benefícios e estratégias, com fontes oficiais, livros e artigos | [Estudo e fontes](estudo-e-referencias.md), [arquitetura-alvo](arquitetura-alvo.md), [comparações complementares](../arquitetura/estudo-tecnologias.md), [bibliografia histórica](../referencias-bibliograficas.md) | Estudo documentado com fontes e limites de consulta; revisão e avaliação pelo professor pendentes |
| R2 — Documentar a estratégia de IA, agentes efetivamente utilizados e plataformas | [IA e evidências iniciais](ia-e-evidencias.md), [registro complementar](../arquitetura/estrategia-ia.md) | Assistência Codex e subtarefas identificadas por sessão; sem custo/modelo inferidos e sem IA implementada no produto; validação humana pendente |
| R3 — Atingir metas de desenvolvimento, testes e deploy | [Diagnóstico](diagnostico.md), [resultado histórico da auditoria](../auditoria-detalhada.md#arquivos-e-verificações), [API de leitura e validação 4B](../etapa-4b-api-rest.md#verificações-desta-entrega), [gates de migração](migracao-e-equipe.md#2-ordem-das-próximas-etapas-e-critérios-de-passagem), [testes e deploy complementares](../arquitetura/estrategia-testes-deploy.md) | ETL existente, resultado histórico de 591 testes e evolução REST de leitura na Etapa 4B, com resultados próprios; Angular, comandos REST, CI, homologação e deploy permanecem pendentes |
| R4 — Justificar mudanças no desafio, principalmente por custos e tempo | [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017), [alternativas](adrs-propostas.md), [esforço e capacidade](migracao-e-equipe.md#7-estimativa-de-esforço-e-capacidade), [custos](migracao-e-equipe.md#8-custos-e-decisões-de-infraestrutura), [cronograma](migracao-e-equipe.md#9-calendário-proposto-até-a-apresentação) | Estimativas e premissas explícitas; cotação de infraestrutura, disponibilidade real da equipe e aceite do escopo ainda pendentes; economia e produtividade não medidas |

Esta entrega prepara as metas futuras; não afirma que os quatro requisitos já
foram integralmente cumpridos ou aprovados pelo professor.

## Reuso, reorganização e desenvolvimento novo

- **Existente e reaproveitado:** regras Python/pandas, leitores, storage privado,
  identidade Django, PostgreSQL, modelos/migrations, snapshots e auditoria.
- **A reorganizar depois de revisão:** limites de pacotes, adaptadores, configuração
  de caminhos, localização física do backend/Compose e documentação de operação.
- **A desenvolver:** DRF e contratos `/api/v1/`, frontend Angular e integração,
  pipeline CI e implantação homologada.
- **Futuro com requisitos próprios:** revisão humana, exclusão lógica, analytics
  Gold, exportação tratada e inteligência. Não criar nove apps por antecipação.

## Riscos prioritários e sequência recomendada

Os principais riscos são perder caminhos de imports/migrations, apontar para
outro diretório de originais, selecionar outro volume ao mover Compose, relaxar
permissões na API, desfazer a falha auditada por uma transação externa e ampliar
o escopo Angular além da capacidade disponível.

1. Revisar estes documentos, o escopo mínimo e a disponibilidade dos três desenvolvedores.
2. Confirmar uma referência reproduzível com todas as mudanças locais aplicáveis e validar a regressão; o agente não executa versionamento.
3. Aprovar contratos de sessão/CSRF, permissões, tipos e resultados REST.
4. Implementar uma fatia API sobre serviços existentes e sua tela Angular.
5. Ampliar os fluxos prioritários, com CI, segurança e preservação de histórico.
6. Mover arquivos somente em etapa isolada se os gates e o prazo permitirem.
7. Homologar deploy, persistência/restauro e ensaiar a apresentação com contingência Django.

O plano estima **90–156 pessoa-hora**, ou **108–203 com contingência**, para seu
MVP sob premissas explícitas. Não é orçamento aprovado ou medição de trabalho.
Provedor, faturas, disponibilidade e custo de IA são desconhecidos; o plano
fornece fórmulas e cenários para cotação, sem presumir hospedagem gratuita.

## Verificação documental original e limites

Os números deste registro pertencem à produção inicial dos sete documentos,
antes da presente consolidação. Não são resultados da revisão atual de links,
contagem de documentos ou execução de testes.

Nesta análise, Django check passou e foram coletados 591 testes. A coleta não
executa a suíte. O resultado anterior de 591 testes aprovados em 81,69 s está
documentado na entrega da auditoria, com seu ambiente, e não é apresentado como
uma nova execução de 4A. Não houve consulta ao banco de desenvolvimento,
instalação, alteração de models/migrations, Git add/commit/push/merge ou deploy.

Na conferência final, os sete documentos tiveram **65 links locais/âncoras sem
erro** e blocos de código encerrados. Há quatro diagramas Mermaid: um atual e
três propostos. As 37 URLs externas citadas incluem fontes oficiais, livros e
artigos consultados; acessibilidade futura dessas páginas depende dos editores.
A comparação SHA-256 confirmou os **87 arquivos não documentais acompanhados
sem alterações**, incluindo models, migrations e mudanças funcionais locais
anteriores. `git diff --check` também passou. A documentação existente foi
preservada; somente estes sete arquivos de `docs/etapa-4a/` foram produzidos.

## Consolidação posterior da documentação — 04/11/2026

Foram lidos o README da raiz e os **32 documentos de `docs/`**. A revisão alterou
30 arquivos documentais existentes, sem criar outra pasta ou relatório concorrente.
As oito análises em `docs/arquitetura/` já existiam como alterações locais não
rastreadas no início desta tarefa e foram preservadas. Seu estado não comprova
publicação remota; não houve fetch nem escrita no Git.

| Conjunto revisado | Ajuste e preservação |
|---|---|
| README da raiz | Operação existente separada da direção DRF/Angular; apresentação 01/12 separada do marco histórico 15/11; índice documental atualizado |
| `docs/decisoes-tecnicas.md` | ADR-017 acrescentada; ADR-013 original preservada e marcada como parcialmente substituída |
| `docs/referencias-bibliograficas.md` | Escopos dos três catálogos explicitados; fichas históricas mantidas, com remissões em vez de novas cópias |
| Sete documentos de `docs/etapa-4a/` | Referência principal, direção adotada versus implementação pendente, matriz R1–R4 e fotografias históricas delimitadas |
| Oito documentos de `docs/arquitetura/` | Estudos complementares alinhados à Etapa 4A e à ADR-017; inventários Git, agentes, preços e resultados atribuídos às respectivas sessões |
| Doze documentos técnicos anteriores na raiz de `docs/` | Somente notas de escopo temporal; corpos originais, contratos, regras, tabelas e resultados preservados byte a byte |

Os doze últimos são `arquitetura-proposta.md`, `modelagem-dados-e-fluxo-etl.md`,
`plano-de-testes.md`, `analise-validacoes.md`, `adr-010-hierarquia-bairros-dashboard.md`,
`contrato-importacao-arquivos.md`, `implementacao-etapa-1.md`, `implementacao-etapa-2.md`,
`implementacao-etapa-3a.md`, `implementacao-etapa-3d.md`, `auditoria-detalhada.md` e
`etl-transformacao-demais-colunas.md`. Foram lidos e permaneceram integralmente
intactos `apresentacao-telefones.md`, `correcao-datas-etapa-2.md` e
`etl-transformacao-cep-bairro.md`.

Contradições resolvidas: exclusividade de Templates na ADR-013 versus direção
DRF/Angular; adoção ainda tratada apenas como estudo; planos antigos com “não
implementado” confundidos com estado atual; CEP/auditoria posteriores descritos
como pendências antigas; duas pastas aparentando planos concorrentes; resultados
e alterações locais antigos tratados como verificações da revisão atual. As notas
e remissões preservam o significado histórico sem mudar contratos ou resultados.

Continuam pendentes contratos REST finais, implementação DRF/Angular, CI,
homologação e deploy. Google login e IA no produto dependem de requisitos e
implementações próprios; enumerações reservadas não demonstram funcionalidade.
A próxima implementação recomendada é uma API de leitura autenticada com
autorização por proprietário e testes de contrato, mantendo o Django na raiz.

A verificação desta consolidação é documental: arquivos/âncoras locais, blocos
de código, diff e comparação SHA-256. Os **86 arquivos fora do escopo README/docs**
continuam idênticos à captura inicial; nenhum arquivo preexistente foi removido
e nenhum arquivo novo foi criado. Não houve nova execução da suíte, instalação,
migration, movimentação do backend ou publicação. Os números da seção anterior
permanecem resultados históricos, distintos desta verificação.

Foram conferidos **566 links locais e suas âncoras**, sem falhas; os 13 blocos Mermaid
existentes têm cercas de código encerradas, sem nova renderização gráfica.
`git diff --check` passou. A [conferência das referências externas](../referencias-bibliograficas.md#conferência-transversal-da-consolidação--04112026)
registrou 127 URLs públicas únicas: 120 com conteúdo útil e sete limitações de
acesso, sem HTTP 404 confirmado. Fontes com JavaScript, manutenção ou falha de
cache foram preservadas com ressalvas, sem converter limitações da ferramenta
em afirmações de link inexistente ou de homologação dos provedores.
