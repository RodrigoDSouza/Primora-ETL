# Estratégia de IA e registro de utilização

**Data:** 04/11/2026. **Estado:** assistência observada na documentação; revisão
humana e aceite acadêmico ainda não registrados.

Este registro complementa a [estratégia principal de IA](../etapa-4a/ia-e-evidencias.md).
Os agentes, prompts e verificações da elaboração original pertencem à rodada que
produziu estes oito documentos, anterior à consolidação documental registrada
separadamente ao final; seus resultados não foram reexecutados nem atribuídos a
novos agentes nesta atualização. A direção DRF e
Angular adotada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017)
não implica adoção de IA no produto nem aceite acadêmico.

IA apoia o desenvolvimento desta etapa. Não existe funcionalidade de IA
implementada no Primora ETL inspecionado. As duas utilizações exigem registros
diferentes; planejar o módulo `inteligencia` não o torna parte do produto atual.

## Evidência de utilização na elaboração original

Foi utilizado **Codex, da OpenAI**, no workspace local, com leitura de código,
comandos PowerShell/Python, consultas a fontes web e coordenação de subtarefas.
O contexto do IDE e a existência de ferramentas não comprovam um aplicativo
comercial ChatGPT, assinatura, modelo exato, consumo de tokens ou custo.

| Agente efetivamente observado | Responsabilidade delimitada na elaboração original |
|---|---|
| Assistente coordenador, `/root` | Conferência do checkout, arquitetura-alvo, ADRs, plano incremental, integração da documentação e verificações finais |
| `diagnostic_revision` | Inspeção da arquitetura atual e registro de utilização de IA; arquivos `diagnostico-atual.md` e `estrategia-ia.md` |
| `technology_revision` | Estudos comparativos e catálogo de referências verificáveis |
| `deploy_revision` | Testes, integração contínua, alternativas de deploy e custos/limites |

São subtarefas internas do assistente, não aplicações Django, usuários do sistema
ou agentes que processam registros reais. Outra análise de IA é uma revisão
automatizada e não substitui avaliação humana. A documentação oficial explica o
[mecanismo geral de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents);
a execução na sessão sustenta a tabela acima.

O registro anterior em [IA e evidências](../etapa-4a/ia-e-evidencias.md) documenta
`arch_repo_inventory`, `arch_target` e `arch_migration`, de uma rodada anterior.
Esses identificadores não são os agentes desta revisão. Não foi reconstruído ou
inventado histórico de outras plataformas a partir de nomes de arquivos ou commits.

## Solicitações e contexto utilizados

Este é um resumo sanitizado dos prompts relevantes; não uma transcrição integral
de conversas nem um histórico completo de todas as interações do projeto.

| Solicitação observada | Finalidade e restrições | Saída verificável |
|---|---|---|
| Usuário: Etapa 4A, documentação e definição da arquitetura | Diagnosticar código e alterações locais; estudar Django/DRF/Angular, decisões, IA, testes/deploy e migração até 01/12/2026; produzir oito documentos | Documentos desta pasta, vinculados ao código e às fontes |
| Restrições explícitas do usuário | Preservar funcionalidades, dados, migrations, auditoria, templates, testes e alterações locais; não instalar, mover diretórios, implementar API ou escrever no Git | Diff documental e comparação de integridade dos arquivos anteriores |
| Coordenação: inventário e IA | Conferir estado atual do Git e código; distinguir diagnóstico de plano e testes coletados de testes executados | [Diagnóstico atual](diagnostico-atual.md) e este registro |
| Coordenação: estudos e implantação | Pesquisar fontes primárias, comparar alternativas e custos com data; separar limites gratuitos e dependências futuras do que já existe | [Estudo](estudo-tecnologias.md), [referências](referencias.md) e [testes/deploy](estrategia-testes-deploy.md) |

O contexto autorizado foi o código/documentação do workspace e as instruções da
tarefa. Não se consultaram dados do banco, uploads privados ou conteúdo de
credenciais para produzir o diagnóstico. Ferramentas externas de pesquisa servem
para fundamentação; não são integrações instaladas no ETL.

## Fatos, propostas e limites

| Elemento | Evidência e situação |
|---|---|
| Apoio de Codex e subagentes | Observado nesta sessão; restrito à análise/documentação autorizadas |
| ChatGPT como aplicativo usado pela equipe | Não comprovado nesta inspeção; uma referência bibliográfica que menciona ChatGPT não demonstra utilização |
| Outros assistentes/plataformas | Não há evidência suficiente para atribuir utilização ou atividades |
| Modelo comercial, versão, plano e custo da assistência | Não aferidos; não registrar valor zero, economia, ganho percentual ou horas poupadas |
| IA na aplicação | Nenhum SDK, serviço, fluxo executável ou módulo `inteligencia` identificado no código/dependências examinados |
| `EventoAuditoria.Origem.IA` e operações de IA | Contratos reservados em enumerações; não há produtor funcional implementado |
| ViaCEP e BrasilAPI | Integrações postais determinísticas, não funcionalidades de IA |
| Decisão estratégica e aceite técnico/acadêmico | Adoção incremental de DRF e Angular registrada na ADR-017; revisão dos detalhes, validação de implementação e aceite do professor continuam pendentes |
| Política acadêmica específica do IFB | Não consultada ou confirmada nesta etapa; equipe deve verificar as regras aplicáveis com o professor |

