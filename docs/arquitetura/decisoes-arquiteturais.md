# Desdobramentos das decisões arquiteturais

**Data:** 04/11/2026 · **Estado:** adoção estratégica de DRF e Angular registrada
na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017);
desdobramentos técnicos para revisão, sem aceite acadêmico ou implementação declarados.

Esta definição não apaga nem renumera as [ADRs históricas](../decisoes-tecnicas.md).
O [registro principal da Etapa 4A](../etapa-4a/adrs-propostas.md) contém contexto
e alternativas; os IDs `4A-*` e `ARQ-*` são desdobramentos preliminares,
sem concorrer com a ADR-017 ou registrar aceite do professor. A matriz abaixo
relaciona esses detalhamentos e seus critérios futuros de adoção. As fontes e
comparações estão no [estudo](estudo-tecnologias.md) e no [índice de referências](referencias.md).

## Matriz de decisões

| ID desta definição | Recomendação | Alternativa considerada | Benefício e custo/limite | Critério de aceite | Continuidade |
|---|---|---|---|---|---|
| ARQ-01 | Monólito modular, mantendo `apps.etl` como persistência compatível | Microserviços ou transferência imediata dos models para novas apps | Reusa transações e reduz operação; exige disciplina contra dependências circulares | Sem ciclos novos, renomeação de labels ou tabelas equivalentes recriadas | ADR proposta 4A-01 |
| ARQ-02 | Django 5.2 com DRF como adaptador `/api/v1/` | Apenas views HTML ou reescrita da lógica nos serializers | Contrato explícito e reutilizável; novas respostas, autorização e testes têm esforço próprio | Mesmos efeitos e regras pelas interfaces; sem evento duplicado ou rollback indevido da falha | 4A-02 |
| ARQ-03 | Angular por fluxo, mantendo Templates até paridade | Substituição total imediata ou manter apenas Templates | Atende ao alvo de frontend separado; acrescenta toolchain e manutenção temporária de duas interfaces | Fluxo prioritário integrado, sem regras de ETL em TypeScript; legado continua funcional | 4A-03 |
| ARQ-04 | Sessão Django com CSRF, mesma origem | JWT em header ou cookie, OIDC quando houver requisito | Reusa identidade/logout; exige token CSRF, controle de expiração e testes de sessão | Login e comandos mutáveis protegidos; cliente não escolhe ator; listas e objetos respeitam proprietário | 4A-04 |
| ARQ-05 | **Manter Django na raiz durante a migração funcional** | Mover já para `backend/` | Reduz alterações simultâneas em imports/storage/Compose; adia a organização física desejada | API/Angular em paridade antes do movimento isolado; preservar todos os dados e caminhos serializados | Especifica o momento da 4A-05 |
| ARQ-06 | PostgreSQL, pandas e Medalhão lógico | Trocar motor, warehouse ou Spark sem requisito medido | Conserva regras, testes e histórico; memória e locks permanecem limites a medir | Bronze/original intactos; Silver versionada; Gold não apresentado como já existente | 4A-06 |
| ARQ-07 | CI e homologação com mídia privada persistente, HTTPS e restauro | Publicar só o frontend ou usar filesystem efêmero para originais | Reduz risco operacional; envolve custo e manutenção além do código | Pipeline e fluxo completos verificados; reinício/restauro não perdem arquivos/banco | 4A-07 |
| ARQ-08 | IA assistiva com registro de evidência e revisão humana | Tratar sugestão como aprovação ou anunciar IA no ETL sem implementação | Transparência acadêmica; revisão e checagem de fontes consomem esforço | Ferramentas e agentes reais identificados, sem métricas ou autores fictícios | 4A-08 |

## Consequências que precisam ficar explícitas

### A separação física não é requisito para iniciar a API

A recomendação ARQ-05 responde diretamente à escolha entre mover agora ou
manter a raiz: **não mover agora**. A organização final com `backend/` é o
destino, mas só deve ocorrer em alteração isolada, depois da paridade e fora do
congelamento de apresentação. Se esse marco não couber até 01/12, adiar o
movimento; não adiar os testes nem arriscar dados para cumprir uma árvore de
diretórios. A comparação de alternativas não autoriza executar a mudança.

### Escolha de sessão não elimina a avaliação de JWT

JWT é um formato de token, não um substituto automático de toda a autenticação.
A decisão considera transporte, armazenamento, expiração, revogação, XSS e
CSRF. Não se declara que todo JWT é inseguro ou que toda sessão é segura.
O cenário atual é um cliente web da própria aplicação e identidade Django já
implementada; se surgirem clientes externos ou federação, reavaliar por ADR.

### Sucesso do transporte e sucesso do ETL são diferentes

Um resultado síncrono persistido pode ser representado por HTTP `200` e execução
`falhou`; o frontend deve mostrar falha. Erros antes de haver resultado confiável
terão respostas próprias. Os códigos e envelopes serão formalizados no OpenAPI
da próxima etapa, preservando o serviço que audita falhas após o savepoint.
Não anunciar jobs/`202` ou progresso assíncrono sem implementar esse contrato.

### Angular não substitui a validação ou autorização do backend

Regras cadastrais continuam em Python. Os serializers selecionam campos de
entrada/saída, e os serviços verificam contexto e propriedade. Brutos, eventos,
autores, status e métricas não se tornam campos livres para `PATCH`/`DELETE`.
O antes/depois continua nas evidências existentes, com o mesmo acesso autorizado.

### Hospedagem e preços ainda não são contratação

O documento de deploy compara opções reais e fontes atuais, sem presumir contas,
créditos ou publicação. Mesmo um preço verificável de instância não é orçamento
completo: PostgreSQL, mídia privada, backups, tráfego, tempo de manutenção e
restauração precisam entrar na seleção. Nenhum provedor é aceito apenas por ser
gratuito, e nenhuma publicação foi feita por esta etapa.

## Como aceitar ou revisar os detalhamentos técnicos

Para aceitar ou revisar uma recomendação, registrar responsável humano, data,
escopo aceito, fontes/cotação quando pertinentes, critérios demonstrados e
consequências. Preservar propostas anteriores e apontar a decisão sucessora.
A ADR-013 permanece como decisão histórica, parcialmente substituída pela
ADR-017 na direção da interface e da API. A base Python/Django e a preservação
do ETL continuam válidas. A adoção estratégica não declara os componentes
implementados nem autoriza instalação ou deploy nesta tarefa documental.

O processo se fundamenta no artigo de Michael Nygard sobre ADRs, já catalogado
em [referências](referencias.md) e no [estudo anterior](../etapa-4a/estudo-e-referencias.md#ar-02).
