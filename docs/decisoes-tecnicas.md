# Registro de decisões técnicas (ADR)
Decisões registradas em 29/10/2026; revisão documental e de fontes em 30/10/2026.
O estado abaixo distingue a implementação das regras `2.0.1` do planejamento.

| ADR | Decisão e finalidade | Estado | Fundamentação |
|---|---|---|---|
| 001 | Página pública; operações autenticadas e dados por proprietário | Implementada | [Django auth](referencias-bibliograficas.md#dj-01) e [segurança](referencias-bibliograficas.md#dj-05); política de acesso por objeto interna |
| 002 | Normalizações determinísticas; ambiguidades sem correção inventada | Regras locais implementadas; revisão humana planejada | [pandas](referencias-bibliograficas.md#pd-01); critérios de correção e severidade internos |
| 003 | Django local, pandas e PostgreSQL/Docker; Render/Supabase posteriormente | Ambiente local implementado; hospedagem planejada | [Compose](referencias-bibliograficas.md#ops-01), [JSONB](referencias-bibliograficas.md#db-01), [Render](referencias-bibliograficas.md#plan-02) e [Supabase](referencias-bibliograficas.md#plan-03) |
| 004 | CEP como referência de enriquecimento; preencher somente com bairro específico e cidade/UF coerentes; conflitos revisados | Integrações e revisão planejadas | [ViaCEP](referencias-bibliograficas.md#geo-01) e [BrasilAPI](referencias-bibliograficas.md#geo-02); matriz de decisão interna |
| 005 | CSV, XLS, XLSX e JSON como entradas tabulares | Implementada | [csv](referencias-bibliograficas.md#py-02), [json](referencias-bibliograficas.md#py-03), [openpyxl](referencias-bibliograficas.md#io-01) e [xlrd](referencias-bibliograficas.md#io-02) |
| 006 | DATE no banco, DD/MM/AAAA na apresentação e horário America/Sao_Paulo | Implementada, incluindo meses EN/PT nas regras 2.0.1 | [datetime](referencias-bibliograficas.md#py-05), [PostgreSQL](referencias-bibliograficas.md#db-02), [Django time zones](referencias-bibliograficas.md#dj-07) e [IANA](referencias-bibliograficas.md#tz-01); formatos e fuso escolhidos internamente |
| 007 | Camadas lógicas Landing/Bronze/Silver/Gold, sem exigir DW/Data Lake | Originais e tratados implementados; camada analítica completa planejada | [Padrão Medallion](referencias-bibliograficas.md#plan-04) como inspiração, sem adoção de Databricks |
| 008 | Preservar arquivo/bruto e auditar alterações; nenhuma exclusão silenciosa | Implementada para regras locais | [SHA-256](referencias-bibliograficas.md#py-04) e [transações](referencias-bibliograficas.md#dj-04); snapshots e retenção são políticas internas |
| 010 | Bairro detalhado e agrupamento comercial, preservando Norte/Sul/I/II; sem RA/setor obrigatórios | Dicionário local implementado; gráficos e confronto externo planejados | [ADR-010](adr-010-hierarquia-bairros-dashboard.md) é regra interna de negócio, não classificação oficial atribuída ao IBGE |
| 011 | CNPJ de 14 posições, numérico ou alfanumérico, com cálculo oficial de DV | Implementada sem consulta de situação cadastral | [Manual Receita/SERPRO](referencias-bibliograficas.md#cnpj-01), [perguntas e respostas](referencias-bibliograficas.md#cnpj-02) e [regras detalhadas](etl-transformacao-demais-colunas.md) |
| 012 | Onze cabeçalhos em qualquer ordem, vazios permitidos, extras no bruto, JSON array e uma aba Excel selecionada | Importação implementada; diferenças do contrato alvo documentadas | [Contrato interno](contrato-importacao-arquivos.md); bibliotecas de leitura sustentam o mecanismo, não impõem esse esquema |
| 013 | Python 3.12 e Django 5.2 LTS no backend; lógica e clientes HTTP em Python; interface com Django Templates, HTML, CSS e Bootstrap | Diretriz obrigatória vigente; integrações externas permanecem planejadas | Diretriz do usuário registrada em 30/10/2026; condições detalhadas abaixo |

## Diretriz tecnológica obrigatória — ADR-013

Registrada em 30/10/2026 por determinação do usuário, aplicável às próximas etapas:

- Manter Python 3.12 e Django 5.2 LTS como tecnologias principais do backend.
- Implementar toda a lógica de ETL, normalização, validação, integração com APIs,
  auditoria e persistência em Python.
- Implementar as futuras integrações com ViaCEP, BrasilAPI e IBGE usando clientes
  HTTP Python, sem necessidade de Node.js. Essas integrações continuam planejadas,
  ainda não implementadas.
- Manter a interface com Django Templates, HTML, CSS e Bootstrap. A introdução de
  React, Vue, Angular, Node.js ou outro framework JavaScript exige autorização
  explícita do usuário.
- Usar exemplos externos em JavaScript apenas para compreender o contrato HTTP;
  implementar a funcionalidade equivalente em Python.

Este registro não altera funcionalidades, dependências ou versões de regras.

## Escolhas de bibliotecas e evidências

- [pandas](referencias-bibliograficas.md#pd-01): tabularização e
  [duplicidades por execução](referencias-bibliograficas.md#pd-02), sem descartar linhas.
- [openpyxl](referencias-bibliograficas.md#io-01), [xlrd](referencias-bibliograficas.md#io-02)
  e [defusedxml](referencias-bibliograficas.md#io-03): Excel e inspeção XML segura.
- [ORM](referencias-bibliograficas.md#dj-02), [campos Django](referencias-bibliograficas.md#dj-03),
  [psycopg](referencias-bibliograficas.md#db-03) e transações: persistência local e auditoria.
- [phonenumbers](referencias-bibliograficas.md#val-01) e
  [email-validator](referencias-bibliograficas.md#val-02): validação local;
  e-mail sem DNS e telefone sem completar dígitos.
- [uv](referencias-bibliograficas.md#uv-02) e [python-dotenv](referencias-bibliograficas.md#env-01):
  ambiente e configuração privada.
- [pytest](referencias-bibliograficas.md#test-01), [pytest-django](referencias-bibliograficas.md#test-02),
  [xlwt](referencias-bibliograficas.md#test-04) e [Ruff](referencias-bibliograficas.md#test-03): testes e qualidade.
  Consultas externas com mocks são previstas para futuras integrações.
- [Bootstrap CSS](referencias-bibliograficas.md#web-01),
  [HTML](referencias-bibliograficas.md#web-02) e [CSS próprio](referencias-bibliograficas.md#web-03)
  estão em uso. [Chart.js](referencias-bibliograficas.md#plan-01) permanece planejado.

O inventário e as versões resolvidas estão na [bibliografia](referencias-bibliograficas.md)
e em `uv.lock`. Regras de tamanho, nomes canônicos, snapshots e métricas são decisões
internas; a fonte de uma biblioteca não certifica essas escolhas nem os resultados da amostra.

## Questões ainda abertas
Dicionário definitivo de bairros/vendedores, alinhamento ao contrato JSON alvo,
dimensionamento dos limites após benchmark, retenção dos originais, revisão humana,
hospedagem e rubrica de avaliação. Os limites atuais e o armazenamento privado já
estão implementados; as pendências não significam ausência dessas funcionalidades.