O [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1) e o artigo do SEI
[Using ChatGPT to Analyze Your Code? Not So Fast](https://doi.org/10.58012/yty8-2b06),
já registrados na [bibliografia anterior](../etapa-4a/ia-e-evidencias.md#referências-e-alcance),
sustentam verificação de fontes, avaliação e revisão especializada. O experimento
do SEI com ChatGPT 3.5 e exemplos em C não mede Codex, Django ou este projeto.
Essas fontes não permitem prometer ausência de erros ou economia no Primora.

## Processo proposto para próximas contribuições

1. Definir tarefa, arquivos autorizados, requisitos e critérios de aceite antes
   de delegar. Separar responsabilidades para evitar edições concorrentes.
2. Fornecer código e exemplos sintéticos suficientes; excluir segredos, uploads
   privados, payloads reais e informações pessoais desnecessárias.
3. Exigir evidência para afirmações: caminho do código, fonte primária, comando e
   resultado. Registrar incertezas e distinguir estimativa de medição.
4. Revisar o diff e executar verificações adequadas ao risco. Regra sugerida por
   IA deve ser compreendida e validada por quem responde pelo código.
5. Registrar responsável humano, ajustes, decisão e validação antes do aceite.
   Nesta rodada esses campos continuam pendentes.

Para cada contribuição, registrar data/tarefa, plataforma e agente observados,
prompt resumido, contexto autorizado, arquivos gerados, fontes, verificações,
limitações, revisor e decisão. O [modelo de registro anterior](../etapa-4a/ia-e-evidencias.md#registro-proposto-de-uma-contribuição-assistida)
detalha esses campos. Não é necessário copiar chatlogs ou saídas integrais com
caminhos pessoais para preservar a evidência útil.

Metas para um futuro módulo de IA no produto exigem outro estudo: finalidade,
dados mínimos, provedor, custo/limites, consentimento e permissões, contrato de
sugestões, auditoria, avaliação com casos sintéticos e decisão humana. Esses
itens são propostas; não fazem parte da implementação desta Etapa 4A. A trilha
de assistência ao desenvolvimento não deve criar `EventoAuditoria` como se o
assistente tivesse tratado um cliente no sistema.

## Validação observada e pendências

| Evidência | Resultado e interpretação |
|---|---|
| Código e histórico local | Inspeção confirma serviços existentes; checkout inicial limpo em `6d6aaa8`, sem fetch ou verificação de publicação remota |
| Django check da elaboração original | Sem problemas identificados, observado pela coordenação |
| Coleta pytest da elaboração original | 591 casos em 0,95 s; não execução completa |
| Suíte completa histórica | 591 passaram em 81,69 s, PostgreSQL 16.15 temporário, no [registro anterior de auditoria](../auditoria-detalhada.md#arquivos-e-verificações); não reexecutada nesta revisão |
| Preservação do checkout | Comparação SHA-256 final confirmou 111 arquivos preexistentes não ignorados intactos; somente os oito documentos desta pasta foram adicionados |
| Revisão humana, homologação e deploy | Ainda não comprovados; planejamento e análise automatizada não substituem essas etapas |

Não foram medidas cobertura percentual, qualidade do modelo, capacidade de
carga, economia financeira ou produtividade. Para a apresentação, a equipe deve
explicar quais contribuições foram assistidas, como foram revistas e quais
resultados têm evidência reproduzível. A estratégia de testes e o plano de
migração fornecem os critérios; o aceite precisa registrar sua execução real.

## Consolidação documental posterior — 04/11/2026

**Solicitação:** revisar README e documentação após a decisão DRF e Angular,
usar `docs/etapa-4a/` como referência principal, preservar o histórico, registrar
a ADR sucessora da ADR-013 e rastrear os quatro requisitos do professor,
alterando somente documentação e preservando as mudanças locais.

**Plataforma e atividades observadas:** Codex no ambiente IDE e PowerShell desta
sessão. O coordenador `/root` integra a revisão e conduz a conferência de links
e hashes. Os subagentes efetivamente acionados foram `docs_history_review`
(15 documentos históricos), `docs_primary_consolidation` (sete documentos de
`docs/etapa-4a/`) e `docs_supplement_consolidation` (oito documentos de
`docs/arquitetura/`), com leitura, identificação de contradições e ajustes
documentais dentro dos respectivos escopos.

**Limites:** esse registro não presume uso separado do aplicativo ChatGPT,
modelo exato, custo ou resultados de verificações ainda não concluídas. A
revisão humana posterior permanece pendente; a assistência automatizada não
comprova aceite acadêmico ou implementação de IA no produto.

Os resultados da conferência externa desta consolidação e suas limitações estão
no [catálogo bibliográfico existente](../referencias-bibliograficas.md#conferência-transversal-da-consolidação--04112026).
Essa atividade foi apoiada por `docs_history_review` e integrada pela coordenação,
sem homologar os serviços citados ou reexecutar a suíte funcional.
