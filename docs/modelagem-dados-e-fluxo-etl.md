# Modelo de dados e fluxo ETL — Primora ETL

> **Modelo conceitual histórico — 29/10/2026.** O estado “nenhuma tabela/model foi implementado”, as seis entidades e cardinalidades abaixo pertencem à proposta original; não representam o esquema atual. O prazo de 15/11 é o marco registrado naquela proposta, distinto da apresentação em 01/12/2026. Consulte o [diagnóstico atual](etapa-4a/diagnostico.md), a [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017) para a evolução DRF/Angular planejada.

**Versão:** 1.0 — 29/10/2026  
**Situação:** proposta técnica para revisão pela dupla; nenhuma tabela/model foi implementado.  
**Prazo de entrega:** 15/11/2026.

## 1. Escopo e decisões confirmadas

- Desenvolvimento local com Django, pandas e PostgreSQL; Docker Compose planejado. Render + Supabase ficam para etapa posterior.
- Arquivos de entrada: CSV, XLS, XLSX e JSON; exportação: CSV, XLSX e JSON.
- Página de boas-vindas pública; upload, ETL, auditoria, revisão e exportação autenticados.
- Correções determinísticas automáticas, divergências incertas com aprovação/rejeição.
- Originais imutáveis; auditoria por campo e execução, inclusive para correções automáticas.
- CEP validado estruturalmente e consultado via ViaCEP (BrasilAPI como alternativa); bairro vazio preenchido automaticamente apenas quando resposta trouxer bairro específico e município/UF compatíveis. Divergência de bairro exige aprovação.
- Datas exibidas em DD/MM/AAAA; DATE no PostgreSQL; horários exibidos no fuso America/Sao_Paulo.
- Separação lógica Landing/Bronze/Silver/Gold, sem Data Lake ou Data Warehouse completo.
- A base do desafio contém 47 clientes fictícios e 11 colunas; nunca presumir que a razão social/CNPJ correspondem a empresa real.

## 2. Modelo conceitual — seis entidades de domínio

As tabelas de autenticação do Django são adicionais. Os nomes abaixo são conceituais e podem ser adaptados aos nomes de models Django.

### 2.1 ArquivoImportado
**Objetivo:** uma entrada para cada arquivo submetido, sem presumir que arquivos iguais signifiquem uma única execução.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | UUID ou bigint PK | Identificador interno |
| usuario_id | FK para auth.User | Quem enviou |
| nome_original | varchar | Apenas metadado de exibição; não usar como caminho no disco |
| caminho_privado | varchar | Referência interna ao arquivo, sem URL pública |
| formato | enum/texto controlado | csv, xls, xlsx, json |
| tamanho_bytes | bigint | Limite de tamanho ainda a definir |
| sha256 | char(64) | Identificação de conteúdo/reimportação |
| enviado_em | timestamptz | Em UTC; interface em Brasília |
| status_validacao | enum/texto controlado | aceito, rejeitado, inválido |
| mensagem_validacao | texto opcional | Sem segredos/dados sensíveis excessivos |

O arquivo original deve ser guardado fora da pasta pública e fora do Git, com nome interno aleatório.

### 2.2 ExecucaoETL
**Objetivo:** cada processamento é uma execução identificável, mesmo quando reprocessa um arquivo antigo.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | UUID ou bigint PK | Chave da execução |
| arquivo_id | FK ArquivoImportado | Um arquivo pode ser reprocessado |
| usuario_id | FK auth.User | Autor do processamento |
| iniciado_em / finalizado_em | timestamptz | Controle de duração |
| status | enum | pendente, executando, concluido, concluido_com_pendencias, falhou |
| total_linhas / linhas_lidas / linhas_tratadas | int | Contadores coerentes |
| total_alteracoes / total_pendencias / total_invalidos | int | Indicadores |
| versao_regras | varchar | Rastrear mudanças nas regras do ETL |
| erro_resumido | texto opcional | Não incluir traceback com dados pessoais no dashboard |

### 2.3 RegistroBruto
**Objetivo:** preservar a representação original de cada linha, mesmo que incompleta ou inválida.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | PK | Identificador interno |
| execucao_id | FK ExecucaoETL | Pertence a uma execução |
| numero_linha | int | Ordem/linha de origem |
| dados_originais | JSONB | Os 11 atributos recebidos como texto/null, sem normalização |
| status_leitura | enum | lido, formato_invalido, pendente |
| observacao | texto opcional | Erros de leitura |

**Invariante:** unique(execucao_id, numero_linha); registro bruto não é alterado por limpeza. O arquivo original preserva também bytes e detalhes de estrutura que JSONB não preserva.

