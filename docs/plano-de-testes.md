# Plano inicial de testes — Primora ETL

> **Atualização 16/11/2026:** o núcleo de revisão e seus testes de persistência,
> concorrência, rollback e preservação estão descritos na
> [Etapa 5A.1](etapa-5a1-revisao-humana.md). A
> [Etapa 5A.2](etapa-5a2-api-revisao.md) registra a API REST de revisão e seus testes.
> A [Etapa 5B](etapa-5b-gold.md) acrescenta testes de elegibilidade, referência
> reproduzível, indicadores e preservação da projeção Gold. Interface de revisão,
> APIs Gold/exportação continuam pendentes. A
> [Etapa 5C](etapa-5c-exportacao-gold.md) acrescenta testes reais de CSV/XLSX/JSON,
> recibo, hashes, limites e falhas de exportação. A matriz abaixo permanece histórica.

> **Plano inicial preservado.** “Não implementado” refere-se ao momento desta proposta; a [auditoria detalhada](auditoria-detalhada.md) registra a evolução da suíte existente. “API” nos cenários T06–T08 significa consulta postal externa. Os testes da futura API REST e do Angular seguem a [Etapa 4A](etapa-4a/README.md) e a [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017); este plano não comprova sua implementação.
Não implementado. Cenários planejados para desenvolvimento e demonstração.

| ID | Área | Cenário | Resultado esperado |
|---|---|---|---|
| T01 | Upload | CSV separado por ; e UTF-8 | Importação com colunas identificadas |
| T02 | Upload | XLS, XLSX e JSON válidos | Estrutura tabular compatível |
| T03 | Upload | Extensão falsa, conteúdo inválido, arquivo enorme | Rejeição segura e erro compreensível |
| T04 | CEP | Ponto, hífen e espaços | Normalização em oito dígitos preservando original |
| T05 | CEP | Vazio, zerado, tamanho errado | Sinalização, sem preenchimento inventado |
| T06 | API | Bairro vazio e retorno específico com DF/Brasília | Sugestão/auto-preenchimento auditado conforme ADR-004 |
| T07 | API | Bairro informado conflitante | Pendência sem sobrescrita do original |
| T08 | API | Timeout, indisponibilidade, CEP não encontrado | Processamento resiliente e erro rastreável |
| T09 | Datas | ISO, DD/MM/AAAA, DD-MM-AAAA, nomes de meses | Data interna correta e exibição brasileira |
| T10 | Datas | Data impossível ou ambígua | Sinalização sem interpretação arbitrária |
| T11 | CNPJ | Com e sem máscara; verificador inconsistente | Texto normalizado e alerta correto |
| T12 | E-mail/telefone | Formatos variados e duplicidade de email | Padronização, sem excluir clientes por email repetido |
| T13 | Auditoria | Correção automática | Antes/depois/regra/fonte/execução registrados |
| T14 | Revisão | Aprovar ou rejeitar sugestão | Histórico e usuário persistidos |
| T15 | Segurança | Usuário não autenticado tenta upload/exportação | Acesso negado |
| T16 | Segurança | Usuário tenta acessar arquivo de outro usuário | Autorização aplicada |
| T17 | Exportação | CSV, XLSX e JSON | Colunas corretas, tipos coerentes, mitigação de fórmula em planilha |
| T18 | Idempotência | Reprocessar o mesmo arquivo | Sem duplicação inadvertida de clientes ou auditoria |
| T19 | Dashboard | Contagens, pendências e alterações | Indicadores coerentes com o banco |

### Complemento do contrato de importação

Ver [contrato de arquivos](contrato-importacao-arquivos.md) para IMP-01 a IMP-17: CNPJ alfanumérico, abas Excel, JSON, colunas adicionais/ausentes, preservação de zeros, arquivos perigosos e reimportação. **Inconsistência de CNPJ, CEP ou data não deve impedir o ETL de outras colunas e linhas.**

Testes de API serão executados com mocks; testes reais de integração serão separados e opcionais. Nenhuma execução desses testes é reivindicada por este documento.
