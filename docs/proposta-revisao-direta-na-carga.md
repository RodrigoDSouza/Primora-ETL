# Rascunho — Revisão direta dos registros na tela Carga

**Status:** proposta funcional para validação antes da implementação.  
**Branch de referência:** `feat/importacao-temporaria-anonima`.  
**Objetivo:** simplificar a revisão dos dados tratados, eliminando o fluxo operacional separado de aprovação/rejeição e mantendo a integridade, a rastreabilidade e a exportação Gold.

## 1. Decisão de produto

A revisão humana será realizada diretamente na tela **Carga**, no próprio registro que apresenta inconsistências.

O usuário responsável pela importação será também quem corrige e valida os dados. Não haverá um segundo aprovador para correções comuns.

A aba/central separada **Revisão humana**, a seleção de execuções em etapas e a fila de aprovação deixam de fazer parte do fluxo operacional principal.

## 2. Experiência proposta

A tela Carga passa a concentrar os registros tratados e sua resolução.

### 2.1 Organização

- Exibir os registros em lista paginada.
- Cada registro poderá ser expandido individualmente.
- Mostrar, no registro expandido, os valores originais, os valores tratados, os campos alterados automaticamente e as validações encontradas.
- Permitir edição direta dos campos que possuam contrato de correção suportado.
- Não obrigar o usuário a navegar para outra tela para corrigir ou validar.

### 2.2 Filtros

Manter somente três visões operacionais:

1. **Todos:** todos os registros da execução.
2. **Pendentes:** registros que ainda possuem erro bloqueante ou correção/validação humana necessária.
3. **Resolvidos:** registros cujas regras aplicáveis foram reexecutadas e não apresentam erros bloqueantes.

Alertas informativos ou não bloqueantes continuam visíveis no registro, mas não devem manter o registro pendente por si só. A política de bloqueio deve ser explícita e compartilhada com a projeção Gold.

Não haverá filtro/aba separado chamado “Revisão humana”. A necessidade de intervenção será indicada pelo estado do registro e pelos detalhes das validações.

### 2.3 Cartão/expansão do registro

O registro expandido deve apresentar:

- Número da linha e identificação do cliente.
- Estado atual: pendente ou resolvido.
- Campo com problema e código/mensagem da regra.
- Valor original recebido.
- Valor produzido pelo tratamento automático.
- Campo editável com o valor que o usuário deseja corrigir.
- Ação **Validar registro**.
- Resultado da última validação, incluindo regras que continuam falhando.

A interface não deve marcar um registro como resolvido apenas porque o usuário salvou um valor ou clicou no botão. O estado é determinado pela resposta do backend.

## 3. Fluxo funcional ponta a ponta

```mermaid
flowchart TD
    A[Tratamento ETL concluído] --> B[Carregar registros e validações na Carga]
    B --> C{Registro possui erro bloqueante ou exige ação?}
    C -->|Não| D[Registro resolvido]
    C -->|Sim| E[Registro pendente]
    E --> F[Usuário expande o registro]
    F --> G[Consulta original, tratado e validações]
    G --> H[Edita um ou mais campos]
    H --> I[Envia correção ao backend]
    I --> J[Backend aplica correção em contexto de revisão]
    J --> K[Reexecuta todas as regras do registro e dependências]
    K --> L{Resultado da validação}
    L -->|Sem erros bloqueantes| M[Registro resolvido]
    L -->|Ainda há erro bloqueante| N[Registro permanece pendente]
    M --> O[Atualizar filtros e contadores]
    N --> O
    D --> P{Todos os registros elegíveis para exportação?}
    O --> P
    P -->|Não| E
    P -->|Sim| Q[Liberar exportação Gold]
```

## 4. Regra central de validação

**Toda correção deve disparar novamente todas as regras aplicáveis ao registro, e não somente a regra do campo editado.**

Exemplo: corrigir CEP pode afetar formato, UF, cidade, bairro, agrupamento geográfico e validações relacionadas. O backend deve reavaliar essas dependências de forma consistente.

Requisitos:

- O backend é a autoridade de validação; o Angular não reproduz regras cadastrais.
- A validação deve considerar o conjunto completo de valores efetivos do registro.
- Regras de lote, como duplicidade de identificador, também precisam ser reavaliadas quando uma correção puder alterar o resultado de outros registros.
- A resposta deve devolver o estado atualizado do registro, suas ocorrências e os valores efetivos.
- Se ainda existir erro bloqueante, o registro permanece pendente e a interface mostra as ocorrências atualizadas.
- Se não houver erro bloqueante, o registro passa a resolvido.
- Alertas não bloqueantes permanecem visíveis e auditáveis.