### 2.4 ClienteTratado
**Objetivo:** representar o resultado tipado de um registro bruto.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | PK | Identificador interno |
| registro_bruto_id | FK RegistroBruto, unique | Um resultado tratado por linha em uma execução |
| id_cliente_origem | varchar | Identificador recebido do dataset, não confundir com PK |
| razao_social | varchar nullable | Nome normalizado |
| cnpj | varchar(14) nullable | Texto alfanumérico (12 primeiras posições A-Z/0-9, 2 verificadores numéricos), sem presumir situação cadastral; ver ADR-011 |
| telefone | varchar nullable | Formato canonizado quando inequívoco |
| email | varchar nullable | Espaços externos removidos, sintaxe avaliada |
| bairro | varchar nullable | Pode ser preenchido por CEP com condições |
| cep | char(8) nullable | Texto preserva zeros iniciais |
| cidade | varchar nullable | Padronizada |
| uf | char(2) nullable | Maiúsculas |
| data_cadastro | date nullable | Formato interno DATE |
| vendedor_responsavel | varchar nullable | Padronizado |
| estado_qualidade | enum | valido, com_pendencias, invalido_ou_nao_verificavel |
| criado_em / atualizado_em | timestamptz | Histórico técnico |

**Importante:** não impor UNIQUE global em id_cliente_origem sem analisar se ele pode reaparecer em múltiplos arquivos/execuções. Evitar apagar cliente ou linha por email repetido.

### 2.5 AlteracaoAuditada
**Objetivo:** uma entrada por campo efetivamente alterado ou sugerido para alteração.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | PK | Chave própria |
| cliente_tratado_id | FK ClienteTratado | Linha afetada |
| execucao_id | FK ExecucaoETL | Contexto |
| campo | varchar controlado | Um dos 11 campos |
| valor_anterior | texto nullable | Valor anterior no estado tratado ou bruto |
| valor_proposto | texto nullable | Novo valor sugerido |
| valor_aplicado | texto nullable | Nulo se decisão pendente |
| regra_codigo / regra_versao | varchar | Critério determinístico reproduzível |
| fonte | varchar | regra_local, viacep, brasilapi, revisao_humana |
| status | enum | aplicada_automaticamente, proposta, aprovada, rejeitada |
| instante | timestamptz | Registro do evento |
| usuario_decisor_id | FK auth.User nullable | Somente quando revisão humana |
| justificativa | texto nullable | Razão da aprovação/rejeição |
| evidencia_referencia | JSONB nullable | Metadados mínimos da consulta; sem guardar segredos |

Distinguir eventos de auditoria imutáveis do status operacional atual; preferir adicionar evento de decisão a reescrever histórico. Eventuais atualizações do status devem conservar quem e quando decidiu.

### 2.6 PendenciaRevisao
**Objetivo:** fila de trabalho para divergências ou valores não verificáveis, separada do histórico de auditoria.

| Atributo | Tipo candidato | Regra |
|---|---|---|
| id | PK | Chave própria |
| cliente_tratado_id | FK ClienteTratado | Cliente |
| alteracao_auditada_id | FK AlteracaoAuditada nullable | Sugestão correspondente |
| campo | varchar | Campo em questão |
| tipo | enum | divergencia, ausente, invalido, ambiguidade |
| descricao | texto | Explicação legível |
| status | enum | aberta, aprovada, rejeitada, resolvida_sem_alteracao |
| responsavel_id | FK auth.User nullable | Usuário que decidiu |
| decidida_em | timestamptz nullable | Data/hora da decisão |
| justificativa | texto nullable | Decisão rastreável |

Uma pendência pode não ter valor sugerido (por exemplo, CEP zerado); portanto sua ligação com AlteracaoAuditada é opcional.

### Complemento analítico aprovado — ADR-010
O campo `bairro` de `ClienteTratado` representa o **bairro_padronizado detalhado**, inclusive `Guará I/II` e `Taguatinga Norte/Sul`. Para gráficos, `bairro_agrupamento` é um atributo derivado preferencialmente por dicionário/tabela de referência, sem necessidade de duplicar coluna física. O resultado deve permitir agregação e detalhamento coerentes, e sempre filtrar execução/deduplicação para não misturar importações. Ver [ADR-010](adr-010-hierarquia-bairros-dashboard.md).

## 3. Relacionamentos e cardinalidade

```mermaid
erDiagram
    ARQUIVO_IMPORTADO ||--o{ EXECUCAO_ETL : processado_em
    EXECUCAO_ETL ||--o{ REGISTRO_BRUTO : contem
    REGISTRO_BRUTO ||--o| CLIENTE_TRATADO : produz
    CLIENTE_TRATADO ||--o{ ALTERACAO_AUDITADA : possui
    CLIENTE_TRATADO ||--o{ PENDENCIA_REVISAO : possui
    ALTERACAO_AUDITADA o|--o| PENDENCIA_REVISAO : gera
```

Explicação: um arquivo pode ser processado várias vezes; cada execução possui várias linhas brutas; cada linha pode gerar um registro tratado ou permanecer sem resultado caso falhe a leitura; cada tratado pode gerar várias alterações e várias pendências.

## 4. Fluxo de processamento proposto

