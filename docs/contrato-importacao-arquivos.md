# Contrato de importação de arquivos — Primora ETL

**Versão:** 1.0 | **Data:** 29/10/2026 | **Estado:** especificação aprovada como padrão inicial de planejamento; sem implementação.

## Objetivo

Importar cadastros atuais e futuros em CSV, XLS, XLSX e JSON para um mesmo esquema lógico de 11 colunas, preservando o original, realizando pré-validação, limpeza com pandas, auditoria e carga PostgreSQL. O dataset de 47 clientes fictícios é apenas uma amostra de referência, **não um limite** de registros ou localidades.

## 1. Esquema canônico de entrada

| Coluna | Tipo de leitura | Obrigatória no arquivo? | Pode estar vazia em uma linha? | Uso |
|---|---|---|---|---|
| id_cliente | texto | Sim | Sim, com alerta de identificação | Identificar cadastro dentro do lote |
| razao_social | texto | Sim | Sim, com alerta de qualidade | Nome do cliente |
| cnpj | texto | Sim | Sim, com alerta | Identificador numérico ou alfanumérico |
| telefone | texto | Sim | Sim | Contato |
| email | texto | Sim | Sim | Contato |
| bairro_informado | texto | Sim | Sim | Normalização, CEP e agrupamento |
| cep | texto | Sim | Sim | Consulta postal |
| cidade | texto | Sim | Sim | Município / IBGE |
| uf | texto | Sim | Sim | Unidade federativa / IBGE |
| data_cadastro | texto | Sim | Sim, com alerta | Data brasileira |
| vendedor_responsavel | texto | Sim | Sim | Responsável pelo cadastro |

**Política inicial:** para o escopo do desafio, o esquema de arquivo deve conter os **11 cabeçalhos** (em qualquer ordem); campos em branco **não invalidam o arquivo**, mas produzem alertas por linha. Cabeçalhos adicionais são preservados nos dados brutos e informados na pré-validação; não são incluídos automaticamente em tabelas tratadas. Cabeçalhos faltantes impedem iniciar o ETL até o usuário reenviar um arquivo compatível. No futuro, perfis versionados de mapeamento de colunas poderão flexibilizar esse contrato.

**Cabeçalhos:** remover somente espaços externos e BOM do cabeçalho; comparar sem diferenciar maiúsculas/minúsculas e por convenção explícita. Nome repetido depois da normalização = erro de esquema. Não tentar deduzir nome de coluna com IA/fuzzy matching silenciosamente.

## 2. Contrato por formato

| Formato | Estratégia de leitura | Condições |
|---|---|---|
| CSV `.csv` | pandas `read_csv`; `dtype=str` ou equivalente que preserve texto, codificação e valores nulos | UTF-8 e `;` como padrões da amostra; detectar/permitir escolha explícita de delimitador (p.ex. `,`), rejeitar codificação inválida com mensagem; não transformar identificadores em números |
| Excel antigo `.xls` | pandas + `xlrd` | Apenas planilhas tabulares; selecionar a aba quando houver várias |
| Excel `.xlsx` | pandas + `openpyxl` | Ler valores, sem executar macros nem confiar em fórmulas; se célula tiver fórmula sem valor calculado confiável, sinalizar |
| JSON `.json` | `json` da biblioteca padrão para validar, pandas para tabularizar | **Contrato inicial:** array na raiz de objetos homogêneos (campos das 11 colunas); não aceitar listas de listas, JSON Lines ou estruturas aninhadas sem versão explícita |

**Exemplo ilustrativo JSON:**

```json
[
  {
    "id_cliente": "CLI0001",
    "razao_social": "Empresa Exemplo",
    "cnpj": "00.000.000/0001-00",
    "telefone": "(61) 3000-0000",
    "email": "contato@exemplo.com.br",
    "bairro_informado": "Águas Claras",
    "cep": "71926-750",
    "cidade": "Brasília",
    "uf": "DF",
    "data_cadastro": "2023-06-21",
    "vendedor_responsavel": "Responsável Exemplo"
  }
]
```

Valores acima não foram validados contra serviços externos nem representam empresa existente.

## 3. Pré-validação antes do ETL

1. Verificar sessão autenticada e autorização de upload.
2. Limitar tamanho e quantidade de arquivos, definidos em configuração (proposta inicial: **10 MiB por arquivo**, a validar em teste real de desempenho).
3. Comparar extensão permitida **e estrutura de conteúdo**; recusar `.exe`, arquivos disfarçados, ZIP malformado e formatos não suportados; tratar ZIP interno de XLSX com cuidado contra expansão excessiva.
4. Armazenar o **arquivo original privado**, com caminho interno não controlado pelo nome enviado e hash SHA-256.
5. Identificar formato, abas/estrutura, linha de cabeçalho, quantidade de linhas, campos extras, colunas faltantes, cabeçalhos repetidos e linhas vazias.
6. Exibir prévia limitada e resumo de validação; dados pessoais devem aparecer somente a usuários autorizados.
7. Solicitar confirmação para executar ETL; falha de esquema interrompe antes da carga, com explicação.

**Escolha inicial para Excel:** se houver várias abas, usuário escolhe **uma aba**; não mesclar abas automaticamente. Para CSV, delimitador padrão `;`, com reconhecimento/seleção explícita de `,` caso necessário. JSON inicial somente array de objetos.

## 4. Erros estruturais x inconsistências de dados

