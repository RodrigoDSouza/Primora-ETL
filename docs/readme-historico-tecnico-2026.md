# Primora ETL

**Projeto integrador — Python, Django, pandas e qualidade de dados**  
**Apresentação no IFB:** 01/12/2026 · **Etapa atual:** exportação versionada Gold (Etapa 5C)

**Marco de entrega anteriormente registrado:** 15/11/2026 · **Implementação existente:** ETL, auditoria detalhada e consultas REST

Aplicação Django com página pública, autenticação nativa e importação privada de
cadastros em **CSV, XLS, XLSX e JSON**. O usuário recebe a pré-validação das 11
colunas, confirma a importação e consulta uma prévia. O arquivo original, seu hash
SHA-256 e os registros brutos são preservados no disco privado e no PostgreSQL.
Após importar, é possível tratar as 11 colunas com pandas, consultar alertas por
campo, comparar bruto/tratado e inspecionar alterações com regra e versão.
A Etapa 3D registra eventos das operações, distinguindo o solicitante autenticado
das transformações automáticas e permitindo consulta somente leitura no Admin.
O **Histórico de Auditoria** também oferece consulta autenticada na aplicação,
com filtros, resumo de execução e detalhes dos registros inseridos e normalizados.

A validação de CNPJ é matemática, numérica e alfanumérica; não verifica existência
nem situação cadastral. A Etapa 3A acrescenta ViaCEP e BrasilAPI CEP V2, desabilitados
por padrão e habilitados explicitamente pelo comando administrativo. O tratamento
local e as telas continuam funcionando sem internet. A
[Etapa 5A.1](docs/etapa-5a1-revisao-humana.md) acrescenta pendências persistidas e
decisões humanas auditadas por serviço Python, preservando os snapshots.
A [Etapa 5A.2](docs/etapa-5a2-api-revisao.md) expõe listagem/detalhe de pendências,
propostas e decisões em REST, com sessão Django, propriedade e CSRF.
A [Etapa 5B](docs/etapa-5b-gold.md) projeta os valores efetivos por execução,
revalida a qualidade, identifica linhas elegíveis e preserva um recorte
reproduzível de revisão. A [Etapa 5C](docs/etapa-5c-exportacao-gold.md) gera CSV,
XLSX e JSON a partir desse recorte, com seleção explícita e recibo auditado.
Interface de revisão, IBGE, APIs Gold/exportação, dashboard completo e hospedagem
permanecem para etapas futuras.

O [Relatório de Qualidade de Dados](docs/relatorio-qualidade.md) oferece agregados
por coluna e execução sobre o snapshot tratado persistido, por serviço Python e
comando Django somente leitura. Não recalcula regras nem aplica revisões humanas;
não substitui a elegibilidade Gold.

