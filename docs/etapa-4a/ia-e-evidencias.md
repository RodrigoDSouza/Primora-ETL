# Etapa 4A — Uso de IA e registro de evidências

**Data:** 04/11/2026 · **Natureza:** diagnóstico e planejamento para revisão humana.

Este registro identifica o apoio de IA observado nesta etapa, distingue evidência
de proposta e define como registrar assistência futura. Ele não implementa IA no
ETL, não certifica a qualidade de respostas de modelos e não representa aprovação
acadêmica, homologação ou deploy.

## Atendimento às quatro exigências do professor

| Exigência recebida | Tratamento nesta etapa | Evidência ou limite |
|---|---|---|
| Estudar arquitetura Django e bibliotecas, benefícios e estratégias, com fontes oficiais, livros e artigos | O diagnóstico e a arquitetura proposta fundamentam a evolução; este documento acrescenta fontes primárias sobre assistência de IA e avaliação | Referências precisam sustentar a decisão associada; documentação de ferramenta não prova que ela foi executada |
| Documentar a estratégia de IA, agentes efetivamente utilizados e plataformas | Inventário da sessão e processo proposto abaixo | Uso observado de Codex e de subtarefas internas; nenhum módulo ou API de IA integrado ao Primora |
| Atingir metas de desenvolvimento, testes e deploy | O plano estabelece entregas verificáveis e critérios de aceite, com evidências distintas para cada estágio | Planejamento, coleta de testes e resultado histórico não equivalem a funcionalidade nova ou deploy realizado |
| Justificar mudanças considerando custos e tempo | Reutilização do ETL e da auditoria; reorganização e novas integrações somente após revisão | Redução de retrabalho é uma justificativa qualitativa; economia financeira, produtividade e horas poupadas não foram medidas |

## Uso efetivamente observado nesta sessão

O trabalho ocorre com o assistente **Codex, da OpenAI**, em um workspace local do
projeto, com ferramentas de leitura e comandos Python/PowerShell, consulta web e
coordenação de subtarefas. O código e as instruções fornecidas pelo usuário
orientam a análise. Foram consultadas fontes técnicas oficiais na web; os
comandos locais inspecionam estrutura, imports, modelos, migrations e metadados
do Git. A etapa autoriza documentos; não autoriza implementar a arquitetura.

Os agentes internos utilizados nesta auditoria são:

| Papel observado | Identificador da subtarefa | Responsabilidade nesta etapa |
|---|---|---|
| Coordenação | Assistente principal | Inspecionar o repositório, consolidar achados, documentar o diagnóstico e revisar coerência e evidências da entrega |
| Inventário independente | `arch_repo_inventory` | Conferir aplicações, modelos, relacionamentos, rotas, testes e acoplamentos; documentar uso de IA e evidências neste arquivo |
| Arquitetura-alvo | `arch_target` | Propor organização modular, contratos REST, frontend e estratégia de autenticação no documento de arquitetura |
| Migração e equipe | `arch_migration` | Avaliar riscos de reorganização, etapas incrementais, testes, prazo e divisão de responsabilidades |

Esses identificadores nomeiam subtarefas de apoio ao desenvolvimento. Não são
usuários Django, serviços do ETL, aplicações Django ou agentes que tratam dados
de clientes. A revisão de um subagente é outra análise automatizada; não substitui
a revisão e a aceitação por uma pessoa responsável.

