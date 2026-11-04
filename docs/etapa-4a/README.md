# Etapa 4A — Relatório de estudo e planejamento da arquitetura

**Projeto Integrador — IFB** · **Análise:** 04/11/2026 · **Apresentação:** 01/12/2026.
**Estado:** diagnóstico e propostas para revisão; implementação não iniciada
nesta etapa. A documentação anterior foi preservada.

## Parecer

O Primora já tem um backend Django com serviços de importação, processamento,
CEP e auditoria detalhada, sobre PostgreSQL e pandas. A evolução para DRF e
Angular é viável com reaproveitamento desses serviços. A recomendação é começar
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
| [Diagnóstico](diagnostico.md) | Arquitetura comprovada, organização, dependências atuais, models/migrations, operação, testes e mudanças locais |
| [Arquitetura-alvo](arquitetura-alvo.md) | Árvore backend/frontend/infra/docs/data, nove módulos-alvo, contratos, autenticação e diagramas Mermaid de componentes, dados e implantação |
| [Estudo e referências](estudo-e-referencias.md) | Django, Templates versus Angular, DRF, PostgreSQL, pandas, pytest e Docker; benefícios, limites, livros, artigos e URLs verificadas |
| [ADRs propostas](adrs-propostas.md) | Oito decisões com contexto, alternativas, consequências e critérios; não substituem ADRs antigas nem registram aprovação |
| [IA e evidências](ia-e-evidencias.md) | Agentes/ferramentas efetivos desta sessão, plataformas não aferidas, governança e distinção entre apoio ao desenvolvimento e IA no produto |
| [Migração e equipe](migracao-e-equipe.md) | Etapas, riscos de backend/, testes/CI/deploy, estimativas, custos, critérios de aceite, cronograma e três papéis de desenvolvimento |

| Exigência informada | Como esta entrega prepara sua demonstração |
|---|---|
| Estudar arquitetura/bibliotecas com fontes oficiais, livros e artigos | Estudo comparativo e referências, relacionadas às escolhas e aos limites do código |
| Documentar IA, agentes e plataformas utilizados | Registro separado de fatos desta sessão, propostas e informações desconhecidas |
| Atingir metas de desenvolvimento, testes e deploy | Metas e gates verificáveis no plano; resultados antigos e coleta atual identificados; CI/deploy ainda são trabalhos futuros |
| Justificar alterações por custos e tempo | Alternativas nas ADRs, esforço por atividade, capacidade com premissas e custos a cotar; nenhuma economia ou preço inventado |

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
2. Consolidar manualmente uma referência reproduzível com as mudanças locais e validar a regressão; o agente não executa versionamento.
3. Aprovar contratos de sessão/CSRF, permissões, tipos e resultados REST.
4. Implementar uma fatia API sobre serviços existentes e sua tela Angular.
5. Ampliar os fluxos prioritários, com CI, segurança e preservação de histórico.
6. Mover arquivos somente em etapa isolada se os gates e o prazo permitirem.
7. Homologar deploy, persistência/restauro e ensaiar a apresentação com contingência Django.

O plano estima **90–156 pessoa-hora**, ou **108–203 com contingência**, para seu
MVP sob premissas explícitas. Não é orçamento aprovado ou medição de trabalho.
Provedor, faturas, disponibilidade e custo de IA são desconhecidos; o plano
fornece fórmulas e cenários para cotação, sem presumir hospedagem gratuita.

## Verificação documental e limites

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