## 5. Estados e critérios

| Estado | Critério |
|---|---|
| Pendente | Existe erro bloqueante ou ação humana necessária ainda não resolvida. |
| Resolvido | Todas as regras bloqueantes aplicáveis foram reexecutadas e não há erro bloqueante. |
| Resolvido com alertas | Não há erro bloqueante, mas existem alertas não bloqueantes. Pode ser apresentado visualmente como resolvido, mantendo os alertas identificados. |

Os estados acima são estados operacionais da revisão. Não devem sobrescrever o status histórico da execução ETL nem apagar as validações originais.

## 6. Persistência, histórico e auditoria

A correção manual não deve alterar o arquivo bruto nem sobrescrever o snapshot automático original de `ClienteTratado`.

A implementação deve manter uma representação/versionamento dos valores efetivos revisados, vinculada ao registro, execução e usuário responsável. Cada alteração deve guardar, no mínimo:

- Valores anteriores e novos valores.
- Campos alterados.
- Usuário responsável e instante.
- Resultado da validação completa após a alteração.
- Versão das regras utilizadas.
- Relação com o registro e execução de origem.

A tela deve distinguir claramente:

1. Valor original do arquivo.
2. Valor produzido pelo ETL.
3. Valor efetivo após correção humana.

Não criar eventos de aprovação/rejeição para correções comuns. A auditoria deve registrar uma operação específica de correção manual/validação, sem fingir que a alteração foi feita pelo ETL.

## 7. Exportação

A exportação deve consumir a projeção Gold dos valores efetivos revisados, nunca montar o arquivo diretamente no Angular nem exportar o snapshot automático ignorando as correções.

A exportação será liberada quando:

- Todos os registros estiverem sem erros bloqueantes conforme a política Gold.
- Não houver correções pendentes ou inconsistências que tornem a projeção inelegível.
- A projeção Gold for gerada com sucesso para a execução e sua referência/hash forem preservados no artefato.

Alertas explicitamente não bloqueantes não impedem a exportação, mas devem continuar identificáveis no resultado.

A interface deve explicar por que a exportação está bloqueada, caso ainda existam registros não elegíveis.

## 8. Reaproveitamento identificado no backend atual

A análise da branch de referência encontrou componentes que devem ser avaliados e reaproveitados:

- `ResultadoValidacao`: evidências históricas das regras.
- `ClienteTratado`: snapshot automático original, que deve permanecer preservado.
- `AlteracaoAuditada`: alterações automáticas feitas pelo ETL.
- `EventoAuditoria`: base para rastrear operações.
- `PendenciaRevisao` e `DecisaoRevisao`: núcleo atual de proposta/aprovação/rejeição; não devem continuar obrigatórios no novo fluxo de correção direta.
- `project_gold()`: já constrói valores efetivos aplicando decisões aprovadas válidas e recalcula regras sobre o lote.
- `export_gold()`: já exporta a projeção Gold, conforme o contrato atual.

### Adequações necessárias

1. Definir uma camada persistida de valores revisados, sem alterar `ClienteTratado`.
2. Implementar serviço transacional de correção direta, com autorização por proprietário e validação completa.
3. Reavaliar regras dependentes e regras de lote afetadas.
4. Adaptar `project_gold()` para consumir a versão revisada, mantendo compatibilidade e referência reproduzível.
5. Adaptar a elegibilidade Gold: correções diretas validadas substituem a dependência de decisão aprovada para esse fluxo; erros bloqueantes continuam impedindo exportação.
6. Criar/ajustar endpoints para carregar registros paginados e enviar correções/validações.
7. Adaptar a tela Carga e remover a dependência operacional das telas/rotas separadas de revisão.
8. Manter compatibilidade histórica para execuções e decisões criadas pelo fluxo antigo.

**Importante:** a Gold e a exportação já existem no backend. O trabalho não é criá-las novamente, mas integrar a nova fonte de valores revisados e adequar os critérios de elegibilidade com versionamento de política.

## 9. Fora do escopo do novo fluxo

- Aprovação por terceiro.
- Rejeição de proposta como etapa obrigatória.
- Justificativa obrigatória para toda correção comum.
- Navegação para uma central de revisão separada.
- Etapas independentes de Execução, Correções e Decisões na operação diária.
- Alteração ou exclusão do arquivo bruto e do snapshot ETL original.
- Regras cadastrais implementadas no frontend.