O recurso geral de delegar tarefas delimitadas e reunir resultados está descrito
na [documentação oficial de subagentes da OpenAI](https://learn.chatgpt.com/docs/agent-configuration/subagents).
Essa referência fundamenta o mecanismo de colaboração; a execução observada na
sessão, e não a existência da página, sustenta o inventário acima. Coordenar
subtarefas também exige controlar conflitos e revisar suas conclusões.

## Plataformas: comprovado, planejado e não aferido

| Elemento | Estado e evidência |
|---|---|
| Codex/OpenAI como assistente de trabalho | Observado na sessão de análise do workspace |
| Python e PowerShell | Ferramentas locais usadas para inspeção e verificações do projeto |
| Ferramenta de consulta web | Usada para consultar fontes; não constitui cliente HTTP da aplicação |
| Subagentes internos | Tarefas e responsabilidades identificadas na tabela anterior |
| Aplicativo/interface comercial, plano ou assinatura | Não aferidos por configuração de conta ou painel; não se deduzem do contexto do IDE |
| Modelo exato e sua versão | Não aferidos por versão de API ou painel; não se atribui um identificador de modelo à entrega |
| Tokens, custo monetário e tempo de assistência | Não medidos nesta etapa; não declarar custo zero, economia percentual ou ganho de produtividade |
| APIs/SDKs de IA dentro do ETL | Não identificados no código e nas dependências examinados; não integrados nesta etapa |
| Provedor de IA para o módulo futuro `inteligencia` | Não escolhido ou contratado por este planejamento |
| CI, hospedagem e deploy da arquitetura futura | Metas do plano; esta documentação não comprova sua existência ou execução |

Os modelos de auditoria já reservam origem `ia` e tipos de solicitação/sugestão
por IA. Reservar um código em `EventoAuditoria` não implementa um produtor desses
eventos. Não existe uma aplicação `inteligencia` no código examinado. Consultas
postais ViaCEP/BrasilAPI são integrações determinísticas e não são prova de uso de
IA no processamento.

## Estratégia proposta para assistência futura

O uso proposto é auxiliar na leitura do código, comparação de alternativas,
rascunhos de contratos, documentação, geração de casos de teste e revisão de
diffs. Cada tarefa deve declarar seu escopo e seus critérios de aceite. A pessoa
responsável confirma os requisitos, compreende a solução, revisa as alterações e
executa as verificações pertinentes antes de aceitar ou apresentar o trabalho.

Na Etapa 4A, a saída aceita para revisão são documentos. Instalação de DRF ou
Angular, movimentação para `backend/`, alteração de modelos/migrations, implantação
de API e deploy dependem de uma etapa posterior autorizada. Uma sugestão de IA
não constitui autorização para mudar o projeto.

Para apoio automatizado, dividir tarefas por responsabilidades e arquivos reduz
conflitos: inventário somente leitura, proposta de arquitetura, plano de execução
e revisão de evidências. Antes de incorporar resultados, a coordenação confere
imports, caminhos, relacionamentos e afirmações contra o repositório. Divergências
entre análises devem aparecer como pendências ou alternativas justificadas.

O futuro módulo `inteligencia` exigirá outro contrato: finalidade, dados mínimos,
provedor, permissões, limites, tratamento de sugestões, avaliação, custos e
governança. Nenhum desses requisitos é atendido apenas por usar um assistente
para desenvolver o software.

## Registro proposto de uma contribuição assistida

Para cada contribuição futura, manter um registro resumido e sanitizado. Este é
um **modelo de registro**, não uma alegação de que um sistema de coleta foi
implementado ou de que todos os campos históricos estão disponíveis:

| Campo | Conteúdo esperado |
|---|---|
| Identificação e data | Etapa, tarefa e data real da assistência |
| Solicitante e responsável humano | Pessoas identificadas pela equipe; não inferir nomes de contas ou conversas |
| Ferramenta e agente | Produto e subtarefa observados; versão/modelo apenas se verificáveis |
| Prompt resumido | Objetivo, restrições e critério de aceite, sem dados privados |
| Contexto autorizado | Arquivos relativos ou trechos sanitizados fornecidos para análise |
| Ações realizadas | Leitura, pesquisa, proposta, edição ou teste efetivamente executados |
| Saída e arquivos | Documentos/arquivos produzidos e seu propósito |
| Diff ou referência da revisão | Mudanças inspecionáveis; hash de commit somente quando existir e tiver sido criado pela equipe |
| Revisor e decisão | Identidade do revisor, ajustes, aceite ou rejeição; preencher somente após a decisão real |
| Verificações | Comandos, ambiente, data e resultados observados; separar coleta, execução de testes e homologação |
| Referências | Fontes consultadas, decisão sustentada e limitações |
| Dados e sanitização | Dados sintéticos utilizados, exclusões e cuidados adotados |
| Limitações | Hipóteses, riscos, falhas e pontos ainda sem comprovação |

Não copiar integralmente chatlogs, saídas de terminal ou anexos para o repositório.
Esses materiais podem conter caminhos pessoais, credenciais ou dados que não são
necessários para reproduzir uma decisão. O registro deve conservar a evidência
útil à revisão, respeitando a proteção do restante do contexto.

## Proteção de dados e integridade acadêmica

Usar exemplos sintéticos para prompts e testes assistidos. Não enviar CNPJ,
e-mail, telefone, nomes de clientes, payloads integrais, uploads privados,
credenciais, tokens ou conteúdo de `.env` a agentes externos como material de
apoio. Quando um exemplo de dado for necessário, produzir um caso sintético
identificado como tal, sem afirmar que anonimização superficial elimina todo
risco de identificação. O acesso ao código privado também precisa respeitar as
autorizações da equipe e as condições do serviço escolhido.

A trilha de assistência ao desenvolvimento não deve gerar `EventoAuditoria`
como se o assistente tivesse operado sobre clientes reais do sistema. A auditoria
de negócio continua registrando apenas operações reais de importação,
processamento e consulta, com solicitante e executor corretamente separados.

A equipe deverá consultar o professor sobre as regras de uso e declaração de IA
aplicáveis à disciplina e ao IFB. Não foi consultada nem confirmada uma política
institucional específica nesta etapa. Este documento não presume autorização
acadêmica irrestrita nem inventa proibições. A equipe continua responsável por
compreender, explicar e demonstrar o trabalho apresentado.

## Evidências desta etapa e resultados anteriores

| Afirmação | Evidência disponível | O que ela permite concluir |
|---|---|---|
| Existe ETL modularizado em serviços, com auditoria detalhada | Fontes em `apps/etl/`, migrations e testes; diagnóstico estático do repositório | Há implementação local para reaproveitar; inspeção não comprova dados ou estado de implantação |
| Há alterações locais anteriores ao planejamento | Estado do Git registrado no diagnóstico | A análise inclui trabalho não consolidado em um commit; não comprova publicação remota |
| Django check passou nesta Etapa 4A | Saída `System check identified no issues (0 silenced)` observada pela coordenação | As verificações do framework não detectaram problemas nesse comando; não equivale a testar todos os fluxos |
| A coleta encontrou 591 testes nesta Etapa 4A | `pytest --collect-only`: 591 casos em 1,18 segundo, observado pela coordenação | Os casos são descobertos; **não** foram executados por esse comando |
| Uma suíte anterior passou com 591 casos | [Registro da auditoria detalhada](../auditoria-detalhada.md#arquivos-e-verificações), de 04/11/2026: 591 testes em 81,69 segundos, PostgreSQL 16.15 temporário | Resultado histórico da entrega de auditoria, preservado como tal; não é nova execução completa desta etapa nem homologação PostgreSQL 17 |
| Existe plano para API/Angular, testes e deploy | Documentos desta Etapa 4A | Há proposta para revisão; não comprova implementação, instalação ou disponibilização |

O acompanhamento futuro deve distinguir pelo menos: requisito planejado,
implementação inspecionável, teste executado, homologação e deploy verificado.
Uma conclusão automatizada, um documento ou uma contagem de testes coletados não
substitui essas evidências. Ganhos de tempo ou custo só podem ser apresentados
como medidos quando houver uma base de comparação registrada.

## Referências e alcance

1. OPENAI. **Subagents**. Documentação oficial. [Fonte](https://learn.chatgpt.com/docs/agent-configuration/subagents). Acesso em: 04 nov. 2026. Fundamenta a colaboração por subtarefas; não prova uso de uma interface comercial, modelo ou assinatura específicos.
2. NIST. **Artificial Intelligence Risk Management Framework: Generative Artificial Intelligence Profile**. NIST AI 600-1, julho de 2024. DOI: [10.6028/NIST.AI.600-1](https://doi.org/10.6028/NIST.AI.600-1). Acesso em: 04 nov. 2026. Referência voluntária para tratar limitações, privacidade, avaliação e verificação de fontes; não é certificação do Primora.
3. SHERMAN, Mark. **Using ChatGPT to Analyze Your Code? Not So Fast**. Software Engineering Institute, Carnegie Mellon University, 12 fev. 2024. DOI: [10.58012/yty8-2b06](https://doi.org/10.58012/yty8-2b06). Acesso em: 04 nov. 2026. Artigo técnico dos autores de um experimento de análise de código, útil para discutir a necessidade de revisão especializada. Resultados sobre ChatGPT 3.5 e exemplos em C não são medidas do desempenho de Codex neste projeto.

O perfil do NIST recomenda verificar fontes e avaliar alegações de capacidade com
evidência empírica. O artigo do SEI relata limitações que exigem julgamento de
especialistas. Aqui essas referências justificam revisão e registro de evidências;
nenhuma delas permite calcular economia, garantir ausência de erros ou dispensar
a validação humana do trabalho.
