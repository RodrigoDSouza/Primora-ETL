# Plano incremental de migração e apresentação

**Planejamento:** 04/11/2026 · **Apresentação:** 01/12/2026.
**Estado:** execução futura, após revisão da arquitetura; nenhuma etapa funcional
abaixo foi realizada por esta tarefa documental.

Este plano complementa o [plano principal da Etapa 4A](../etapa-4a/migracao-e-equipe.md).
A direção DRF e Angular está adotada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017);
escopo, contratos, capacidade e execução das etapas ainda exigem os aceites abaixo.

## Escopo e referência de trabalho

Reaproveitar o ETL e sua auditoria. O mínimo proposto é autenticar, importar e
confirmar um arquivo sintético, tratar/reprocessar e consultar resultados e
antes/depois por uma fatia Angular integrada à API. Templates continuam seguros
e disponíveis enquanto os fluxos são substituídos. Revisão humana, exclusão
lógica, IA, exportação tratada e Gold completo têm requisitos e prioridades
próprios, sem criação automática de todos os módulos.

A elaboração original deste plano partiu de `6d6aaa8`, na branch `dev-rodrigo`,
com checkout limpo no início e a auditoria já presente. Essa fotografia é datada;
não descreve o início da consolidação posterior dos documentos. Alterações locais
precisam ser conferidas novamente antes da implementação. O estado do banco e as migrations
aplicadas precisam ser verificados no ambiente autorizado antes de qualquer
implementação; a inspeção do código não prova esse estado.

O [plano principal](../etapa-4a/migracao-e-equipe.md) conserva a estimativa detalhada,
a matriz de riscos e a divisão entre três desenvolvedores. Este documento define
a sequência atual e a estratégia de reversão, sem duplicar aquele orçamento.

## Etapas pequenas e critérios de aceite

| Etapa proposta | Entrega após revisão | Aceite verificável | Reversão prevista |
|---|---|---|---|
| P0 — contrato | Escopo mínimo, exemplos de respostas, permissões e OpenAPI candidato | A equipe revisa tipos, ausente/nulo/vazio, comandos e estados; decisão humana registrada | Revisar os documentos antes de instalar dependências |
| P1 — base REST e leitura | DRF configurado, sessão/CSRF e consultas de execução/auditoria sobre serviços existentes | Login protegido, proprietário em lista/detalhe e paginação; sem payload bruto integral, caminhos privados ou dados fora do escopo autorizado; testes novos e regressão aprovados | Retirar o roteamento REST novo e usar Django, mantendo dados e sessões compatíveis |
| P2 — comandos REST | Upload, aba/pré-validação, confirmação, tratamento e reprocessamento | Mesmas regras; original/bruto intactos; replay sem duplicação; falha persistida após rollback parcial | Desabilitar comandos novos e voltar às views existentes; não restaurar banco antigo sobre novas gravações |
| P3 — Angular por fluxo | Shell, sessão e primeira jornada sobre API real; ampliar somente após integração | Sem ETL duplicado em TypeScript; falha/alerta/conclusão e antes/depois corretos; testes de navegador pertinentes | Retirar a rota `/app/` ou redirecionar para o fluxo Django ainda testado |
| P4 — CI e homologação | Pipeline, artefato reproduzível, HTTPS, mídia privada e backup/restauro | Critérios da estratégia de testes/deploy demonstrados; dados sintéticos e ambiente separado | Reimplantar artefato compatível anterior, preservando DB/mídia e gravações já aceitas |
| P5 — movimento físico opcional | `backend/` e `infra/`, somente após paridade e fora do congelamento | Imports históricos, paths, volume, IDs, permissões, coleta e suíte preservados; nenhuma migration indevida de layout | Repor layout/configuração anteriores em alteração revisada, sem desfazer migrations de domínio |

P1 e P2 chamam os serviços atuais; a API não reimplementa as regras nem cria outra
trilha de auditoria. CI começa junto à primeira fatia e evolui durante P1–P4;
não deve ficar para o último dia. Layout de tela com mocks sintéticos pode ser
preparado em paralelo, mas o aceite de P3 exige a API real.

**Próxima implementação recomendada:** P0/P1, começando pelo contrato e por
autenticação/consulta de execuções e auditoria. Isso valida transporte e
permissões antes de abrir novos comandos de gravação. Instalação e código só
começam depois da revisão solicitada, nunca como efeito desta documentação.

