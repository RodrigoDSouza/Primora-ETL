# Contrato do fluxo ETL no frontend — Primora

> Fonte de verdade para a experiência Angular. A implementação deve preservar a separação entre Extração, Validação e Carga e não reintroduzir o fluxo operacional legado de propostas e decisões.

## Objetivo

Manter um único fluxo compreensível de três etapas: **Extração → Validação → Carga**. Cada etapa tem uma responsabilidade própria. Não criar telas intermediárias redundantes nem misturar pré-validação com tratamento ETL ou revisão humana.

## Etapa 1 — Extração

**Responsabilidade:** selecionar e preparar o arquivo para envio.

A interface deve permitir selecionar ou arrastar CSV, XLS, XLSX ou JSON; informar nome da importação; escolher delimitador CSV e aba da planilha; conferir prévia local opcional; e enviar o arquivo ao backend.

A prévia local é apenas uma leitura no navegador. Não representa validação oficial, não transforma dados e não cria alertas de negócio. Não manter rota/tela autônoma de prévia local.

## Etapa 2 — Validação

**Responsabilidade:** apresentar a pré-validação oficial e os registros de origem antes da confirmação da importação bruta.

A interface deve manter resumo compacto, tabela com filtros **Todos** e **Alertas**, expansão de registro, alertas fornecidos pelo backend e ação para voltar ou continuar para Carga.

Regras: exibir somente registros originais/pré-tratados; não mostrar valores transformados pelo ETL; não mostrar fila, aprovação/rejeição ou decisões de revisão humana; não confundir alertas de pré-validação com pendências da Carga; não iniciar o tratamento ETL na Validação.

Para importação temporária, preservar arquivo e credencial até login/vinculação. Confirmação da importação bruta e início do tratamento pertencem à transição para Carga, após autenticação.

## Etapa 3 — Carga

**Responsabilidade:** acompanhar registros tratados, permitir correções versionadas e revalidar dados para determinar sua situação operacional.

A Carga é **uma única página Angular**, com componentes internos. Não criar páginas independentes para detalhe ou correção de registro.

### Organização da página

- Identificação do arquivo e da execução.
- Indicadores globais: total, pendentes e resolvidos.
- Filtros **Todos**, **Pendentes** e **Resolvidos**.
- Lista paginada de registros.
- Expansão interna para consultar valores e ocorrências.
- Edição direta dos campos permitidos.
- Histórico de correções e resultado da última revalidação.

Indicadores e situação vêm do backend. O Angular não calcula situação operacional, não reproduz regras cadastrais e não calcula totais globais a partir da página atual.

### Contrato da API

Endpoints autenticados:

- `GET /api/v1/execucoes/{id}/` — identificação da execução;
- `GET /api/v1/execucoes/{id}/carga/registros/?situacao=todos&page=1` — listagem paginada e contadores;
- `GET /api/v1/execucoes/{id}/carga/registros/{cliente_id}/` — detalhe e histórico;
- `POST /api/v1/execucoes/{id}/carga/registros/{cliente_id}/correcoes/` — correção versionada;
- `POST /api/v1/execucoes/{id}/carga/revalidar/` — revalidação do lote.

Valores aceitos para `situacao`: `todos`, `pendente` e `resolvido`.

### Valores e estados

A interface distingue **Original** (arquivo bruto), **Tratado** (resultado automático do ETL) e **Efetivo** (valor vigente após correções humanas).

Uma correção cria nova revisão. Salvar não significa resolver. A situação exibida vem do backend após revalidação.

- **Pendente:** existe erro bloqueante ou ação humana necessária ainda não resolvida.
- **Resolvido:** regras bloqueantes aplicáveis foram reexecutadas e não há erro bloqueante.
- **Resolvido com alertas:** não há erro bloqueante, mas permanecem alertas não bloqueantes; a situação operacional é resolvida e os alertas continuam visíveis.

Toda correção preserva o snapshot automático original e mantém histórico de valores, campos alterados, usuário, instante e resultado da validação.

### Revisão direta — sem fila de aprovação

O responsável pela importação corrige os registros diretamente na Carga. Não haverá segundo aprovador para correções comuns.

A central separada de Revisão humana, a fila de propostas e o fluxo de aprovação/rejeição deixam de integrar o fluxo operacional principal. A auditoria permanece e registra operações específicas de correção e revalidação.

### Exportação

A exportação consome a projeção Gold dos valores efetivos revisados. Não deve ser montada no Angular nem ignorar correções. A elegibilidade é determinada pelo backend.

- A Carga consulta `GET /api/v1/execucoes/{id}/gold/` para apresentar a elegibilidade e obter o hash da projeção atual.
- O botão **Baixar CSV tratado** só fica disponível quando `indicadores.nao_elegiveis = 0`.
- O download usa `POST /api/v1/execucoes/{id}/exportacoes/` com `formato=csv`, `somente_elegiveis=false` e o hash Gold consultado.
- O backend recalcula a projeção, confere o hash e bloqueia a exportação com HTTP 409 se houver qualquer registro não elegível. O Angular nunca é a única barreira.
- O CSV contém todos os registros e valores efetivos, preservando a ordem de origem e a proteção contra fórmulas de planilha já implementada no serviço de exportação.
- A exportação bem-sucedida gera recibo e evento `exportacao_gerada` na Auditoria.

## Arquitetura Angular