| Classe | Exemplo | Ação |
|---|---|---|
| Falha de arquivo | Arquivo corrompido, falso XLSX, conteúdo não tabular, limite excedido | Rejeitar upload |
| Falha de esquema | Coluna `cep` ausente, cabeçalho duplicado, JSON sem objetos | Bloquear início do ETL, informar colunas |
| Falha de linha/campo | CNPJ com DV incorreto, CEP vazio, telefone inválido, data impossível | **Manter a linha**, registrar alerta e processar os outros campos |
| Divergência semântica | `Taguatinga Sul` vs CEP que aponta `Taguatinga Norte` | Criar pendência, não mudar silenciosamente |
| Falha de fonte externa | Timeout ViaCEP, BrasilAPI ou IBGE | Continuar com dados locais; registrar `nao_verificado`, não `inexistente` |
| Erro técnico interno | Falha de banco ou exceção não recuperável | Marcar execução falha, evitar resultados parciais incoerentes |

## 5. CNPJ legado e alfanumérico — ADR-011

- Guardar como texto `VARCHAR(14)` no tratado; não converter para inteiro.
- Remover máscara permitida, manter zeros e converter letras para maiúsculas.
- **12 posições iniciais:** letras A-Z ou dígitos 0-9. **2 posições finais:** dígitos verificadores numéricos.
- Calcular DV segundo regra da Receita Federal para CNPJ alfanumérico, compatível com o legado numérico.
- Distinguir `estrutura_invalida`, `verificador_invalido` e `matematicamente_valido`. Validade matemática não prova existência nem situação cadastral.
- CNPJ com DV inválido **não bloqueia** o arquivo nem é corrigido por adivinhação.
- Não afirmar resultados de validação da amostra sem teste reproduzível e conferência dos 47 valores.

Referência: https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico

## 6. Regras de qualidade por coluna

Ver [regras das nove colunas](etl-transformacao-demais-colunas.md), [CEP/bairro](etl-transformacao-cep-bairro.md) e [agrupamento geográfico](adr-010-hierarquia-bairros-dashboard.md).

- Correções determinísticas automáticas com auditoria antes/depois/regra/fonte.
- Divergências externas e ambiguidades para aprovação/rejeição.
- Bairro detalhado preserva Norte/Sul/I/II; agrupamento consolida Águas Claras, Taguatinga, Guará, Vicente Pires, etc.
- Não restringir cidade/UF a Brasília/DF em arquivos futuros.
- Datas persistem em `DATE` e são exibidas `DD/MM/AAAA`; hora de auditoria apresentada em `America/Sao_Paulo`.
- CNPJ, CEP, telefone, `id_cliente` sempre tratados como **texto** para não perder zeros ou letras.

## 7. Auditoria, idempotência e dashboard

- Rastrear `arquivo`, `execucao`, `linha`, `campo`, `original`, `normalizado`, `status`, `regra/versao`, `fonte`, `usuario_decisor` e timestamps.
- Reimportação do mesmo arquivo é outra execução rastreada; a visão principal deve filtrar execução ou usar política explícita de consolidação. Não somar execuções como se fossem novos clientes.
- Indicador de **cadastros** é contagem de linhas tratadas. **Empresas únicas** precisa definição confiável de identidade e não deve ser automaticamente equiparado a CNPJ matematicamente válido.
- Indicadores de qualidade: linhas lidas, tratadas, alertas por campo, correções, pendências, CEP não encontrado, API indisponível, CNPJ válido/invalidado matematicamente e formatos importados.

## 8. Testes de aceite do contrato

| Código | Cenário | Esperado |
|---|---|---|
| IMP-01 | CSV `;` com 11 cabeçalhos em qualquer ordem | Pré-validação aprovada e leitura como texto |
| IMP-02 | CSV `,` configurado explicitamente | Importação coerente |
| IMP-03 | XLS e XLSX com uma aba | Importar sem perder zeros ou letras em IDs/CNPJ/CEP |
| IMP-04 | XLSX com múltiplas abas | Solicitar seleção de aba |
| IMP-05 | JSON array de objetos, colunas equivalentes | Mesmo resultado lógico do CSV |
| IMP-06 | JSON inválido ou estrutura não tabular | Rejeitar com motivo |
| IMP-07 | Coluna obrigatória ausente | Bloquear ETL, listar faltantes |
| IMP-08 | Coluna extra | Preservar no bruto e informar |
| IMP-09 | Cabeçalho duplicado | Bloquear até correção |
| IMP-10 | Coluna em ordem diferente | Aceitar |
| IMP-11 | CNPJ numérico com DV inválido | Manter linha e registrar alerta |
| IMP-12 | CNPJ alfanumérico com DV correto | Validar matematicamente |
| IMP-13 | CNPJ alfanumérico com letra nos 2 DVs | Sinalizar estrutura inválida, sem parar lote |
| IMP-14 | Arquivo perigoso, corrompido ou excedendo limite | Rejeitar antes de executar ETL |
| IMP-15 | Falha ViaCEP/BrasilAPI | Manter linha e identificar consulta indisponível |
| IMP-16 | Reprocessar arquivo | Histórico por execução, sem inflar indicadores |
| IMP-17 | Arquivo somente cabeçalho / nenhuma linha | Informar vazio e não criar clientes fictícios |

**Status de testes:** planejados, ainda não implementados nem executados.

## 9. Decisões intencionalmente adiadas
- Perfis de mapeamento para cabeçalhos alternativos, JSON aninhado, múltiplas abas e importações de outras estruturas.
- Hospedagem Render/Supabase.
- Valor definitivo de limite de upload após teste de memória/desempenho.
- Política de retenção/eliminação dos originais e volume máximo histórico.
- Catálogo definitivo de equivalências de bairros e vendedores.