## Preservação e rollback sem descarte de dados

1. Manter a identidade dos modelos no app `etl`, suas tabelas, FKs e migrations
   `0001`–`0005`. Não transferir models para apps novas na mesma mudança da API.
2. Manter nomes e símbolos de `apps.etl.storage` usados por migrations. Definir
   raízes explícitas de backend/repositório antes de alterar `BASE_DIR`.
3. Preservar o diretório físico dos originais e os nomes relativos `originais/...`.
   Inventariar e verificar hashes em amostra autorizada, sem publicar conteúdo.
4. Antes de mover Compose, identificar projeto e volume físico reais. Não supor
   o nome a partir de `postgres_data`, nem recriar/remover volume ao encontrar
   uma instância que parece vazia.
5. Fazer backup coordenado de banco e arquivos e ensaiar restauração em ambiente
   separado. Um backup SQL isolado não recupera os originais privados.
6. Separar rollback de aplicação de recuperação de dados. Desativar rotas novas
   ou reimplantar código compatível não deve apagar gravações já confirmadas.
   Não usar backup anterior para sobrescrever essas gravações.
7. Se uma falha exigir recuperação de dados, interromper novas gravações conforme
   procedimento autorizado, preservar evidências e reconciliar banco/arquivos.
   Não prometer reversão automática sem perda antes de esse ensaio existir.

Mudanças futuras de esquema precisarão de um plano próprio de compatibilidade
progressiva; esta proposta de API não exige alterar o esquema para renomear
pastas. Não usar `--fake`, apagar migrations ou alterar `AUTH_USER_MODEL` para
contornar inconsistências de layout. Templates só serão retirados por decisão
posterior com paridade, permissões, download privado e regressão demonstrados.

Os riscos detalhados de CWD, `.env`, `pyproject`, `readme`, `.venv`, pytest,
estáticos e volume continuam na
[matriz de migração anterior](../etapa-4a/migracao-e-equipe.md#3-viabilidade-e-riscos-de-mover-o-backend).

## Calendário de referência até 01/12

| Janela proposta | Marco | Condição de avanço |
|---|---|---|
| 04–06/11 | Revisão documental e P0; capacidade e responsabilidades confirmadas | Sem iniciar reorganização física |
| 09–13/11 | P1 e primeira jornada REST; shell Angular e CI em paralelo | Contrato e permissões testados antes dos comandos |
| 16–20/11 | P2/P3: integração dos fluxos prioritários e auditoria | Dados e histórico preservados; reduzir telas se necessário |
| 23–25/11 | P4: regressão e homologação; congelar contrato/esquema | Bloqueadores de segurança/persistência resolvidos |
| 26–30/11 | Ensaios, correções e contingência local/Django | Nenhum módulo novo ou movimento amplo de layout |
| 01/12 | Apresentação no IFB | Roteiro já executado com contas e dados sintéticos |

O calendário é uma proposta com disponibilidade a confirmar, não uma medição ou
promessa de prazo. O marco antigo de entrega em 15/11 e a apresentação em 01/12
podem ser diferentes e não foram apagados. Se P5 concorrer com homologação,
**adiar o movimento para depois da apresentação**.

## Esforço, capacidade e trabalho paralelo

O [orçamento de esforço anterior](../etapa-4a/migracao-e-equipe.md#7-estimativa-de-esforço-e-capacidade)
estima 90–156 pessoa-hora para o mínimo, ou 108–203 com contingência, sob premissas
explícitas de reuso e experiência. Movimento físico acrescentaria 8–20 horas
estimadas e pode ser adiado. Esses números não são horas medidas, compromisso
dos desenvolvedores ou preços de hospedagem.

Divisão proposta, sem inventar nomes/disponibilidade: Dev A conduz contratos e
backend; Dev B conduz Angular; Dev C conduz QA, CI e operação, com revisão cruzada.
Alterações em modelos/migrations ou transações e em Compose/settings precisam de
coordenação explícita para evitar conflitos. O backend continua sendo uma unidade
modular, não três serviços por causa da divisão da equipe.

O custo real e a alternativa de implantação dependem da análise de
[testes e deploy](estrategia-testes-deploy.md). Se a capacidade não comportar todo
o mínimo, entregar uma jornada integrada e manter o restante nas telas Django;
não cortar autorização, testes de preservação ou persistência para ampliar telas.
