# Contrato do fluxo ETL no frontend — Primora

> Documento de referência funcional. Mudanças nas responsabilidades das etapas exigem validação explícita do responsável pelo produto.

## Objetivo

Manter um único fluxo compreensível de três etapas: **Extração → Validação → Carga**. Não criar telas intermediárias redundantes nem misturar pré-validação com tratamento ETL ou revisão humana.

## Etapa 1 — Extração

**Responsabilidade:** selecionar e preparar o arquivo para envio.

A interface deve permitir:
- selecionar ou arrastar CSV, XLS, XLSX ou JSON;
- informar nome da importação;
- escolher delimitador CSV e aba da planilha, quando aplicável;
- conferir uma prévia local opcional dentro da própria experiência de Extração;
- enviar o arquivo para o backend.

A prévia local é apenas uma leitura no navegador. Ela não representa validação oficial, não transforma dados e não cria alertas de negócio.

Não manter uma rota/tela autônoma de prévia local como etapa do fluxo.

## Etapa 2 — Validação

**Responsabilidade:** apresentar o resultado da pré-validação oficial do arquivo e os registros de origem antes da confirmação da importação bruta.

A interface de referência é a primeira imagem de validação aprovada pelo usuário: resumo compacto no topo e tabela compacta de registros, com filtros **Todos** e **Alertas**.

Elementos esperados:
1. Card principal com a quantidade de registros identificados.
2. Card de estrutura com a quantidade de colunas reconhecidas (referência atual: 11/11).
3. Card com a quantidade de alertas estruturais/individuais.
4. Abas **Todos** e **Alertas** na área da tabela.
5. Registros sem alertas identificados com estado verde.
6. Registros com alertas exibidos na aba Alertas.
7. Alertas em pequenos quadros discretos, com borda vermelha; não criar cards gigantes por campo.
8. Expansão de uma linha para consultar detalhes daquele registro.
9. Ação para voltar e corrigir a seleção/arquivo ou continuar para Carga.

Regras:
- Exibir registros originais/pré-tratados apenas como prévia; não afirmar que passaram pelo ETL.
- Não exibir valores transformados pelo ETL, alterações automáticas pós-tratamento ou resumo da execução de tratamento.
- Não exibir fila, aprovação/rejeição ou decisões de revisão humana.
- Um alerta de validação não é uma pendência de revisão humana.
- A validação não pode iniciar o tratamento ETL.
- A confirmação da importação bruta e o início do tratamento pertencem à transição para a etapa Carga, após autenticação quando a importação for temporária.

### Contrato de dados e lacuna conhecida

O backend atualmente disponibiliza pré-validação estrutural (formato/integridade, seleção de aba, cabeçalhos/colunas obrigatórias e total de linhas) e prévia de registros originais.

Endpoints temporários existentes:
- `POST /api/v1/importacoes/upload-temporario/`
- `POST /api/v1/importacoes/{id}/prevalidar-temporaria/`
- `GET /api/v1/importacoes/{id}/previa-temporaria/`
- `POST /api/v1/importacoes/{id}/vincular-temporaria/`

Endpoints autenticados existentes incluem upload, detalhe, prévia, pré-validação e confirmação de importação.

**Lacuna conhecida:** a prévia atual não fornece, por registro, classificação de alertas individuais como CEP inválido, e-mail inválido etc. Não inventar esses alertas no frontend nem executar o tratamento ETL antecipadamente. Antes de afirmar que a aba Alertas está completa, definir/implementar um contrato backend específico de validações de pré-carga, sem mutar os dados originais nem gerar resultados tratados.

## Etapa 3 — Carga

**Responsabilidade:** confirmar a persistência dos dados brutos, executar/retomar o tratamento ETL e apresentar seus resultados.

A tela atual de Processing é a referência funcional e visual desta etapa e deve ser preservada, com:
- resumo do tratamento;
- registros efetivamente tratados;
- valores originais versus tratados;
- transformações/alterações automáticas;
- alertas do processamento;
- abas **Todos os registros** e **Revisão humana**;
- propostas, aprovações/rejeições, justificativas e evidências de auditoria.

A revisão humana pertence exclusivamente à Carga, depois do tratamento. Decisões de revisão não devem ser confundidas com alertas da pré-validação.

## Navegação e autenticação

- O usuário percorre as etapas na ordem Extração → Validação → Carga.
- Não manter uma tela intermediária independente de prévia local.
- Não manter a antiga tela de detalhe como etapa adicional com responsabilidades misturadas.
- Reutilizar serviços/endpoints existentes sempre que possível; não duplicar lógica de backend.
- Para importação temporária, preservar o arquivo e sua credencial temporária até o login/vinculação à conta; depois confirmar os dados brutos e iniciar o tratamento.
- Para importação autenticada, respeitar os mesmos limites entre validação e carga.
- A navegação deve permitir retomar uma importação/execução existente sem duplicar processamento.

## Critérios de aceite

- [ ] Extração concentra seleção, configuração e prévia local; não exige uma tela separada.
- [ ] Validação mostra registros originais e os filtros Todos/Alertas em tabela compacta.
- [ ] Os alertas da validação são fornecidos pelo backend; não são simulados pelo frontend.
- [ ] Validação não mostra dados tratados nem revisão humana.
- [ ] Carga mostra dados tratados e revisão humana.
- [ ] Confirmação dos registros brutos e início do ETL acontecem na transição para Carga.
- [ ] Não há rotas/telas intermediárias redundantes no fluxo principal.
- [ ] Importações temporárias e autenticadas funcionam sem perda de arquivo ou duplicação de execução.
- [ ] Testes de componentes, rotas e integração refletem as três responsabilidades.
- [ ] Pull request permanece aberto e em Draft até revisão explícita do usuário.

## Regra de mudança

Não alterar a divisão de responsabilidades, o significado das abas ou a ordem das etapas sem discutir e obter aprovação explícita do usuário. Este documento é a fonte da verdade para futuras conversas e implementações do fluxo ETL frontend.