A possibilidade de aceitar conscientemente um valor ainda inválido, ignorando um erro bloqueante, **não está aprovada neste rascunho**. Se for necessária no futuro, deverá ser uma exceção explícita, justificada, auditada e compatível com a política de publicação Gold — nunca uma forma de marcar erro como resolvido artificialmente.

## 10. Critérios de aceite

- [ ] A tela Carga é o único fluxo operacional de correção.
- [ ] Os registros são paginados e expansíveis individualmente.
- [ ] Cada registro mostra original, tratado, revisado e validações.
- [ ] O usuário consegue corrigir diretamente os campos suportados.
- [ ] O backend reexecuta todas as regras aplicáveis ao registro e dependências.
- [ ] Regras de lote afetadas são reavaliadas.
- [ ] Registro com erro bloqueante permanece pendente.
- [ ] Registro sem erros bloqueantes passa a resolvido.
- [ ] Alertas não bloqueantes permanecem visíveis sem bloquear indevidamente.
- [ ] A auditoria registra usuário, instante, antes/depois e resultado da validação.
- [ ] Snapshot automático e arquivo bruto permanecem imutáveis.
- [ ] Gold utiliza os valores efetivos revisados e mantém referência reproduzível.
- [ ] Exportação só é liberada quando a projeção Gold for elegível.
- [ ] Execuções antigas e decisões existentes continuam consultáveis.
- [ ] Testes cobrem correção válida, correção ainda inválida, dependências, duplicidades, concorrência, auditoria, isolamento entre usuários e exportação.

## 11. Ordem sugerida de implementação

1. **Contrato e domínio:** definir modelo/serviço de valores revisados e transação de correção.
2. **Validação:** reexecutar regras de registro e lote, retornando ocorrências atualizadas.
3. **Gold:** integrar valores revisados e revisar elegibilidade/versionamento.
4. **API:** expor leitura paginada e comando de correção/validação.
5. **Angular — Carga:** simplificar filtros, expansão, edição e estados.
6. **Desativação gradual:** retirar central e fila separadas do caminho principal, preservando compatibilidade histórica.
7. **Exportação e testes integrados:** validar bloqueios, liberação e conteúdo final dos arquivos.

---

**Decisão confirmada até aqui:** correção direta pelo responsável e reexecução de todas as regras aplicáveis ao registro.  
**Pendente de validação antes da implementação:** política exata de alertas não bloqueantes, revalidação de regras de lote, contrato da camada persistida de valores revisados e compatibilidade com a Gold/exportações.


## Andamento da implementação — Etapa 1

**Status: Etapa 1 validada localmente**

**Concluída e validada:** contrato inicial e persistência versionada de correções diretas.

- Criado o modelo `RevisaoRegistro`, ligado ao registro tratado, execução, usuário e evento de auditoria.
- Cada correção cria uma versão imutável com valores anteriores, valores efetivos, campos alterados, versão das regras e instante.
- Criada a operação de auditoria `correcao_manual`, sem usar os eventos antigos de aprovação/rejeição.
- Criado o serviço `registrar_correcao_direta()`, com transação, bloqueio do registro, autorização pelo proprietário e validação estrutural dos campos editáveis.
- O arquivo bruto e o snapshot `ClienteTratado` não são alterados.
- A nova versão fica em `aguardando_validacao`; esta etapa **não** marca registros como resolvidos e ainda não recalcula as regras cadastrais nem as duplicidades do lote.

**Validação local reportada:**

- `uv run python manage.py migrate`: migration `0009_revisao_direta_registro` aplicada com sucesso.
- `uv run pytest tests/test_direct_corrections.py -q`: **9 testes aprovados**.
- `uv run python manage.py check`: nenhum problema identificado.
- `uv run python manage.py makemigrations --check --dry-run`: nenhuma alteração de migration pendente.

Arquivos adicionados/alterados:
- `apps/etl/models.py`
- `apps/etl/services/direct_corrections.py`
- `apps/etl/migrations/0009_revisao_direta_registro.py`
- `tests/test_direct_corrections.py`

A próxima entrega deverá implementar a validação completa do registro e a reavaliação das regras de lote antes de permitir a transição para `pendente`, `resolvido` ou `resolvido_com_alertas`.

## Andamento da implementação — Etapa 2

**Implementada no código, aguardando validação local:** reavaliação completa do lote após uma correção direta.

