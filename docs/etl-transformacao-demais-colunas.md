# ETL — Validações das demais nove colunas

**Primora ETL | Planejamento v1.0 | 29/10/2026**  
**Status:** documentação técnica; funcionalidades e testes ainda não implementados.

## Princípio: aceitar bases futuras, não apenas a amostra
O CSV do professor (47 linhas, 11 colunas) é um conjunto de referência, não um limite do produto. O sistema receberá CSV, XLS, XLSX e JSON de novas importações com validação de esquema, tipos e regras versionadas. Preservar originais e reportar colunas desconhecidas/ausentes sem falhas silenciosas. Não fixar nomes de clientes, vendedores, cidade ou UF na lógica. Nenhum dado novo será aceito sem verificação das regras de qualidade.

## Matriz por coluna

| Coluna | Normalização segura | Verificação e revisão |
|---|---|---|
| `id_cliente` | Preservar texto, aparar espaços exteriores | Verificar ausências e duplicação dentro de cada arquivo; não exigir `CLI0001` universalmente |
| `razao_social` | Aparar espaços e repetições de espaço | Nome vazio/suspeito gera alerta; não alterar palavras ou siglas por palpite |
| `cnpj` | Remover máscara permitida (`.`, `/`, `-`, espaços externos) e converter a maiúsculas | Validar alfanumérico nas 12 primeiras posições, 2 dígitos verificadores numéricos; aplicar algoritmo oficial, sem inventar caracteres; CNPJ fictício da amostra não equivale a empresa real |
| `telefone` | Normalizar DDI +55, DDD e máscara quando interpretação for inequívoca | Alertar DDD/tamanho inválido; não inventar nono dígito nem substituir número |
| `email` | Aparar espaços exteriores; comparar domínio ignorando caixa quando apropriado | Sintaxe e domínio IDN/Unicode com critério explícito; duplicidade é alerta, não exclusão |
| `cidade` | Corrigir espaços e grafia via dicionário confiável | Checar município/UF no IBGE e coerência com CEP; não fixar Brasília para todas as futuras bases |
| `uf` | Aparar, maiúsculas e converter nome completo via referência oficial | Validar sigla do IBGE e confronto com município/CEP |
| `data_cadastro` | Interpretar formatos conhecidos explicitamente e persistir `DATE` | Exibir `DD/MM/AAAA`; datas inválidas/ambíguas exigem sinalização |
| `vendedor_responsavel` | Aparar espaços e equivalências aprovadas | Não limitar a cinco nomes da amostra; novo vendedor não é automaticamente inválido, mas pode exigir cadastro/revisão |

## ADR-011 — CNPJ alfanumérico
A partir de julho de 2026, CNPJs numéricos e alfanuméricos coexistem. Os identificadores têm **14 posições**: as **12 primeiras** admitem letras A-Z e números 0-9, e as **duas finais** são verificadores **numéricos**. O algoritmo dos dígitos verificadores considera a regra oficial da Receita Federal e também deve operar com CNPJ legado. Não aplicar regex exclusivamente numérica, `int()` ou `astype(int)`.

**Modelo:** `cnpj VARCHAR(14)` (ou string Django `max_length=14`, nullable conforme política do ETL). Guardar valor original na camada bruta e valor normalizado no tratado; versionar regra de validação.

**Validade matemática não é situação cadastral.** Como CNPJs do desafio são fictícios, nunca corrigir os dígitos para fazê-los passar e não classificar a empresa como inexistente com base apenas no cálculo.

Fontes oficiais:
- Receita Federal: https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico
- Emissão do primeiro CNPJ alfanumérico em 31/07/2026: https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/julho/receita-federal-gera-o-primeiro-cnpj-em-formato-alfanumerico

## Casos de teste candidatos

| Código | Teste | Expectativa |
|---|---|---|
| ID-01 | Identificadores com letras, hífens e zeros | Preservação como texto; regras por arquivo |
| ID-02 | Mesmo ID em duas linhas do mesmo arquivo | Alerta de duplicidade |
| RAZ-01 | Espaços extras em razão social | Normalizar sem apagar conteúdo |
| CNPJ-01 | CNPJ numérico com máscara | Remover máscara; validar pelo algoritmo |
| CNPJ-02 | CNPJ alfanumérico, 12 caracteres A-Z/0-9 + 2 DV | Aceitar estrutura; validar DV oficial |
| CNPJ-03 | Letra minúscula em posição permitida | Maiúscula e auditoria |
| CNPJ-04 | Letra nas últimas duas posições | Estrutura inválida |
| CNPJ-05 | Número de caracteres diferente de 14 | Não preencher zeros nem truncar |
| CNPJ-06 | Dígito verificador incompatível | Alertar, preservar valor |
| TEL-01 | Telefone brasileiro com +55 ou máscara | Normalização conservadora |
| TEL-02 | Telefone de 8 dígitos com DDD | Não inventar nono dígito |
| EMAIL-01 | Domínio acentuado/IDN | Validar sem retirar acentos arbitrariamente |
| EMAIL-02 | E-mail repetido em cadastros distintos | Não excluir clientes |
| GEO-01 | Município/UF em outra parte do Brasil | Validar, sem impor Brasília/DF |
| GEO-02 | UF desconhecida | Sinalizar |
| DATA-01 | ISO, DD/MM/AAAA, DD-MM-AAAA e mês abreviado | Interpretar por regras explícitas |
| DATA-02 | Data impossível ou ambígua | Pendente, sem inferência oculta |
| VEND-01 | Vendedor novo não visto na amostra | Preservar, com validação de referência |
| IMP-01 | CSV/XLS/XLSX/JSON representando mesmas linhas | Saída tratada equivalente |
| IMP-02 | Colunas extras/ausentes | Validar contrato e relatar sem descarte silencioso |

## Regras de atualização futura
As regras e dicionários terão identificação de versão; a auditoria registrará a versão executada. Novos padrões devem ser introduzidos com testes de regressão em bases antigas e novas. A regra de CNPJ será implementada conforme material técnico oficial, sem dependência de bibliotecas que só aceitem dígitos.

Para CEP e bairro, ver [transformação geográfica](etl-transformacao-cep-bairro.md) e [ADR-010](adr-010-hierarquia-bairros-dashboard.md).

## Pontos a discutir
Formato do JSON aceito; política de colunas opcionais/obrigatórias; datas ambíguas; cadastro de vendedores; anonimização de arquivos reais; limite de upload; política de CNPJ inválido na contagem de empresas únicas.
