# Registro de decisões técnicas (ADR)
Atualização: 29/10/2026. Sujeito a revisão conjunta.

| ADR | Decisão | Razão |
|---|---|---|
| 001 | Página inicial pública; operações autenticadas | Apresentação aberta sem expor arquivos e cadastros |
| 002 | Normalizações seguras automáticas; ambiguidades para revisão | Qualidade sem substituir suposições por fatos |
| 003 | Desenvolvimento local em Django + pandas + PostgreSQL/Docker; Render + Supabase depois | Reduz riscos e custos no período de entrega |
| 004 | Preencher bairro vazio a partir de CEP válido via ViaCEP e BrasilAPI alternativa, quando fonte tiver bairro específico e cidade/UF consistentes; conflitos revisados | Enriquecimento justificado e auditável |
| 005 | Suporte planejado a CSV, XLS, XLSX e JSON | Requisitos do grupo e entrada tabular uniforme |
| 006 | Datas exibidas em DD/MM/AAAA; PostgreSQL DATE; horários de auditoria em America/Sao_Paulo | Convenção brasileira sem degradar tipos |
| 007 | Separação lógica Landing/Bronze/Silver/Gold; sem DW/Data Lake completos | Didática e rastreabilidade sem excesso de infraestrutura |
| 008 | Conservar originais e auditoria por campo; nenhuma exclusão silenciosa | Permitir explicação e revisão do tratamento |

| 010 | Preservar bairro detalhado (Guará I/II, Taguatinga Norte/Sul etc.) e derivar bairro_agrupamento para indicadores consolidados; sem colunas obrigatórias de RA/setor | Evitar fragmentação nos gráficos sem perder precisão; ver [ADR-010](adr-010-hierarquia-bairros-dashboard.md) |

| 011 | Preparar ETL para bases futuras, com CNPJ numérico e alfanumérico de 14 caracteres e validação oficial dos dígitos verificadores | Evita acoplamento ao CSV inicial e atende à evolução do CNPJ; [regras detalhadas](etl-transformacao-demais-colunas.md) |

| 012 | Contrato inicial: quatro formatos, onze colunas de entrada em qualquer ordem, valores vazios permitidos com alertas, colunas extras preservadas no bruto, ausência de colunas bloqueia execução, JSON array de objetos e Excel uma aba selecionada | Evita rejeitar registros por inconsistências de dados, preservando controle sobre o formato do arquivo; [contrato](contrato-importacao-arquivos.md) |

## Escolhas de bibliotecas
- pandas: limpeza e integração tabular.
- openpyxl: XLSX; xlrd: XLS legado; csv e json da biblioteca padrão conforme leitura/validação necessária.
- Django ORM: persistência e auditoria; Django auth: segurança.
- pytest/pytest-django: cobertura de transformações, acessos e consultas externas simuladas.
- Bootstrap + Chart.js: apresentação HTML sem adotar stack frontend pesada.

## Questões ainda abertas
Dicionário de nomes de bairro e vendedores, contratos de JSON, tamanho máximo de upload, política de aprovação em lote, armazenamento local de originais, e rubrica de avaliação.