- Criado o modelo `AvaliacaoRegistro` para armazenar resultados imutáveis de cada rodada de validação, por registro e por lote.
- Criado o serviço `revalidar_lote_correcao_direta()`, que exige usuário proprietário, execução concluída e uma revisão direta pertencente à execução.
- O serviço carrega os valores efetivos mais recentes de todos os registros e executa novamente `normalize_records()` sobre o lote inteiro.
- Duplicidades de identificador e e-mail são recalculadas para todos os registros afetados, não somente para aquele que recebeu a edição.
- Evidências postais existentes são reutilizadas sem novas chamadas externas; inconsistências de evidência permanecem explícitas.
- Regras históricas desconhecidas são preservadas e não são consideradas resolvidas automaticamente.
- Cada rodada recebe um identificador de lote e grava a situação de todos os registros: `pendente`, `resolvido` ou `resolvido_com_alertas`.
- O serviço não altera `RegistroBruto`, `ClienteTratado`, nem as validações originais do ETL.

Arquivos adicionados/alterados:
- `apps/etl/models.py`
- `apps/etl/migrations/0010_avaliacao_registro_revisao.py`
- `apps/etl/services/direct_validation.py`
- `tests/test_direct_corrections.py`

Testes novos adicionados para resolução, permanência de erros bloqueantes e duplicidade entre registros. A etapa ainda depende da execução local das migrações, testes e verificações estáticas antes de ser considerada validada.

## Andamento da implementação — Etapa 3

**Status: integração implementada no código, aguardando validação local.**

- A projeção `project_gold()` agora captura as revisões diretas e o último lote completo de avaliações da execução.
- A Gold exige que a última revisão direta de cada registro tenha uma avaliação correspondente. Correção ainda não validada ou avaliação desatualizada impede a geração da projeção.
- Os valores efetivos são compostos por campo: decisões legadas válidas são aplicadas primeiro; depois, os campos alterados pelo fluxo de correção direta são sobrepostos pelos valores efetivos registrados na avaliação correspondente.
- Decisões e propostas antigas permanecem no histórico e continuam complementando campos que não foram substituídos por correções diretas.
- A elegibilidade é recalculada sobre o conjunto composto, sem copiar cegamente a situação isolada da avaliação direta. Isso permite que uma decisão legada válida complemente um campo não alterado diretamente.
- O snapshot `ClienteTratado` e o arquivo bruto continuam imutáveis.
- A referência Gold passou para `gold.2` e agora identifica as revisões diretas e o lote de avaliação utilizado. O hash de revisões inclui as evidências e permite reproduzir recortes anteriores após novas correções.
- A exportação existente continua consumindo `project_gold()`; foram adicionados testes para verificar os valores revisados em CSV, XLSX e JSON.

**Testes adicionados, ainda não executados nesta implementação remota:**

- Correção direta validada refletida na Gold sem alterar o snapshot.
- Recusa de correção sem avaliação e de avaliação vinculada a revisão antiga.
- Reprodução de referência anterior após uma nova rodada de correção.
- Precedência por campo entre decisão legada e correção direta.
- Exportação dos valores revisados nos três formatos.

**Pendente:** executar localmente `tests/test_gold.py` e `tests/test_exports.py`, depois a regressão `tests/test_direct_corrections.py`, além de `uv run python manage.py check` e `uv run python manage.py makemigrations --check --dry-run`. A etapa só deve ser considerada validada após esses resultados.


## Andamento da implementação — Etapa 4.1

**Status: implementação enviada para validação local.**

- Criado o endpoint autenticado `GET /api/v1/execucoes/{id}/carga/registros/`.
- A consulta aceita `situacao=todos|pendente|resolvido` e paginação por `page`, com 25 registros por página.
- A resposta inclui contadores globais das três abas, independentemente do filtro selecionado.
- Cada registro apresenta dados originais, snapshot tratado, valores efetivos, estado, referências da revisão/avaliação e ocorrências.
- O estado considera a última revisão e a avaliação correspondente. Uma revisão sem avaliação correspondente permanece pendente.
- Na ausência de revisão direta, erros históricos do tratamento mantêm o registro pendente; alertas não bloqueantes não bloqueiam a visão de resolvidos.
- O endpoint restringe a execução ao proprietário e verifica o vínculo com a importação de origem.
- A rota antiga de resultados permanece intacta nesta entrega; a nova tela poderá migrar para o contrato novo sem quebra antecipada de consumidores.

**Testes adicionados:** `tests/test_api_carga_direta.py`, cobrindo listagem, paginação, filtros, erros originais, revisão ainda não avaliada e isolamento entre proprietários.

**Pendente:** executar localmente:

```powershell
uv run pytest tests/test_api_carga_direta.py tests/test_api_carga.py -n 4 -q
uv run python manage.py check
```

A Etapa 4.1 só será considerada validada após os resultados locais. Não foram executados testes neste ambiente remoto.