1. **Autenticar e autorizar** usuário responsável.
2. **Receber o arquivo**: limites de tamanho, extensão, inspeção de conteúdo, proteção contra planilhas perigosas, validação de estrutura e armazenamento privado do original.
3. **Criar ArquivoImportado e ExecucaoETL** com identificadores e status.
4. **Extrair e preservar** linhas em RegistroBruto, indicando número de linha, sem correções.
5. **Padronizar com pandas** coluna por coluna: IDs, nomes, CNPJ, telefone, email, bairro, CEP, cidade, UF, data, vendedor.
6. **Validar estruturalmente**, mantendo valores inválidos e alertas sem apagar linhas.
7. **Enriquecer CEP**: consultar cada CEP distinto elegível uma vez por execução; timeout, cache e fallback. Não tratar resposta vazia/falha como inexistência comprovada.
8. **Aplicar apenas correções seguras**. Registrar cada antes/depois com regra, versão, fonte e execução.
9. **Gerar pendências** para conflito bairro/CEP, dados ambíguos e informações inválidas sem correção segura.
10. **Persistir os resultados** de forma transacional, mantendo consistência entre registros e auditoria.
11. **Oferecer revisão autenticada**: aprovação altera campo tratado e registra evento; rejeição mantém o valor e registra motivo; uma decisão não muda o RegistroBruto.
12. **Exibir dashboard** com totais, correções, pendências e distribuição por bairro; permitir exportação autorizada e protegida.
13. **Finalizar ExecucaoETL**, métricas e estado.

## 5. Exemplo conceitual de auditoria

Entrada: `bairro_informado = "aguas claras"` e `cep = "71.926-750"`.

- Na leitura bruta, ambos permanecem exatamente como recebidos.
- CEP tratado: `71926750`; alteração aplicada automaticamente; regra `CEP_REMOVER_MASCARA`.
- Bairro tratado: `Águas Claras` se houver equivalência aprovada; registrar `BAIRRO_EQUIVALENCIA`.
- Consulta CEP: verificar endereço e coerência de cidade/UF; se houver bairro distinto, **não** substituir automaticamente; gerar pendência e registrar fonte/data da sugestão.
- Se o usuário aprovar, persistir nova versão tratada e adicionar evento de auditoria com usuário e justificativa.

Este é um exemplo de fluxo; **não representa resultado real da API**.

## 6. Regras de integridade e repetição

- Integridade referencial entre importação, execução, bruto, tratado e auditoria.
- Arquivo idêntico (SHA-256) pode ser enviado mais de uma vez; avisar ou permitir reprocessar, mas não duplicar sem intenção.
- Reexecutar pipeline deve produzir transformações determinísticas com mesma versão de regras e respostas de API simuladas; histórico por execução é independente.
- Aprovação/rejeição precisa de autorização, controle contra dupla decisão e transação para atualizar tratado, pendência e auditoria juntos.
- Evitar atualizar registros brutos, manter eventos de auditoria verificáveis.
- Fonte de CEP e data de consulta registradas; dados retornados por API não substituem a verdade humana automaticamente em conflitos.

## 7. Segurança, desempenho e apresentação

- Login do Django para operações; página inicial pública.
- Upload privado, restrição de extensão/conteúdo/tamanho, e sem execução de arquivos.
- Segredos via .env fora do Git; banco com privilégios mínimos.
- Controle de acesso por objeto nas consultas de importação e exportação.
- Tratamento de CSV formula injection ao exportar planilhas.
- APIs externas com tempo limite, fallback e testes usando mocks; evitar consultas repetidas por CEP.
- Apresentar ao vivo um arquivo de teste, contagens, uma normalização automática, preenchimento de bairro elegível, uma pendência de conflito, aprovação e comparação da auditoria original/tratado.

## 8. Decisões a validar antes de codificar

1. Dicionário exato de bairros e abreviações (não fundir Guará I/II nem subdivisões sem justificativa).
2. Formato aceito de JSON: array de objetos e, opcionalmente, objeto com chave `clientes`.
3. Limite máximo de upload e estratégia para arquivos originais na máquina local/containers.
4. Política de datas ambíguas e tratamento de planilhas com múltiplas abas.
5. Se revisão acontece campo a campo ou permite lote (recomendação inicial: campo a campo).
6. Política de exclusão/retenção dos uploads e proteção no ambiente hospedado posteriormente.

## 9. Critérios de aceite para a dupla

- Dados originais preservados; nenhum registro excluído silenciosamente.
- Importar 4 formatos suportados em testes controlados.
- Regras das 11 colunas verificáveis com testes unitários.
- CEP normalizado e validado sem inventar endereço; consultas externas simuláveis.
- Corrigir bairro vazio automaticamente apenas sob condições definidas; divergência pede revisão.
- Auditoria de correções e decisões humanas consultável.
- Dashboard e exportações coerentes com as tabelas.
- Aplicação local com autenticação, segurança e documentação reproduzível.
