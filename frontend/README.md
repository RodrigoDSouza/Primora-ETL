# Primora ETL — Frontend Angular

Interface do **Primora ETL**, desenvolvida com **Angular 22**, TypeScript, Bootstrap 5 e RxJS. Este frontend oferece o fluxo **Extração → Validação → Carga** e consome a API REST do backend Django.

> Este diretório é parte do repositório [Primora ETL](../README.md). O PostgreSQL e o backend Django devem estar em execução para utilizar os recursos integrados.

## Pré-requisitos

- Node.js e npm compatíveis com Angular 22.
- Backend Django disponível em `http://127.0.0.1:8000`.
- PostgreSQL iniciado conforme as instruções da [raiz do projeto](../README.md#executar-localmente).

## Iniciar em desenvolvimento

No terminal, a partir da raiz do repositório:

```powershell
cd frontend
npm ci
npm start
```

A aplicação estará disponível em **http://localhost:4200/**.

O arquivo `proxy.conf.json` encaminha as requisições `/api` e `/conta` para o Django local em `http://127.0.0.1:8000`. Assim, a interface não acessa o PostgreSQL diretamente.

## Funcionalidades e organização

| Diretório | Responsabilidade |
| --- | --- |
| `src/app/features/home/` | Página inicial |
| `src/app/features/imports/` | Upload, pré-validação e visualização da importação |
| `src/app/features/carga/` | Registros tratados, correções, revalidação e exportação |
| `src/app/features/audit/` | Consulta de auditoria |
| `src/app/features/auth/` | Login |
| `src/app/core/services/` | Clientes HTTP e estado de aplicação |
| `src/app/core/guards/` | Proteção de rotas autenticadas |
| `src/app/app.routes.ts` | Navegação da aplicação |

A página de Carga usa `features/carga/services/carga.service.ts` para acessar endpoints como:

- `GET /api/v1/execucoes/{id}/carga/registros/` — listagem e situação dos registros.
- `POST /api/v1/execucoes/{id}/carga/revalidar/` — revalidação.
- `GET /api/v1/execucoes/{id}/gold/` — indicadores e hash da projeção Gold.
- `POST /api/v1/execucoes/{id}/exportacoes/` — exportação autorizada.

## Autenticação

A API usa **sessão Django** com **Django REST Framework SessionAuthentication**. O frontend configura `HttpClient` e o cabeçalho `X-CSRFToken` em `src/app/app.config.ts`; o serviço `core/services/auth.service.ts` gerencia login e estado de sessão.

## Compilação e testes

```powershell
npm run build
npm test
```

O projeto utiliza o executor de testes do Angular, com Vitest nas dependências. Estes comandos são os pontos de verificação; o README não substitui a execução e os resultados dos testes em um ambiente configurado.

## Referências técnicas

- [README principal](../README.md)
- [Contrato do fluxo Extração → Validação → Carga](../docs/contrato-fluxo-etl-frontend.md)
- [Documentação da API](../docs/etapa-4b-api-rest.md)