A nova feature deve ser organizada em `features/carga/`:

- `carga.ts`, `carga.html`, `carga.scss`: página e estado;
- `models/carga.models.ts`: contratos tipados;
- `services/carga.service.ts`: comunicação HTTP;
- `components/registro-detalhe/`: valores, ocorrências e histórico;
- `components/correcao-registro/`: edição e ações de correção/revalidação.

Componentes internos não possuem rotas próprias. A rota de acompanhamento renderiza a página Carga.

Serviços antigos podem permanecer durante a migração se necessários para iniciar, localizar ou reprocessar execuções. Não excluir modelos, serviços ou endpoints sem auditoria de dependências e testes.

## Navegação e autenticação

- O usuário percorre Extração → Validação → Carga.
- Carga e suas operações exigem autenticação.
- Importações temporárias são vinculadas à conta antes de entrar na Carga.
- A navegação permite retomar execução sem duplicar processamento.
- Detalhe e correção permanecem dentro da página Carga.

## Critérios de aceite

- [ ] Extração concentra seleção, configuração e prévia local.
- [ ] Validação mostra registros originais e filtros Todos/Alertas.
- [ ] Alertas de pré-validação são fornecidos pelo backend.
- [ ] Validação não mostra dados tratados nem revisão operacional.
- [ ] Carga é uma única página com componentes internos.
- [ ] Carga utiliza os endpoints da Carga Direta.
- [ ] Indicadores globais vêm dos contadores do backend.
- [ ] Filtros Todos/Pendentes/Resolvidos são executados no backend.
- [ ] Paginação utiliza metadados da API.
- [ ] Detalhe distingue original, tratado e efetivo.
- [ ] Correções são versionadas e não sobrescrevem o snapshot automático.
- [ ] Revalidação é explícita e a situação muda conforme resposta do backend.
- [ ] Histórico e auditoria permanecem disponíveis.
- [ ] Não existe fila de aprovação/rejeição no fluxo operacional principal.
- [ ] Importações temporárias e autenticadas funcionam sem perda ou duplicação.
- [ ] Testes de serviços, componentes, rotas e integração refletem as três responsabilidades.
- [ ] Pull request permanece em Draft até revisão explícita.

## Regra de mudança

Não alterar a divisão de responsabilidades, o significado dos filtros ou a ordem das etapas sem aprovação explícita. Manter este contrato atualizado quando uma decisão funcional for aprovada.

### Correção individual de ocorrências

- Cada ocorrência bloqueante é expandida individualmente dentro do registro.
- A correção direta aceita somente os campos editáveis definidos pelo backend: `id_cliente`, `razao_social`, `cnpj`, `telefone`, `email`, `bairro_informado`, `cep`, `cidade`, `uf`, `data_cadastro` e `vendedor_responsavel`.
- O frontend registra uma revisão versionada por correção e solicita a revalidação do lote usando o identificador da revisão.
- A situação exibida é determinada pela avaliação do backend. Ocorrências de alerta não impedem que o registro seja considerado resolvido; erros bloqueantes mantêm o registro pendente.
- Se a gravação da revisão ocorrer, mas a revalidação falhar, a interface preserva o identificador da revisão e permite tentar novamente sem criar uma nova correção.

### Tratamento de CNPJ e alertas opcionais

- Ter 14 posições não torna um CNPJ matematicamente válido: os dois dígitos verificadores também são conferidos.
- O código `CNPJ_VERIFICADOR_INVALIDO` indica que a estrutura foi preservada, mas os dígitos finais não correspondem à base. Desde as regras `2.0.2`, essa condição é um alerta não bloqueante: o sistema não inventa nem corrige esses dígitos automaticamente; a correção pode vir de uma fonte cadastral confiável.
- A amostra didática de 47 registros é fictícia e possui CNPJs com verificadores inválidos conforme o histórico documentado. Isso não é evidência de falha do algoritmo e não deve ser contornado enfraquecendo a regra.
- Alertas não bloqueantes também podem ser expandidos. Quando o campo pertence à lista editável da API, o usuário pode complementar ou corrigir o valor voluntariamente; deixar o alerta sem alteração não impede que o registro seja resolvido.
- Após qualquer correção, a situação e os contadores são recalculados pela revalidação do backend. Se o registro sair do filtro atual (por exemplo, de Pendentes para Resolvidos), ele deixa de permanecer expandido na lista.


### Obrigatoriedade e consolidação de ocorrências — regras 2.0.3

- CNPJ é obrigatório na Carga. `CNPJ_AUSENTE` é erro bloqueante; o registro não pode ser resolvido enquanto o campo estiver vazio.
- A correção direta rejeita valores `null`, vazios ou compostos somente por espaços. A interface impede o envio vazio e apresenta a orientação ao usuário.
- Para CNPJ acima de 14 posições, a validação apresenta uma única causa principal (`CNPJ_EXCEDE_LIMITE`), sem duplicar a mesma falha com `CNPJ_ESTRUTURA_INVALIDA`. O bruto permanece intacto e nenhum caractere é truncado.
- Ocorrências históricas equivalentes de estrutura/limite do CNPJ não devem reaparecer como caixas duplicadas quando a revalidação atual já representa a mesma causa. O histórico de revisões permanece preservado.
- A versão local das regras é `2.0.3`; versões anteriores suportadas continuam legíveis para preservar execuções históricas.
