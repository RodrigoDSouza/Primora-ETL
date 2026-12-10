# Primora ETL — Análise e regras de validação

> **Análise histórica — 29/10/2026.** As regras candidatas e pontos em aberto abaixo registram a proposta inicial. O [contrato de importação](contrato-importacao-arquivos.md) e os registros de implementação distinguem o comportamento entregue dos requisitos pendentes. A evolução arquitetural planejada para DRF e Angular está na [Etapa 4A](etapa-4a/README.md) e na [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017), sem redefinir estas regras ETL.
Versão 1.0 — 29/10/2026 | Status: proposta para revisão da dupla

## Objetivo
Importar dados de clientes a partir de CSV, XLS, XLSX e JSON; preservar o original; limpar e enriquecer os dados com pandas e fontes de CEP; registrar alterações e decisões humanas; apresentar resultados no Django.

## Base de referência
O desafio fornece `clientes_distribuidora_vetor.csv`, com 47 registros fictícios e 11 colunas: `id_cliente`, `razao_social`, `cnpj`, `telefone`, `email`, `bairro_informado`, `cep`, `cidade`, `uf`, `data_cadastro`, `vendedor_responsavel`. As estatísticas exploratórias discutidas em equipe devem ser reproduzidas em testes antes de serem utilizadas como critérios de aceitação. CNPJs são fictícios; CEPs válidos da amostra foram descritos como reais no enunciado.

## Princípios
1. Preservar o arquivo original e a representação bruta por linha.
2. Aplicar automaticamente somente transformações determinísticas e sem ambiguidade.
3. Registrar para cada campo modificado: antes, depois, regra, fonte, execução, momento e status.
4. Enviar contradições, ausências não recuperáveis e inferências incertas para revisão.
5. Não descartar silenciosamente registros nem inventar dados.
6. Manter processamento local nesta etapa; Render e Supabase ficam para implantação posterior.

## Matriz inicial das 11 colunas
| Campo | Regra automática candidata | Quando sinalizar |
|---|---|---|
| id_cliente | Manter texto e identificar duplicidade | Ausente, formato inesperado ou duplicado |
| razao_social | Retirar espaços externos e sequências redundantes | Ausente ou alteração semântica |
| cnpj | Remover máscara e converter letras para maiúsculas; preservar 14 caracteres alfanuméricos como texto | 12 primeiras posições A-Z/0-9 e 2 verificadores numéricos; validar DV oficial; não consultar existência da empresa |
| telefone | Retirar máscara e interpretar DDD e +55 quando inequívoco | Número incompleto, DDD suspeito ou ambiguidade |
| email | Retirar espaços externos e validar estrutura | Sintaxe inválida; repetição é alerta, não duplicidade comprovada |
| bairro_informado | Normalizar espaços, caixa, acentos e equivalências previamente aprovadas | Bairro vazio, grafia desconhecida ou conflito com referência do CEP |
| cep | Remover espaços, pontos e hífens; manter oito dígitos como string | Vazio, 00000000, caracteres indevidos, CEP inexistente ou incongruente |
| cidade | Padronizar grafia e comparar com API | Divergência de município |
| uf | Maiúsculas e duas letras | UF inválida ou conflitante |
| data_cadastro | Interpretar por formatos explícitos e guardar como DATE | Data impossível ou formato ambíguo |
| vendedor_responsavel | Tirar espaços; equivalências somente por cadastro conhecido | Nome desconhecido/ausente |

## Política CEP → bairro — ADR-004
- Fonte preferencial: ViaCEP; BrasilAPI como contingência. Testes usam respostas simuladas e não dependem de internet.
- Consultar apenas CEP de oito dígitos não zerado e limitar chamadas com cache, timeout e tratamento de falhas.
- Se bairro estiver vazio, a API retornar bairro específico e cidade/UF compatíveis: preencher automaticamente e auditar.
- Se bairro informado e bairro retornado forem equivalentes segundo regra explícita: padronizar e auditar.
- Se forem divergentes: preservar valor informado, apresentar sugestão e aguardar aprovação/rejeição.
- Se a API não retornar bairro, houver CEP genérico, indisponibilidade ou contradição geográfica: não inferir nem sobrescrever.
- Resposta da API é evidência, não garantia absoluta de verdade cadastral. Guardar fonte e data da consulta.

## Regra analítica de bairro — ADR-010
Preservar a forma geográfica detalhada (`Guará I`, `Guará II`, `Taguatinga Sul`, `Norte (Águas Claras)` etc.) em `bairro_padronizado` e derivar `bairro_agrupamento` (`Guará`, `Taguatinga`, `Águas Claras`) para os gráficos. Não apagar subdivisões nem deduzir uma subdivisão ausente. Conflitos com CEP são revisados; retornos genéricos da API não justificam perda do detalhe. [Decisão e testes](adr-010-hierarquia-bairros-dashboard.md).

## Padrões brasileiros
- CEP: persistir como texto com 8 dígitos; exibir `00000-000`.
- Data: persistir como DATE; exibir e exportar `DD/MM/AAAA`.
- Auditoria: horário apresentado em `America/Sao_Paulo`, armazenando instante com fuso.
- CNPJ e telefone: persistir como texto para preservar zeros e sinais relevantes.

## Exemplos de testes, não fatos já verificados pela API
| Entrada | Expectativa |
|---|---|
| `71.926-750` | Normalizar para `71926750`; consultar existência depois |
| `71 926 750` | Normalizar para `71926750` |
| `00000-000` | Sinalizar CEP não utilizável |
| CEP válido + bairro vazio + API com bairro e município/UF coerentes | Completar e auditar |
| CEP válido + bairro divergente | Criar pendência de revisão |
| `31/02/2024` | Sinalizar data impossível |
| `08-01-2022` | Interpretar como 08/01/2022 se esse padrão de entrada estiver declarado |
| CNPJ com pontuação | Remover máscara, depois validar dígitos |
| Falha ou timeout da API | Registrar falha, continuar o lote sem atribuir bairro |

## Segurança
Página institucional pública; login obrigatório para upload, ETL, revisão, consultas e exportação. Validar extensão e conteúdo (não confiar apenas no nome), limitar tamanho e volume, armazenar originais em local privado e impedir execução. CSRF, autorização por objeto, credenciais em variáveis de ambiente, privilégios mínimos, logs sem segredos, atenção a CSV formula injection na exportação.

## Auditoria / revisão
Distinguir: corrigido automaticamente; pendente de revisão; inválido ou não verificável. Registrar usuário e justificativa para aprovação/rejeição. A rejeição não altera o bruto. Planejar idempotência em reprocessamentos.

## Pontos em aberto
Revisão e aprovação final do dicionário de bairros; política para datas ambíguas; confirmação de formatos JSON aceitos; limites de upload; retenção dos originais; testes com consulta real antes da entrega; critérios da rubrica do professor, se disponíveis.