A direção adotada é evoluir para **monólito modular Django + Django REST
Framework (DRF), API `/api/v1/` e Angular**, conforme a
[ADR-017](docs/decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
Na [Etapa 4B](docs/etapa-4b-api-rest.md), DRF acrescenta health público e consultas
paginadas de importações e execuções em `/api/v1/`, com sessão Django e escopo
por proprietário. A Etapa 5A.2 acrescenta os comandos de revisão; a integração
Angular é desenvolvida separadamente. O Django
permanece na raiz, e os templates atuais continuam disponíveis. O plano principal
está na [Etapa 4A](docs/etapa-4a/README.md); autenticação Google, IA como
funcionalidade e deploy permanecem sem implementação comprovada no repositório.

## Início rápido — Como instalar e executar no Windows

Use PowerShell, Git, [VS Code para Windows](https://code.visualstudio.com/docs/setup/windows)
e [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
com containers Linux e Docker Compose v2. A primeira preparação exige internet
para baixar Python, dependências
e a imagem PostgreSQL; a execução do tratamento usa regras locais.

### 1. Clonar o repositório e abrir no VS Code

O repositório é privado: sua conta GitHub precisa ter permissão de acesso. Use a
autenticação do Git/GitHub já configurada, sem inserir tokens na URL do clone.

```powershell
git clone https://github.com/RodrigoDSouza/Primora-ETL.git
cd Primora-ETL
git switch dev-rodrigo
git branch --show-current
code .
```

O desenvolvimento desta etapa ocorre em `dev-rodrigo`. Se o comando `code` não
estiver disponível, abra o VS Code e escolha **Arquivo → Abrir Pasta**, selecionando
`Primora-ETL`. Execute os próximos comandos no terminal dessa pasta.

### 2. Instalar uv e preparar o ambiente Python

Instale o [uv](https://docs.astral.sh/uv/getting-started/installation/) pelo Windows
Package Manager, caso ainda não esteja instalado:

```powershell
winget install --id astral-sh.uv --exact
```

Reabra o terminal e confira a instalação antes de preparar o ambiente:

```powershell
uv --version
uv sync --locked
```

O uv baixa o Python 3.12 indicado em `.python-version`, se necessário, e cria
`.venv` com as versões de `uv.lock`. Não é necessário ativar o ambiente virtual
para usar `uv run`.

### 3. Preparar o `.env` sem substituir uma configuração existente

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
code .env
```

Os valores do exemplo são fictícios. Na primeira configuração, gere uma chave
Django e uma senha PostgreSQL locais:

```powershell
uv run python -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64)); print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(32))"
```

Copie as duas linhas geradas para os campos correspondentes no `.env`, preservando
as demais variáveis. Se o arquivo já tiver chave e senha configuradas, mantenha
esses valores. `.env` e uploads estão ignorados no Git.

Para HTTP exclusivamente local, mantenha `DJANGO_DEBUG=True`.
`POSTGRES_HOST=127.0.0.1` e `POSTGRES_PORT=5432` conectam o Django local ao
container. Se a porta estiver ocupada, altere **somente** `POSTGRES_PORT` no `.env`,
por exemplo para `55432`: Compose e Django usam a mesma variável. O banco é
exposto apenas em localhost.

### 4. Iniciar PostgreSQL, aplicar migrations e executar Django

Abra o **Docker Desktop**, aguarde o mecanismo ficar pronto e confira que está
usando containers Linux. Depois execute:

```powershell
docker compose version
docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Crie o superusuário na primeira instalação. Depois, use-o no Admin para cadastrar
usuários comuns; não há cadastro público nesta etapa.

- Página inicial: [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
- Login: [http://127.0.0.1:8000/conta/entrar/](http://127.0.0.1:8000/conta/entrar/).
- Admin: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).

Se o Windows reservar a porta `8000`, inicie com
`uv run python manage.py runserver 127.0.0.1:18080` e acesse
`http://127.0.0.1:18080/`, acrescentando `/conta/entrar/` ou `/admin/` quando necessário.

### 5. Executar os testes

Com o PostgreSQL iniciado e o `.env` configurado, abra outro terminal na pasta do
projeto e execute:

```powershell
uv run pytest
```

O pytest-django cria um banco de testes separado. Veja os requisitos de permissão,
as verificações adicionais e os registros de execução em [Testes e verificações](#testes-e-verificações).

### 6. Parar e reiniciar sem excluir os dados

No terminal do Django, pressione **Ctrl+C**. Para parar somente o banco:

```powershell
docker compose stop db
```

Para retomar, abra o Docker Desktop, execute
`docker compose up -d --wait db` e inicie novamente o Django com o comando da
etapa 4. Repita `migrate` quando houver novas migrations; não é necessário recriar
o superusuário a cada início.

O volume nomeado `postgres_data` conserva o banco. Alterar `POSTGRES_PASSWORD`
no `.env` após a inicialização não altera a senha de um banco existente.
Guarde o `.env` local junto à configuração privada; o uso normal não exige
excluir ou reinicializar o volume.

### Alternativa quando uv não estiver no PATH

Primeiro reabra o terminal após instalar uv. Em checkouts que já possuam a
instalação local `.tools/uv.exe`, esse executável também pode executar
`.\.tools\uv.exe sync --locked`. Essa pasta é ignorada pelo Git e não acompanha
um clone novo; nesse caso, siga a instalação da etapa 2.

Se `.venv` já tiver sido preparada, os comandos Django e pytest podem usar
diretamente seu Python, sem depender de uv no PATH:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:18080
.\.venv\Scripts\python.exe -m pytest
```

Esses comandos usam as dependências já instaladas; a preparação inicial continua
sendo feita por `uv sync --locked`.

## Utilizar a importação

1. Entre com seu usuário e abra **Importar arquivo**.
2. Selecione CSV, XLS, XLSX ou JSON. Para CSV, selecione `;` (padrão) ou `,`.
3. Envie. Se a planilha tiver várias abas, escolha uma e confira sua estrutura.
4. Confira linhas, colunas e mensagens. Erros estruturais impedem a confirmação.
5. Clique em **Confirmar importação** para persistir os registros brutos.
6. Veja até 20 registros na prévia ou baixe o original pelo link protegido.
7. Abra **Tratar dados / Consultar tratamento** e clique em **Iniciar tratamento**.
8. Confira indicadores, comparação por campo, alertas e alterações auditadas.
   A consulta tem 25 registros por página e histórico selecionável por execução.

Para experimentar, use [data/samples/clientes_exemplo.csv](data/samples/clientes_exemplo.csv),
com dois registros sintéticos. Ele não é a amostra original do desafio.

Cabeçalhos obrigatórios, em qualquer ordem:

```text
id_cliente;razao_social;cnpj;telefone;email;bairro_informado;cep;cidade;uf;data_cadastro;vendedor_responsavel
```

Campos vazios, colunas extras, espaços e CNPJ alfanumérico são preservados. Em Excel/JSON,
`id_cliente`, `cnpj`, `telefone` e `cep` precisam ser texto ou nulos; identificadores
numéricos são recusados para evitar perda silenciosa de zeros. Consulte o
[contrato de importação](docs/contrato-importacao-arquivos.md) para fórmulas, datas,
codificação e limites. Use dados sintéticos nas demonstrações.

Uploads usam nomes aleatórios em `data/private_uploads/` (ou `PRIVATE_UPLOAD_ROOT`),
sem URL pública. Detalhe, confirmação, seleção de aba e download filtram o proprietário.
Administradores autorizados inspecionam metadados, execuções, brutos, tratados e auditoria pelo Admin,
sem editá-los ou excluí-los. As comparações usam escape HTML e o download é um anexo binário.

## Consultas REST — Etapa 4B

Com o Django iniciado, `GET /api/v1/health/` retorna `{"status":"ok"}` sem consultar
o banco. Após o login nativo, a mesma sessão autoriza:

- `GET /api/v1/importacoes/` e `GET /api/v1/importacoes/{uuid}/`.
- `GET /api/v1/execucoes/` e `GET /api/v1/execucoes/{uuid}/`.

As listas têm 25 itens fixos por página (`?page=2`). Sessão ausente resulta em
403; UUID inválido, inexistente ou alheio resulta em 404. A permissão global de
auditoria não amplia estas consultas. Caminhos privados, originais e cadastros
completos não são serializados. Contratos JSON, autoria histórica, CSRF,
exemplos e resultados de validação estão no [registro da API](docs/etapa-4b-api-rest.md).

## Tratamento e reprocessamento

As regras locais preservam zeros nos IDs, corrigem espaços e grafias de referências
conhecidas, validam CNPJ/telefone/e-mail/CEP/UF e interpretam datas por formatos
explícitos. E-mails incluem domínios internacionalizados, sem DNS. Em datas
`DD/MM/AAAA` e `DD-MM-AAAA`, a ordem é sempre brasileira; ano com dois dígitos e
formatos desconhecidos são sinalizados, sem inversão automática de dia/mês.
Desde as regras `2.0.1`, mês textual inglês ou português também pode vir no início,
com vírgula e ano de quatro dígitos: `Aug 18, 2022`, `Dec 24, 2023` e
`jul 21, 2022`. Abreviações e nomes completos usam vocabulário local explícito,
sem inferência nem dependência do idioma do Windows. Consulte a
[homologação da correção de datas](docs/correcao-datas-etapa-2.md).

O bairro detalhado preserva Norte/Sul e Guará I/II; o agrupamento comercial é
derivado de um dicionário versionado com contexto do DF. Fora da referência, o
texto é preservado sem atribuir uma localidade por palpite. Vendedores novos são
permitidos; não há equivalências de nomes pessoais aprovadas nesta versão.

Uma inconsistência de dados gera alerta ou erro de qualidade, mantendo a linha.
Datas impossíveis e valores que não cabem no tipo tratado (por exemplo CNPJ com
mais de 14 caracteres) ficam nulos no tratado, com alerta e auditoria; o bruto
continua integral. Não há correção inventada de dígitos verificadores ou de telefone.

Cada tratamento é um snapshot separado, ligado à importação bruta original.
**Reprocessar** cria uma nova execução com resultados e auditoria próprios; os
anteriores continuam consultáveis. Reenviar a mesma solicitação não duplica a carga.
Os indicadores sempre pertencem à execução selecionada, sem somar versões.
Falha técnica desfaz todo o lote tratado e registra a execução falha. O processo
é síncrono: a página recebe o resultado ao terminar, sem progresso em tempo real.

Para uso administrativo no terminal local, copie o UUID do arquivo pela URL:

```powershell
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO
# Nova rodada intencional, preservando a anterior:
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --reprocessar
```

Esse comando local usa o proprietário registrado da importação para a autorização
existente e imprime somente identificador, status, versão e indicadores. Como o
terminal não autentica um operador Django, os novos eventos têm origem `sistema`
e iniciador humano desconhecido. As telas web exigem login do proprietário e usam
`request.user` como iniciador. Regras e snapshots estão no
[registro da Etapa 2](docs/implementacao-etapa-2.md); os limites de identificação
estão no [registro da Etapa 3D](docs/implementacao-etapa-3d.md).

### Apresentação de telefones

O dado bruto mantém o telefone recebido no arquivo. Quando válido e inequívoco,
o tratamento grava `ClienteTratado.telefone` em E.164, por exemplo `+5561999991234`.
Nas telas, esse mesmo valor aparece como `(61) 99999-1234`; um fixo como
`+556133331234` aparece como `(61) 3333-1234`. A máscara é aplicada na leitura,
sem atualizar o PostgreSQL ou exigir reprocessamento dos históricos.

Números de outros países mantêm DDI na apresentação internacional, por exemplo
`+44 20 8366 1177`. Inválidos e incompletos permanecem como estão, sem completar
DDD ou dígitos. Na comparação e auditoria, nulos aparecem como `∅` e texto vazio
permanece vazio.
Comparações e auditorias identificam o original e o tratado, com acesso ao valor
armazenado quando a apresentação difere. O Admin também distingue apresentação
e armazenamento. Logs e dados técnicos conservam suas representações.

O formatador reutiliza `phonenumbers`, port Python de libphonenumber, já presente
no projeto (`>=9,<10`; lock `9.0.42`). A validação usa padrões dos metadados locais,
sem confirmar atribuição atual, linha ativa ou titularidade. Metadados podem ser
atualizados e não substituem a regulamentação da Anatel. A gramática de entrada,
a comparação exata dos dígitos e a preservação são políticas do Primora.

O [contrato técnico](docs/apresentacao-telefones.md) distingue estrutura,
numeração atribuível, ativação e titularidade e mapeia as APIs usadas. As fontes
estão centralizadas em [Anatel](docs/referencias-bibliograficas.md#tel-01),
[nono dígito](docs/referencias-bibliograficas.md#tel-02),
[ITU-T E.164](docs/referencias-bibliograficas.md#tel-03),
[phonenumbers](docs/referencias-bibliograficas.md#val-01) e
[libphonenumber](docs/referencias-bibliograficas.md#val-04).

### Consultar CEPs — Etapa 3A

Aplique as migrations com `uv run python manage.py migrate`. Para habilitar
consultas, configure `ETL_CEP_ENABLED=True` no `.env` privado e execute o comando
com `--consultar-cep`. As duas opções são necessárias; habilitar a variável não
ativa rede nas telas nem no comando local sem essa opção.

```powershell
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --consultar-cep
# Nova consulta intencional, preservando o snapshot anterior:
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --consultar-cep --reprocessar
# Cotejo das duas fontes, sujeito aos mesmos limites:
uv run python manage.py tratar_importacao UUID_DO_ARQUIVO --consultar-cep --verificar-fontes --reprocessar
```

Os padrões limitam cada execução a cinco CEPs distintos, dez requisições, timeout
de três segundos, intervalo mínimo de um segundo e orçamento de trinta segundos
para iniciar chamadas. Fallback também consome o limite. CEPs repetidos reutilizam
a consulta da mesma execução; ausentes, inválidos e zerados não são enviados.

ViaCEP é a fonte principal; BrasilAPI é alternativa diante de falha, não encontrado
ou bairro incompleto/genérico. Bairro existente é preservado. O preenchimento
exige ausência no bruto, CEP exato, cidade/UF coerentes e evidência específica.
Conflitos geram sugestões e alertas rastreáveis. A integração foi exercitada com
mocks; a homologação real e a validação em produção permanecem pendentes.
Configuração, migration, limites e roteiro estão no
[registro da Etapa 3A](docs/implementacao-etapa-3a.md).

## Auditoria por usuário — Etapa 3D

A migration `0004_evento_auditoria` cria `EventoAuditoria`, sem reescrever dados
ou fabricar eventos de operações antigas. Aplique-a com
`uv run python manage.py migrate` no ambiente de desenvolvimento/homologação.
`ArquivoImportado.usuario` e `ExecucaoETL.usuario` mantêm seu comportamento;
o evento registra separadamente `usuario_iniciador` e `usuario_decisor`.

Recebimento, confirmação de importação, início e conclusão de tratamento,
reprocessamento, falhas relevantes, solicitação de CEP e resultado agregado do
enriquecimento são registrados nos serviços. Uma conclusão automática tem origem
`sistema`, mesmo quando um usuário solicitou a rodada. Nesta etapa nenhum evento
atribui a uma pessoa a decisão automática de normalizar ou enriquecer um campo.
Reenvios idempotentes reutilizam a execução sem duplicar eventos. Leituras, cada
campo e cada CEP não geram novos eventos operacionais; as evidências detalhadas
continuam em `AlteracaoAuditada` e `ConsultaCEP`.

No Admin, abra **Eventos de auditoria** com um superusuário ou um usuário ativo
da equipe com a permissão `etl.view_eventoauditoria`. A consulta exibe data,
operação, origem, iniciador, IDs do arquivo/execução e resultado, sem permitir
criação, edição ou exclusão. O serviço restringe metadados a campos técnicos
permitidos; nomes de arquivos, dados cadastrais, CEPs, credenciais e payloads
integrais não compõem esses metadados.

Na aplicação, entre e abra **Auditoria** no menu, em
`/importacoes/auditoria/`. Cada proprietário consulta seus arquivos, eventos e
execuções, incluindo históricos sem evento de autoria individual. A permissão
explícita `etl.view_all_audit` permite consultar outros proprietários; ser membro
da equipe ou possuir apenas `view_eventoauditoria` não amplia esse escopo.

Os filtros incluem período, usuário solicitante/decisor, operação, arquivo,
execução, identificador do cliente e resultado. Eventos e execuções usam páginas
de 25 itens no servidor. Abra uma execução para consultar os registros inseridos
e expandir suas normalizações, valores anteriores/posteriores, regras, validações
e evidências de CEP. Essas informações vêm das tabelas existentes, sem copiar
dados pessoais para o evento operacional. Sem autoria registrada, a interface
informa que o solicitante individual é desconhecido.

A migration aditiva `0005_detalhes_auditoria` acrescenta a referência opcional
ao evento de origem e a permissão global. Não preenche vínculos históricos.
O [contrato da auditoria detalhada](docs/auditoria-detalhada.md) descreve acesso,
antes/depois, navegação e ações futuras; edição manual e exclusão lógica ainda
não possuem fluxo implementado.

Eventos de sucesso e resultados persistidos compartilham a transação. Falhas do
lote desfazem seus resultados parciais e são registradas após o rollback do
savepoint. Um rollback externo ao serviço, indisponibilidade do banco ou queda do
processo ainda podem impedir a persistência. A aplicação não garante imutabilidade
absoluta contra acesso direto ao banco. Política, testes e evolução para revisão
humana/IA estão no [registro da Etapa 3D](docs/implementacao-etapa-3d.md).

## Testes e verificações

Com PostgreSQL iniciado e `.env` configurado:

```powershell
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
```

Os testes usam dados sintéticos e um banco temporário `test_<POSTGRES_DB>`, criado
e removido pelo pytest-django. O usuário de banco precisa de `CREATEDB`; o usuário
criado pelo container local já permite isso. Uploads usam pasta temporária.
Não aponte os testes para produção.

Os leitores podem ser verificados sem PostgreSQL:

```powershell
uv run pytest tests/test_readers.py --noconftest
```

Os testes integrados verificam os quatro formatos, confirmação, preservação,
autorização, CSRF, escape HTML, erros, rollback e JSONB físico no PostgreSQL.
Os testes da Etapa 2 verificam as normalizações, CNPJ oficial numérico/alfanumérico,
persistência, auditoria, rollback, histórico e reprocessamento concorrente. Resultados
executados constam nos registros da [Etapa 1](docs/implementacao-etapa-1.md)
e [Etapa 2](docs/implementacao-etapa-2.md). Os novos testes de CEP usam mocks de
HTTP; cenários e evidências atuais estão na [Etapa 3A](docs/implementacao-etapa-3a.md).
Na melhoria de apresentação de telefones, a suíte completa passou com 520 testes,
incluindo 31 novos casos; comandos e resultados estão no
[registro da apresentação de telefones](docs/apresentacao-telefones.md#verificação-e-limites).
Na Etapa 3D, a suíte completa passou com 549 testes no PostgreSQL temporário.
Os testes da auditoria por usuário e da migration aditiva estão descritos no
[registro da Etapa 3D](docs/implementacao-etapa-3d.md#testes-e-verificações).
Na evolução com Histórico de Auditoria, a suíte completa passou com **591 testes**,
incluindo 42 casos novos. Comandos, ambiente e limites constam na
[validação da auditoria detalhada](docs/auditoria-detalhada.md#arquivos-e-verificações).

## Organização e bibliotecas

```text
apps/core/                 Página pública, login/logout e layout
apps/etl/                  Models, formulários e views de importação
apps/etl/presentation.py   Formatação de telefones para leitura, sem persistência
apps/etl/templatetags/     Filtros de apresentação Django
apps/etl/services/         Leitura, normalização local e persistência transacional
apps/etl/services/audit.py Contexto e gravação central de eventos operacionais
apps/etl/management/       Comando administrativo de tratamento
apps/etl/services/readers/ CSV, JSON e Excel limitados e pré-validados
apps/etl/services/cep/     Clientes HTTP, contrato postal e orquestração limitada
apps/dashboard/            App reservada para as próximas etapas
apps/api/                  Adaptadores REST versionados de leitura, com sessão e propriedade
config/                   Settings, URLs, WSGI e ASGI
templates/ e static/       HTML5, Bootstrap 5 e CSS local
tests/                    Testes sintéticos unitários e integrados
docs/                     Contrato, registro da etapa e planejamento preservado
```

| Biblioteca/ferramenta | Uso nesta etapa |
|---|---|
| Django 5.2 LTS | MVT, ORM, migrations, autenticação, CSRF e Admin |
| Django REST Framework | Serializers explícitos, consultas REST, sessão, permissões e paginação |
| pandas | Representação tabular `dtype=object`, normalização local e duplicidades por execução |
| psycopg 3 | Conexão PostgreSQL e JSONB via `models.JSONField` |
| openpyxl / xlrd | Leitura XLSX / XLS sem execução de fórmulas |
| `csv` / `json` / `hashlib` | Estrutura CSV/JSON e SHA-256, biblioteca padrão |
| `urllib.request` / `urllib.error` | Cliente HTTP postal em Python, sem dependência adicional |
| defusedxml | Proteção do parser XML das planilhas |
| python-dotenv | Configuração por `.env` sem versionar segredos |
| phonenumbers | Validação local, E.164 persistido e apresentação nacional/internacional |
| email-validator / idna | Sintaxe e normalização de domínio internacionalizado, sem DNS |
| pytest / pytest-django | Testes unitários e integrados |
| xlwt (desenvolvimento) | Geração de XLS sintético para testes |
| Ruff (desenvolvimento) | Análise estática e formatação |
| uv / Docker Compose | Ambiente reprodutível e PostgreSQL 17 local |
| Bootstrap 5 / CSS local | Interface responsiva, com CSS local para uso sem CDN |

Relacionamentos: **ArquivoImportado → execução de importação → RegistroBruto**;
a **execução de tratamento** referencia essa origem e gera **ClienteTratado**,
**AlteracaoAuditada** e **ResultadoValidacao**. Arquivos e execuções conservam o
usuário de seu contexto; **EventoAuditoria** diferencia iniciador, decisão humana
e execução automática nas operações novas. O original usa `FileField` privado, os brutos usam JSONB e
`data_cadastro` tratada usa `DATE`. A migration `0002_tratamento_auditoria`
preserva todas as execuções existentes como importações.
A migration `0003_consultas_cep` da Etapa 3A acrescenta evidências `ConsultaCEP` por execução,
vínculo opcional ao cliente tratado e detalhes estruturados das validações;
os snapshots antigos mantêm seus valores e versões.
A migration `0004_evento_auditoria` cria os eventos operacionais e seus vínculos
opcionais ao arquivo/execução, sem completar autoria histórica.
A migration `0006_revisao_humana` acrescenta pendências e decisões auditadas,
sem preencher retrospectivamente os snapshots existentes.
A migration `0007_evento_exportacao_gold` acrescenta somente a operação de
exportação às opções da auditoria, sem criar tabela ou eventos históricos.

## Documentação técnica e planejamento

O contrato distingue o comportamento implementado nas Etapas 1, 2, 3A e 3D dos requisitos
aprovados ainda pendentes. Os registros das etapas conservam as evidências e os
resultados de suas datas. Para decisões de arquitetura, a Etapa 4A é a referência
principal; os planos originais continuam disponíveis como histórico. Estudos em
`docs/arquitetura/` complementam a Etapa 4A, sem substituir essa referência.

| Documento | Conteúdo |
|---|---|
| [Etapa 4A: arquitetura e plano principal](docs/etapa-4a/README.md) | Diagnóstico, arquitetura DRF + Angular, migração, equipe e matriz dos quatro requisitos do professor |
| [Etapa 4B: API REST de leitura](docs/etapa-4b-api-rest.md) | Endpoints, contratos JSON, sessão/CSRF, propriedade, identificação de pessoas, testes e limites |
| [Etapa 5A.1: revisão humana](docs/etapa-5a1-revisao-humana.md) | Modelos aditivos, geração conservadora, serviço de decisão, auditoria, concorrência e preservação de snapshots |
| [Etapa 5A.2: API de revisão](docs/etapa-5a2-api-revisao.md) | Contrato para Angular: URLs, JSON, sessão/CSRF, filtros, idempotência, erros e testes |
| [Etapa 5B: projeção Gold](docs/etapa-5b-gold.md) | Valores efetivos, política de elegibilidade, referência reproduzível, indicadores e contrato Python |
| [Etapa 5C: exportação Gold](docs/etapa-5c-exportacao-gold.md) | CSV/XLSX/JSON, proteção de planilhas, referência, recibo, limites e contrato futuro REST |
| [Relatório de Qualidade de Dados](docs/relatorio-qualidade.md) | Indicadores por coluna/snapshot, contrato JSON, comando Django, autorização, evidências e limites |
| [Estudos complementares da arquitetura](docs/arquitetura/arquitetura-alvo.md) | Diagnóstico posterior, comparações, autenticação, testes e alternativas de deploy |
| [Registro da Etapa 1](docs/implementacao-etapa-1.md) | Arquivos entregues, modelos, decisões, testes executados e limitações |
| [Registro da Etapa 2](docs/implementacao-etapa-2.md) | Regras locais, snapshots de tratamento, auditoria, testes e amostra de 47 registros |
| [Registro da Etapa 3A](docs/implementacao-etapa-3a.md) | Clientes de CEP, limites, enriquecimento conservador, mocks e homologação pendente |
| [Registro da Etapa 3D](docs/implementacao-etapa-3d.md) | Eventos por solicitante/origem, Admin somente leitura, transações, privacidade e limites históricos |
| [Apresentação de telefones](docs/apresentacao-telefones.md) | Bruto, E.164 persistido, filtro Django e apresentação nacional/internacional |
| [Contrato de importação CSV, XLS, XLSX e JSON](docs/contrato-importacao-arquivos.md) | Pré-validação, formatos, segurança e diferenças entre implementação atual e regras aprovadas |
| [Análise e validações](docs/analise-validacoes.md) | Planejamento histórico; evolução do núcleo de revisão na Etapa 5A.1 |
| [ETL: demais nove colunas](docs/etl-transformacao-demais-colunas.md) | Especificação de regras, CNPJ alfanumérico e bases futuras |
| [ETL: transformação de CEP e bairro](docs/etl-transformacao-cep-bairro.md) | Normalização e consulta postal; decisões persistidas acrescentadas na Etapa 5A.1 |
| [Arquitetura proposta original](docs/arquitetura-proposta.md) | Plano histórico de componentes e camadas lógicas; direção atual na Etapa 4A |
| [Modelagem e fluxo ETL](docs/modelagem-dados-e-fluxo-etl.md) | Modelo conceitual completo; estruturas efetivamente entregues nos registros das etapas |
| [Decisões técnicas](docs/decisoes-tecnicas.md) | ADRs e justificativas das tecnologias e regras aprovadas |
| [Hierarquia de bairros no dashboard — ADR-010](docs/adr-010-hierarquia-bairros-dashboard.md) | Detalhe e agrupamento locais; núcleo de revisão na Etapa 5A.1; gráficos pendentes |
| [Plano de testes](docs/plano-de-testes.md) | Cenários funcionais, de dados, APIs e segurança do sistema completo |
| [Orientações para dados](data/README.md) | Cuidados com amostras, uploads e versionamento |

## Referências bibliográficas

As fontes oficiais, versões confirmadas, datas de acesso e sua relação com o
código e as regras estão em [Referências bibliográficas](docs/referencias-bibliograficas.md).
O documento distingue tecnologias efetivamente utilizadas das integrações e
funcionalidades planejadas.

## Diretrizes aprovadas e próximos passos

- Correções determinísticas locais já têm auditoria por campo. Contratos postais
  explícitos e correções informadas para campos ausentes têm revisão persistida
  por serviço Python na Etapa 5A.1 e API na Etapa 5A.2; interface continua pendente.
- Eventos operacionais distinguem iniciador/origem automática e registram
  aprovação/rejeição humana. Análise/sugestão por IA continua apenas reservada.
- CEP usa ViaCEP como referência e BrasilAPI como alternativa quando habilitado;
  divergências de bairro são preservadas com alerta. O agrupamento comercial preserva
  o bairro detalhado, inclusive Norte/Sul/I/II.
- O tratamento de CNPJ segue a ADR-011 para formatos numérico e alfanumérico;
  o cálculo matemático já está implementado, sem consulta de situação cadastral.
- Datas tratadas já são armazenadas em `DATE` e apresentadas em `DD/MM/AAAA`, com
  horários de auditoria em `America/Sao_Paulo`.
- Landing (originais), Bronze (brutos), Silver (tratados) e a projeção Gold
  versionada já têm correspondência no código; analytics completos permanecem planejados. As camadas são
  lógicas, sem exigir data warehouse ou data lake. Render/Supabase são candidatos
  históricos de hospedagem; a escolha depende do plano de deploy e do orçamento.
- As telas de tratamento e auditoria são autenticadas; os serviços de revisão e
  exportação exigem proprietário autenticado e ativo.
  Consultas externas têm testes com mocks para execução local reproduzível.

A equipe deve revisar as regras e registrar suas mudanças em Pull Requests.
O enriquecimento da Etapa 3A ainda exige homologação real. Interface de revisão,
APIs Gold/exportação e dashboard completo permanecem pendentes; os documentos de
planejamento não significam que já estejam disponíveis.
O primeiro incremento REST de leitura está registrado na Etapa 4B. A Etapa 5A.2
acrescenta comandos de revisão; comandos REST de importação/processamento e a
integração Angular exigem seus próprios contratos e testes.
