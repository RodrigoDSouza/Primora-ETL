# Registro de decisões técnicas (ADR)
Decisões registradas em 29/10/2026; revisão documental e de fontes em 30/10/2026.
Atualização da Etapa 3A em 03/11/2026; as regras locais `2.0.1` são preservadas.
Referências de telefonia complementadas em 03/11/2026, sem mudança funcional.
Auditoria de operações e seus solicitantes acrescentada na Etapa 3D em 04/11/2026.
Consolidação arquitetural em 04/11/2026: ADR-017 registra a adoção incremental
de DRF e Angular e substitui parcialmente a ADR-013, preservada como histórico.

| ADR | Decisão e finalidade | Estado | Fundamentação |
|---|---|---|---|
| 001 | Página pública; operações autenticadas e dados por proprietário | Implementada | [Django auth](referencias-bibliograficas.md#dj-01) e [segurança](referencias-bibliograficas.md#dj-05); política de acesso por objeto interna |
| 002 | Normalizações determinísticas; ambiguidades sem correção inventada | Regras locais implementadas; revisão humana planejada | [pandas](referencias-bibliograficas.md#pd-01); critérios de correção e severidade internos |
| 003 | Django local, pandas e PostgreSQL/Docker; Render/Supabase posteriormente | Ambiente local implementado; hospedagem planejada | [Compose](referencias-bibliograficas.md#ops-01), [JSONB](referencias-bibliograficas.md#db-01), [Render](referencias-bibliograficas.md#plan-02) e [Supabase](referencias-bibliograficas.md#plan-03) |
| 004 | CEP como referência de enriquecimento; preencher somente com bairro específico e cidade/UF coerentes; conflitos revisados | ViaCEP/BrasilAPI implementados sob ativação explícita; revisão humana planejada | [ViaCEP](referencias-bibliograficas.md#geo-01) e [BrasilAPI](referencias-bibliograficas.md#geo-02); matriz de decisão interna |
| 005 | CSV, XLS, XLSX e JSON como entradas tabulares | Implementada | [csv](referencias-bibliograficas.md#py-02), [json](referencias-bibliograficas.md#py-03), [openpyxl](referencias-bibliograficas.md#io-01) e [xlrd](referencias-bibliograficas.md#io-02) |
| 006 | DATE no banco, DD/MM/AAAA na apresentação e horário America/Sao_Paulo | Implementada, incluindo meses EN/PT nas regras 2.0.1 | [datetime](referencias-bibliograficas.md#py-05), [PostgreSQL](referencias-bibliograficas.md#db-02), [Django time zones](referencias-bibliograficas.md#dj-07) e [IANA](referencias-bibliograficas.md#tz-01); formatos e fuso escolhidos internamente |
| 007 | Camadas lógicas Landing/Bronze/Silver/Gold, sem exigir DW/Data Lake | Originais e tratados implementados; camada analítica completa planejada | [Padrão Medallion](referencias-bibliograficas.md#plan-04) como inspiração, sem adoção de Databricks |
| 008 | Preservar arquivo/bruto e auditar alterações; nenhuma exclusão silenciosa | Implementada para regras locais e enriquecimento da Etapa 3A | [SHA-256](referencias-bibliograficas.md#py-04) e [transações](referencias-bibliograficas.md#dj-04); snapshots e retenção são políticas internas |
| 010 | Bairro detalhado e agrupamento comercial, preservando Norte/Sul/I/II; sem RA/setor obrigatórios | Dicionário local e confronto postal implementados; gráficos planejados | [ADR-010](adr-010-hierarquia-bairros-dashboard.md) é regra interna de negócio, não classificação oficial atribuída ao IBGE |
| 011 | CNPJ de 14 posições, numérico ou alfanumérico, com cálculo oficial de DV | Implementada sem consulta de situação cadastral | [Manual Receita/SERPRO](referencias-bibliograficas.md#cnpj-01), [perguntas e respostas](referencias-bibliograficas.md#cnpj-02) e [regras detalhadas](etl-transformacao-demais-colunas.md) |
| 012 | Onze cabeçalhos em qualquer ordem, vazios permitidos, extras no bruto, JSON array e uma aba Excel selecionada | Importação implementada; diferenças do contrato alvo documentadas | [Contrato interno](contrato-importacao-arquivos.md); bibliotecas de leitura sustentam o mecanismo, não impõem esse esquema |
| 013 | Python 3.12 e Django 5.2 LTS no backend; lógica e clientes HTTP em Python; interface com Django Templates, HTML, CSS e Bootstrap | Histórica, parcialmente substituída pela ADR-017 quanto à exclusividade de Templates e à adoção de Angular; backend Python e preservação do ETL mantidos | Diretriz do usuário registrada em 30/10/2026; texto original preservado abaixo |
| 014 | Integração postal opcional, limitada e auditável, sem alterar snapshots históricos | Implementada na Etapa 3A; mocks executados, homologação real pendente | [urllib](referencias-bibliograficas.md#py-11), GEO-01/GEO-02 e [registro da Etapa 3A](implementacao-etapa-3a.md); políticas de limites/enriquecimento internas |
| 015 | Eventos centralizados com iniciador separado da origem automática, sem autoria histórica inferida | Implementada na Etapa 3D; revisão humana e IA futuras | [Django auth](referencias-bibliograficas.md#dj-01), [ORM](referencias-bibliograficas.md#dj-02), [transações](referencias-bibliograficas.md#dj-04), [Admin](referencias-bibliograficas.md#dj-08), [OWASP Logging](referencias-bibliograficas.md#sec-01) e [registro da Etapa 3D](implementacao-etapa-3d.md) |
| 016 | Histórico Django por proprietário, evidências detalhadas por referência e causalidade opcional entre eventos | Implementada como evolução da Etapa 3D; edição/exclusão lógica futuras | [Contrato da auditoria detalhada](auditoria-detalhada.md), [paginação Django](referencias-bibliograficas.md#dj-09), [privilégios PostgreSQL](referencias-bibliograficas.md#db-04) e [OWASP Logging](referencias-bibliograficas.md#sec-01) |
| 017 | Evoluir incrementalmente para monólito modular Django + DRF, REST versionado e Angular | Direção adotada; API inicial de leitura entregue na Etapa 4B; Angular e demais incrementos futuros; substitui parcialmente a ADR-013 | [Etapa 4A](etapa-4a/README.md), [API de leitura 4B](etapa-4b-api-rest.md), [estudo e fontes](etapa-4a/estudo-e-referencias.md) e registro abaixo |

## Diretriz tecnológica obrigatória — ADR-013

**Estado em 04/11/2026:** decisão histórica parcialmente substituída pela
[ADR-017](#adoção-incremental-de-drf-e-angular--adr-017). A exigência de autorização
para Angular foi atendida pela nova direção solicitada pelo usuário; a exclusividade
da interface em Templates deixa de ser a arquitetura-alvo. O backend Python/Django,
as regras ETL e a manutenção dos templates durante a transição continuam válidos.
O texto original abaixo é preservado para explicar as escolhas das etapas anteriores.

Registrada em 30/10/2026 por determinação do usuário, aplicável às próximas etapas:

- Manter Python 3.12 e Django 5.2 LTS como tecnologias principais do backend.
- Implementar toda a lógica de ETL, normalização, validação, integração com APIs,
  auditoria e persistência em Python.
- Implementar as futuras integrações com ViaCEP, BrasilAPI e IBGE usando clientes
  HTTP Python, sem necessidade de Node.js. Em 03/11/2026, ViaCEP/BrasilAPI foram
  implementados na Etapa 3A; IBGE continua planejado.
- Manter a interface com Django Templates, HTML, CSS e Bootstrap. A introdução de
  React, Vue, Angular, Node.js ou outro framework JavaScript exige autorização
  explícita do usuário.
- Usar exemplos externos em JavaScript apenas para compreender o contrato HTTP;
  implementar a funcionalidade equivalente em Python.

Este registro não altera funcionalidades, dependências ou versões de regras.

## Consulta postal controlada — ADR-014

Registrada em 03/11/2026. `normalization.py` permanece determinístico e local,
com versão `2.0.1`; enriquecimento ocorre depois, no perfil externo versionado
`3a.1+local2.0.1`. Habilitação exige `ETL_CEP_ENABLED=True` e `--consultar-cep`
no comando administrativo. As views não ativam HTTP. O cliente usa a biblioteca
padrão `urllib`, suficiente para GETs HTTPS limitados, sem nova dependência.

ViaCEP é principal. BrasilAPI CEP V2 é alternativa em falha técnica, não encontrado
e bairro incompleto/genérico; cotejo explícito pode ser solicitado por
`--verificar-fontes`. Cada CEP tem no máximo uma chamada por fonte/execução.
No cotejo explícito, limite que impede a segunda chamada ou indisponibilidade de
qualquer fonte bloqueiam enriquecimento; uma resposta isolada não completa o cotejo.
Timeout, teto de CEPs e requisições, orçamento de tempo e intervalo são obrigatórios.
O retorno `erro: true` do ViaCEP é distinguido de indisponibilidade; HTTP 404
agregado da BrasilAPI não é prova suficiente de inexistência. Fontes contraditórias
geram pendência, sem seleção arbitrária.

Somente CEP é enviado. Tentativas são normalizadas para campos postais e códigos
sanitizados; não se persiste payload integral nem mensagens arbitrárias.
`ConsultaCEP` é única por execução/CEP. Seu vínculo opcional ao cliente e
`ResultadoValidacao.detalhes` permitem rastrear evidência e propostas;
`AlteracaoAuditada` registra somente mudanças aplicadas. A migration é aditiva
e não recalcula resultados anteriores.
Sem tentativas por limite, `consultado_em` é nulo. Rollback desfaz as evidências
parciais e preserva na execução a configuração e as contagens de HTTP já realizado.

O bairro existente é preservado. Preenchimento exige ausência no bruto, contexto
completo/coerente, CEP exato, bairro específico e logradouro. Centro, Zona Rural,
nome do município/UF e nomes abrangentes do DF não autorizam preenchimento automático.
UF/cidade não são completados nesta etapa. Detalhes Norte/Sul/I/II e equivalências
da ADR-010 são mantidos; divergências de nomenclatura do DF exigem revisão contextual.
Para UF DF no cadastro e na API, cidade diferente gera pendência
`CEP_LOCALIDADE_DF_PENDENTE`, sem presumir conflito municipal e sem preencher bairro.
Esses critérios conservadores são política interna, sem certificação pelo provedor.

Os testes usam mocks; a homologação real dos endpoints permanece pendente.
Sem IBGE, interface completa de aprovação/rejeição, dashboard Gold ou nova stack.

## Auditoria de operações e solicitantes — ADR-015

Registrada em 04/11/2026. `EventoAuditoria` acrescenta uma trilha operacional
centralizada em `services/audit.py`, mantendo a semântica de `AlteracaoAuditada`
para valores efetivamente alterados e de `ConsultaCEP` para evidências postais.
Os eventos vinculam arquivo/execução, identificador técnico da entidade, resultado,
origem, iniciador e eventual decisor humano. Horários usam o timezone do Django.

`ArquivoImportado.usuario` e `ExecucaoETL.usuario` são preservados. Nas telas,
o iniciador vem de `request.user`, após autenticação e autorização por proprietário;
campos de formulário não escolhem a identidade do autor. O comando de terminal
mantém o uso do proprietário para autorizar o serviço legado, mas registra os
eventos com origem `sistema` e iniciador nulo: não há autenticação do operador
na CLI. Transformações e conclusões têm origem `sistema`, ainda que o iniciador
autenticado seja conhecido. `usuario_decisor` permanece nulo nessas operações.

Recebimento, confirmação, início/conclusão, reprocessamento, falha e solicitação/
resultado agregado de CEP têm pontos explícitos de gravação. Os emissores respeitam
os retornos idempotentes e não geram eventos por leitura, campo ou CEP individual.
A migration `0004_evento_auditoria` apenas cria a nova estrutura: não reprocessa,
não altera registros históricos e não gera eventos retroativos a partir do dono.

Os eventos de sucesso são escritos na mesma transação dos efeitos confirmados.
O lote usa savepoint; a falha é registrada fora dele, depois de seu rollback,
e persiste quando a transação externa do serviço confirma. Não se usa um callback
`on_commit` para separar o sucesso do seu evento. Rollback de um chamador externo,
queda do processo e indisponibilidade do banco são limites explícitos desta
estratégia síncrona; uma trilha externa durável exigiria trabalho adicional.

Metadados aceitam somente campos técnicos permitidos, com tipos controlados,
como contagens, indicadores booleanos e UUID do tratamento anterior. Não incluem
dados cadastrais, CEP, nome/caminho de arquivo, mensagem arbitrária de exceção,
credenciais ou payload integral. A inspeção administrativa exige a permissão
`etl.view_eventoauditoria`; adição, edição, exclusão e ações em lote não estão
disponíveis. Essas barreiras da aplicação e os vínculos `PROTECT` não substituem
controle de acesso do banco, backups e uma política operacional de retenção,
nem garantem imutabilidade contra administradores do banco.

Os tipos de aprovação/rejeição de correção, solicitação de análise por IA e
sugestão de IA ficam reservados no modelo. Revisão humana ainda precisará de
autorização e transição de estado próprias; IA ainda precisará de módulo e
governança próprios. Esta etapa não produz decisões humanas ou sugestões de IA.

## Histórico e evidências individuais — ADR-016

Registrada em 04/11/2026 como evolução da ADR-015. O Histórico de Auditoria é
somente leitura na aplicação Django, sem exigir acesso ao Admin. A autorização
padrão usa o proprietário do arquivo; a permissão explícita `etl.view_all_audit`
amplia somente a consulta da auditoria. Ela não libera tratamento, download ou
edição dos arquivos de terceiros. Staff e a permissão de visualização do modelo
não concedem automaticamente essa consulta global.

Os eventos operacionais continuam agregados. O detalhe da execução consulta
`RegistroBruto`, `ClienteTratado`, `AlteracaoAuditada`, `ResultadoValidacao` e
`ConsultaCEP` como evidências reais. Cada inserção é demonstrada pelo registro
persistido e seus valores; cada normalização tem antes/depois em
`AlteracaoAuditada`. Não se criam eventos ou cópias de dados pessoais por campo
apenas para alimentar a interface. A execução relaciona o resumo aos detalhes.

A migration `0005_detalhes_auditoria` acrescenta `evento_origem`, uma relação
opcional protegida que liga novos eventos às operações que os antecederam, além
da permissão global e dos tipos reservados para inserção manual, alteração manual
e exclusão lógica. Não há atualização de dados antigos. A origem dos novos
eventos é validada contra o arquivo da operação; históricos sem autoria ou
causalidade registrada continuam com essas lacunas explícitas.

Filtros e opções partem do mesmo escopo autorizado. A paginação é feita em
QuerySets no servidor, antes de carregar o detalhamento da página. Templates
usam escape HTML; o detalhe expõe campos cadastrais conhecidos, sem publicar
caminho privado, payload integral de API ou colunas extras arbitrárias do bruto.
O proprietário e o auditor global autorizado podem ver os valores necessários
à comparação; estes não são incluídos nos metadados operacionais.

Não existe exclusão lógica nesta entrega. Seu contrato futuro exige identificar
o dado tratado que deixa de estar ativo, o solicitante/decisor autenticado e o
motivo, preservando bruto e snapshots anteriores. Não será inferida exclusão pela
mera conversão de um valor inválido em nulo durante a normalização. Aprovação,
rejeição e IA também continuam sem produtores ou interface. A transação e os
limites de persistência da ADR-015 permanecem válidos; a interface não oferece
imutabilidade absoluta contra acesso privilegiado ao banco ou aos backups.

## Adoção incremental de DRF e Angular — ADR-017

**Data:** 04/11/2026. **Estado:** direção arquitetural adotada por solicitação
explícita do usuário; implementação e contratos detalhados ainda pendentes.
Não se registra aprovação do professor ou implantação inexistente.

**Evolução posterior — 04/11/2026:** a [Etapa 4B](etapa-4b-api-rest.md)
implementa DRF e cinco consultas HTTP de leitura sob `/api/v1/`, incluindo health,
sem substituir Templates ou mover o Django. Angular e comandos REST continuam
futuros. O texto abaixo conserva o contexto e as estimativas da decisão original;
contratos efetivamente entregues e verificações estão no registro de 4B.

### Contexto e decisão

O Primora já possui importação, tratamento pandas, persistência PostgreSQL,
autenticação por sessão e auditoria detalhada com Django Templates. Reescrever
essas entregas comprometeria a preservação dos dados e o prazo de apresentação
em **01/12/2026**. A [Etapa 4A](etapa-4a/README.md) passa a ser a referência
principal da arquitetura-alvo; [docs/arquitetura](arquitetura/arquitetura-alvo.md)
conserva estudos complementares e uma fotografia posterior do repositório.

Adotar **monólito modular Django 5.2, API REST com DRF sob `/api/v1/` e frontend
Angular/TypeScript**, em incrementos pequenos e reversíveis. As regras de
importação, normalização, validação, integração e auditoria continuam no backend.
DRF será um adaptador para os serviços existentes, sem duplicar essas regras em
serializers ou no Angular. As fronteiras de módulos são responsabilidades-alvo,
sem criar automaticamente nove apps ou trocar o rótulo Django `etl`.

Manter o Django e o Compose na raiz inicialmente. A árvore final com `backend/`,
`frontend/`, `docs/`, `infra/` e `data/` é uma organização recomendada, cuja
movimentação física depende de paridade e ensaio de armazenamento/imports/volumes.
Preservar modelos, migrations, originais, snapshots, histórico de auditoria,
contratos de dados e testes. Templates continuam disponíveis até a substituição
validada de cada fluxo. Esta ADR não instala dependências nem altera código.

Para o primeiro cliente web, a recomendação técnica é mesma origem, sessão
Django, cookies seguros e CSRF, com autorização no servidor por proprietário e
permissões explícitas. JWT depende de necessidade demonstrada de clientes ou
origens independentes; não é obrigatório por haver REST. Google/OIDC continua
opção futura sujeita a desenho próprio. A configuração de autenticação da API
precisa de revisão e testes antes de ser considerada implementada.

### Alternativas e consequências

| Alternativa | Benefício | Custo ou limite | Encaminhamento |
|---|---|---|---|
| Continuar somente com Templates | Menor esforço imediato e reaproveitamento integral | Não atende à direção de cliente Angular separado e contrato REST reutilizável | Mantida como interface de transição e contingência para demonstração |
| JSON com views Django sem DRF | Dispensa biblioteca adicional | Serialização, validação de entrada, paginação e contratos exigem mais convenções próprias | Não selecionada para a API-alvo |
| DRF + Angular incremental | Reaproveita ORM/serviços; explicita contratos; permite evoluir telas separadamente | Dois ambientes de desenvolvimento, aprendizado, testes de integração e compatibilidade | Selecionada, começando por consulta autenticada |
| Reescrita ou mudança de todas as pastas junto com a API | Estrutura final imediata | Concentra regressões de caminhos, migrations, arquivos e infraestrutura | Adiada; sem reescrita das funcionalidades prontas |
| Microserviços | Implantação e escala independentes em contextos que precisem disso | Comunicação distribuída, observabilidade e operação adicionais para equipe de três | Não selecionados nesta fase |

Benefícios esperados, ainda sem métricas medidas: separação entre apresentação e
regras de negócio, contratos versionados testáveis e limites internos que podem
evoluir sem distribuição prematura. Os principais custos são aprendizado Angular/DRF,
toolchain frontend futura, testes de autorização/contrato, manutenção temporária de
duas interfaces e preparação de deploy com persistência privada.

### Esforço, custo, prazo e riscos

O [plano principal de migração e equipe](etapa-4a/migracao-e-equipe.md) estima
**90–156 horas-pessoa**, ou **108–203 com contingência**, para o recorte priorizado;
uma mudança física posterior para `backend/` adiciona **8–20 horas-pessoa**.
São estimativas de planejamento, sem medição de produtividade ou garantia de
conclusão. Horas de três desenvolvedores não se convertem automaticamente em prazo
linear: contratos, revisão e integração são dependências comuns. Não há custo
monetário de pessoal informado, orçamento aprovado ou provedor contratado.

O calendário até 01/12 prioriza baseline e contrato, API de leitura, primeiro
fluxo Angular, integração e homologação/deploy ensaiado; critérios e datas estão
no plano, sem repetir outra agenda aqui. O marco original de 15/11 permanece no
histórico, distinto da apresentação. Se faltar capacidade, adiar telas secundárias,
IA, Google login e mudança física de diretórios, preservando um fluxo demonstrável
e os templates funcionais. O recorte deve ser explicitado à equipe, sem afirmar
que um incremento incompleto cumpriu seus critérios.

Riscos: vazamento entre proprietários na API; CSRF/CORS incorretos; perda da
identidade do iniciador ou mudança dos limites transacionais da auditoria; quebra
de imports serializados nas migrations e dos caminhos baseados em `BASE_DIR`;
troca acidental do volume PostgreSQL ao mover Compose; custo de aprendizagem;
persistência/backup insuficientes em planos gratuitos. Mitigar com incrementos de
leitura, testes negativos de permissão, comparação de evidências, backups restaurados
em ambiente isolado e escolha de hospedagem com banco e originais persistentes.
Alternativas e limites de custo estão no
[estudo de deploy](arquitetura/estrategia-testes-deploy.md); referências de preço
são datadas e exigem nova cotação antes da contratação.

### Aceite e substituição parcial da ADR-013

Cada incremento precisa cumprir os [critérios de migração](etapa-4a/migracao-e-equipe.md):
preservação da baseline, contrato REST versionado, autorização por objeto, paridade
de dados/auditoria e rollback ensaiado. Retornar uma rota/tela ao adaptador Django
não deve apagar gravações válidas feitas pela API; rollback de código não significa
restaurar um banco antigo sobre dados novos. Nenhum template é removido antes da
aceitação do fluxo equivalente.

Esta decisão substitui **somente** a exclusividade futura de Templates e a
restrição anterior à adoção de Angular/TypeScript e sua ferramenta de build.
Preserva a ADR-013 no histórico e mantém Python/Django no backend, clientes HTTP
em Python e as regras ETL existentes. Não declara DRF, Angular, autenticação Google,
IA no produto, CI ou deploy implementados. As propostas 4A e ARQ detalham esta
direção, com os estados e condições registrados em seus documentos.

### Fundamentação

As documentações oficiais de Django, DRF (serialização, permissões e versionamento)
e Angular sustentam os mecanismos; não comprovam implementação no Primora.
*Architecture Patterns with Python*, de Harry Percival e Bob Gregory, sustenta
fronteiras e serviços; *Monolith First*, de Martin Fowler, fundamenta evitar
distribuição prematura; *Documenting Architecture Decisions*, de Michael Nygard,
fundamenta preservar decisões substituídas. Títulos, autores, URLs e limites de
leitura estão no [estudo bibliográfico principal](etapa-4a/estudo-e-referencias.md).

## Escolhas de bibliotecas e evidências

- [pandas](referencias-bibliograficas.md#pd-01): tabularização e
  [duplicidades por execução](referencias-bibliograficas.md#pd-02), sem descartar linhas.
- [openpyxl](referencias-bibliograficas.md#io-01), [xlrd](referencias-bibliograficas.md#io-02)
  e [defusedxml](referencias-bibliograficas.md#io-03): Excel e inspeção XML segura.
- [ORM](referencias-bibliograficas.md#dj-02), [campos Django](referencias-bibliograficas.md#dj-03),
  [psycopg](referencias-bibliograficas.md#db-03) e transações: persistência local e auditoria.
- [phonenumbers](referencias-bibliograficas.md#val-01), port Python de
  [libphonenumber](referencias-bibliograficas.md#val-04): parse, validação por
  metadados e formatos E.164/nacional/internacional. Plano brasileiro e nono
  dígito são fundamentados em [TEL-01](referencias-bibliograficas.md#tel-01) e
  [TEL-02](referencias-bibliograficas.md#tel-02); numeração internacional em
  [TEL-03](referencias-bibliograficas.md#tel-03). Não confirma linha ativa ou titularidade.
- [email-validator](referencias-bibliograficas.md#val-02): validação local de
  sintaxe, com entregabilidade desativada e sem DNS.
- [uv](referencias-bibliograficas.md#uv-02) e [python-dotenv](referencias-bibliograficas.md#env-01):
  ambiente e configuração privada.
- [pytest](referencias-bibliograficas.md#test-01), [pytest-django](referencias-bibliograficas.md#test-02),
  [xlwt](referencias-bibliograficas.md#test-04) e [Ruff](referencias-bibliograficas.md#test-03): testes e qualidade.
  Consultas externas de CEP são verificadas com mocks na Etapa 3A.
- [Bootstrap CSS](referencias-bibliograficas.md#web-01),
  [HTML](referencias-bibliograficas.md#web-02) e [CSS próprio](referencias-bibliograficas.md#web-03)
  estão em uso. [Chart.js](referencias-bibliograficas.md#plan-01) permanece planejado.

O inventário e as versões resolvidas estão na [bibliografia](referencias-bibliograficas.md)
e em `uv.lock`. Regras de tamanho, nomes canônicos, snapshots e métricas são decisões
internas; a fonte de uma biblioteca não certifica essas escolhas nem os resultados da amostra.

### Alcance da decisão para telefones

As ADRs 002 e 008 se concretizam em `_phone`: entradas nacionais são interpretadas
como brasileiras nos casos previstos, `00` é uma convenção aceita, separadores
são explícitos e o E.164 precisa conservar os dígitos esperados. Inválidos
permanecem como texto aparado, sem excluir a linha; o bruto é preservado.
Esses critérios e a proibição de completar DDD/nono dígito são decisões do
Primora, sem atribuí-las à Anatel.

O formatador `format_phone` e o filtro `telefone_apresentacao` já usam os
formatos da biblioteca na interface, sem alterar o dado persistido. Estrutura,
compatibilidade com padrões atribuíveis, ativação e titularidade têm alcances
distintos. Metadados locais atualizáveis não substituem a regulamentação oficial.
Ver [mapeamento do código e limites](apresentacao-telefones.md) e
[fontes verificadas e pendência normativa](referencias-bibliograficas.md#conferência-de-telefonia--03112026).

## Questões ainda abertas
Dicionário definitivo de bairros/vendedores, alinhamento ao contrato JSON alvo,
dimensionamento dos limites após benchmark, retenção dos originais, revisão humana,
hospedagem e rubrica de avaliação. Os limites atuais e o armazenamento privado já
estão implementados; as pendências não significam ausência dessas funcionalidades.
