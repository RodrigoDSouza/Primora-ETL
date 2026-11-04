# Arquitetura proposta — Primora ETL

> **Planejamento inicial preservado.** Este desenho antecede as entregas e não descreve a arquitetura implementada: revisão, Gold, dashboard e Compose com aplicação são propostas; o Compose atual executa apenas PostgreSQL. A direção vigente é a adoção incremental de DRF e Angular, ainda planejada, na [Etapa 4A](etapa-4a/README.md) e na [ADR-017](decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).

**Status: planejamento, sem implementação.**

## Componentes
- **Django**: página institucional pública, login, upload protegido, revisão e dashboard.
- **Camada ETL Python/pandas**: adaptadores de leitura CSV, XLS, XLSX e JSON; normalização por coluna; validação; enriquecimento por CEP; resultado auditável.
- **PostgreSQL local**: importações, linhas originais, clientes tratados, decisões e histórico de alterações.
- **Docker Compose**: aplicação e PostgreSQL para desenvolvimento local. Render/Supabase somente em etapa futura.
- **Visualização**: HTML/Bootstrap e Chart.js, sem requisito de infraestrutura analítica extra.

## Fluxo lógico
Upload autenticado → validação segura → original armazenado → extração tabular padronizada → Bronze (dados brutos) → Silver (dados tratados, sinalizações e sugestões) → aprovação/rejeição das divergências → Gold (views/consultas agregadas) → dashboard/exportação.

Landing/Bronze/Silver/Gold são **camadas lógicas inspiradas em arquitetura Medallion**, não uma afirmação de que o projeto possui data lake ou data warehouse completo.

## Modelo conceitual (a detalhar)
- ArquivoImportado: nome original, hash, formato, tamanho, autor, data, status e caminho privado.
- ExecucaoETL: arquivo, datas, métricas, status, versão das regras e erros técnicos.
- RegistroBruto: execução, número da linha e valores recebidos.
- ClienteTratado: atributos normalizados, vínculos com registro original e estado de qualidade.
- AlteracaoAuditada: registro/campo, valor anterior/proposto/aplicado, regra, fonte, decisão e timestamps.
- PendenciaRevisao: divergência, sugestão, responsável e decisão fundamentada.

## Diretrizes
- Não misturar leitura de arquivos, regras pandas e HTTP Django.
- Testar serviços de CEP com mocks, timeouts, cache e fallback controlado.
- Garantir isolamento por usuário e rastreabilidade por execução.
- Priorizar simplicidade, integração contínua e demonstração ao vivo.
- Evitar TensorFlow, Spark e data warehouse dimensional sem requisito que os justifique.
