# Arquitetura — Importação temporária anônima

**Status:** aprovada para implementação incremental  
**Branch:** `feat/importacao-temporaria-anonima`  
**Escopo:** Extração e Validação públicas; Carga autenticada.

## Decisão

O Primora permitirá receber, pré-validar e tratar uma importação antes do login. O acesso anônimo será concedido por uma credencial temporária de alta entropia, nunca pelo UUID público do arquivo. A credencial será vinculada à sessão de trabalho no navegador e terá validade limitada.

O login será exigido somente na transição para Carga. Nesse momento, o servidor vinculará a importação temporária ao usuário autenticado, de forma atômica e idempotente. A partir da vinculação, todas as operações de revisão, decisão, persistência e auditoria humana exigirão a sessão autenticada e a propriedade do recurso.

## Regras de segurança obrigatórias

1. Gerar segredo aleatório criptograficamente seguro (mínimo de 256 bits) por importação; armazenar somente hash/HMAC do segredo no banco.
2. O UUID da importação identifica o recurso, mas não autoriza acesso. Toda rota anônima exige o segredo temporário e valida o estado e a expiração.
3. Nunca colocar o segredo em URL, query string, logs, mensagens de erro, telemetria ou eventos de auditoria. Transportá-lo somente em cabeçalho dedicado, sob HTTPS e com proteção contra CSRF/origem conforme a política da aplicação.
4. Aplicar limitação de taxa e limites de tamanho/linhas já existentes; definir prazo de expiração e rotina de limpeza do arquivo privado e de dados temporários abandonados.
5. A vinculação deve bloquear a linha no banco, verificar segredo, expiração e estado, atribuir o usuário e invalidar o segredo na mesma transação. Repetir a operação pelo mesmo usuário deve ser idempotente; outro usuário deve receber recusa.
6. Não permitir revisão, decisão, exportação ou acesso a histórico/auditoria global sem autenticação.
7. Não representar a atividade anônima como ação de um usuário. A auditoria deve distinguir origem anônima/sistema e registrar a vinculação posterior como evento separado, atribuído ao usuário que efetivamente entrou.
8. Não remover os filtros por proprietário existentes. A autorização temporária deve ser explícita, restrita ao recurso e separada da autorização autenticada.
9. Respostas públicas não devem revelar se um UUID existe quando a credencial estiver ausente/inválida; evitar enumeração e diferenças de resposta.
10. Segredos não podem ser recuperados em texto claro após a emissão. Se perdidos, o fluxo deve exigir recomeçar ou uma recuperação autenticada segura.

## Modelo de domínio recomendado

A implementação deve preferir uma entidade explícita de acesso temporário (por exemplo, `AcessoImportacaoTemporario`) vinculada em relação 1:1 à importação, em vez de transformar o UUID da importação em token ou espalhar permissões anônimas por todas as rotas.

Campos mínimos a avaliar:
- importação vinculada;
- hash do segredo;
- criado_em e expira_em;
- consumido_em/revogado_em;
- usuário que realizou a vinculação e vinculado_em;
- estado de ciclo de vida.

A entidade não deve armazenar o segredo original. A migração deve preservar os arquivos e importações existentes, que continuam pertencendo aos seus usuários.

## Auditoria

A trilha precisa manter a distinção entre:
- recebimento/pré-validação/tratamento sob credencial temporária, sem inventar identidade humana;
- evento de vinculação da importação ao usuário autenticado;
- decisões e revisões posteriores, sempre atribuídas ao usuário autenticado real.

Os eventos devem continuar ligados ao arquivo e às execuções. Não registrar tokens, dados cadastrais completos nem conteúdo bruto em metadados.

## Etapas de entrega

### Etapa 1 — Fundação segura (primeira implementação)
- Criar modelo de acesso temporário, migração e serviço de emissão/validação/consumo do segredo.
- Criar testes unitários para geração, hash, expiração, revogação, replay, concorrência e tentativa de vinculação por outro usuário.
- Não abrir ainda endpoints anônimos de upload/processamento até a autorização temporária estar integrada às consultas e serviços de domínio.

**Aceite:** segredo de alta entropia, armazenado somente como hash; expiração e consumo transacional; importações antigas inalteradas; testes de segurança passando.

### Etapa 2 — Pipeline anônimo
- Adaptar upload, pré-validação, leitura de prévia e tratamento para aceitar contexto temporário explicitamente.
- Isolar os querysets/serviços por proprietário autenticado ou credencial temporária validada.
- Introduzir origem de auditoria anônima sem atribuição fictícia.
- Cobrir todas as rotas por testes de acesso cruzado, enumeração, CSRF, rate limit e expiração.

**Aceite:** Extração e Validação funcionam sem login; nenhum endpoint permite acesso usando apenas o UUID.

### Etapa 3 — Vinculação à conta e Carga
- Exigir login ao entrar na Carga.
- Vincular a importação ao usuário autenticado em transação, invalidando a credencial temporária.
- Registrar evento de auditoria da vinculação.
- Preservar a mesma importação e execução; não duplicar upload, registros brutos ou tratamento.
- Liberar revisão e decisões somente após a vinculação.

**Aceite:** o dono passa a ser o usuário autenticado; outro usuário não consegue reivindicar o recurso; reenvios não duplicam dados nem eventos.

### Etapa 4 — Fluxo de navegação Angular
- Incorporar a prévia local à tela de Extração e retirar a rota/tela intermediária.
- Direcionar a resposta do upload para uma única tela de Validação.
- Remover a confirmação intermediária redundante, preservando confirmação explícita somente quando for necessária para a transição de negócio.
- Proteger a entrada em Carga e retomar a importação após login sem repetir o upload.

### Etapa 5 — Apresentação dos resultados
- Manter uma listagem única com abas Todos e Alertas alinhadas à direita.
- Renderizar registros em linhas compactas, com expansão para valores originais/tratados.
- Alertas aparecem somente na aba Alertas e como indicadores compactos com borda de alerta associados à linha.
- Exibir contagem total apenas no resumo principal.

### Etapa 6 — Regressão e integração
- Executar testes Django e Angular/Vitest, verificações de tipos, lint/build e testes de fluxo.
- Validar migrações, acesso cruzado, expiração, replay, CSRF, auditoria e recuperação pós-login.
- Não aumentar o orçamento do bundle apenas para ocultar warnings; investigar dependências e divisão de chunks.

## Limites desta primeira entrega

A primeira entrega implementa somente a fundação do acesso temporário e seus testes. Não deve alterar permissões globais, tornar o upload público ou remover `authGuard` antes da Etapa 2/3. A implementação de cada etapa deve ser revisada antes da seguinte.

## Commits

Usar Conventional Commits em português, com escopo claro, por exemplo:
- `feat(etl): adiciona credencial temporária para importação`
- `test(etl): cobre expiração e reivindicação de importações`
- `feat(api): permite validação com acesso temporário`
- `feat(auth): vincula importação temporária à conta`
