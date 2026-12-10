# Estratégia de testes, integração contínua e implantação

**Data da análise e consulta das fontes:** 04/11/2026. **Apresentação:** 01/12/2026.
**Estado:** proposta para revisão; nenhuma publicação, contratação ou pipeline foi
executado nesta etapa documental.

Este documento complementa a estratégia principal de
[testes, CI e equipe da Etapa 4A](../etapa-4a/migracao-e-equipe.md), o
[plano detalhado de migração](plano-migracao.md) e o [diagnóstico complementar](diagnostico-atual.md).
A direção DRF e Angular está registrada na [ADR-017](../decisoes-tecnicas.md#adoção-incremental-de-drf-e-angular--adr-017).
Os critérios e cenários principais continuam válidos; os acréscimos aqui tornam explícitos os controles
de implantação, as alternativas de hospedagem e seus custos condicionais.

Resultados, consultas e preços deste documento conservam a fotografia da
elaboração original em 04/11/2026; a consolidação documental não representa
nova execução dos testes nem atualização de cotação.

## 1. Evidências e limites da validação atual

O [pyproject.toml](../../pyproject.toml) configura `pytest`, `pytest-django`,
`DJANGO_SETTINGS_MODULE=config.settings`, descoberta em `tests/` e Ruff. O
[Compose atual](../../compose.yaml) contém somente PostgreSQL
`postgres:17-alpine`, com healthcheck e volume lógico `postgres_data`. Isso não
constitui empacotamento do backend, frontend ou implantação de produção.

A [entrega de auditoria](../auditoria-detalhada.md#arquivos-e-verificações)
registra historicamente **591 testes aprovados**, em 04/11/2026, com PostgreSQL
16.15 temporário. A coleta da elaboração original de 591 casos em 0,95 s e o Django check sem
problemas estão registrados no [diagnóstico atual](diagnostico-atual.md).
Coletar casos não equivale a executar a suíte; a
[Etapa 4A anterior](../etapa-4a/diagnostico.md) também distingue essas evidências.
Nenhuma dessas evidências comprova aprovação no PostgreSQL 17 do Compose ou
desempenho em servidor remoto. Esta revisão documental não reexecutou a suíte.

Não foram encontrados Dockerfile da aplicação, workflow de CI mantido no
repositório, aplicação Angular ou evidência verificável de publicação. O
planejamento abaixo descreve trabalho futuro, sem atribuir resultados a esses
componentes.

## 2. Testes que condicionam a evolução

A matriz de regras, banco, auditoria, REST, Angular e operação está na
[seção 5 do plano anterior](../etapa-4a/migracao-e-equipe.md#5-estratégia-de-testes-e-critérios-de-aceite).
Preservar os testes existentes e acrescentar casos nas novas fronteiras:

| Fronteira ou risco | Evidência de aceite a produzir na implementação |
|---|---|
| Compatibilidade dos dados | Migrations desde banco vazio e atualização desde uma cópia sintética representativa; mesmos IDs, relacionamentos, permissões, nomes relativos dos arquivos e snapshots após mudança somente de configuração/pastas |
| Autenticação e propriedade | Sessão expirada, CSRF inclusive no login, listagem/detalhe/download/processamento entre usuários A e B; `etl.view_all_audit` amplia apenas a leitura de auditoria prevista no domínio |
| API reutilizando serviços | Mesmos resultados das views existentes; autoria determinada pelo backend; paginação e erros conforme contrato; sem evento duplicado ou exposição do payload bruto integral |
| Falha transacional | Falha após escrita parcial não deixa clientes parcialmente tratados; execução/evento de falha continuam persistidos depois da resposta e são consultáveis em outra transação |
| Coexistência de interfaces | Fluxo sintético de importar, confirmar, tratar, reprocessar e consultar auditoria em Django e Angular; ambas preservam versões anteriores e originais |
| Uploads e operação | Limites de bytes, linhas, colunas e expansão preservados; arquivo privado acessível com autorização após reinício e redeploy; acesso direto ao diretório negado |
| Recuperação | Restauro de banco e arquivos em ambiente separado, conferindo hashes, relações e abertura do original pela aplicação |

Usar PostgreSQL real nos testes de integração, em banco descartável distinto do
banco de trabalho; não substituir constraints, JSONB e transações por SQLite.
Integrações CEP usam respostas simuladas na suíte: internet indisponível não
deve alterar o resultado dos testes. Uma homologação externa opcional fica
separada, com limites e dados sintéticos.

Não há métrica de carga ou cobertura numérica nova comprovada nesta análise.
Antes de dimensionar hospedagem, medir duração e pico de memória de lotes
sintéticos representativos, respeitando os limites atuais, e registrar tamanho,
ambiente e resultados. Esses resultados decidirão memória do servidor, número
de processos e timeouts; o processamento atual é síncrono.

## 3. CI proposta, sem workflow criado

Adotar inicialmente GitHub Actions, caso a disponibilidade e o orçamento da
conta sejam confirmados. Um runner Linux com serviço PostgreSQL é uma opção
documentada oficialmente em
[Creating PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
O uso de runners, minutos e armazenamento depende do plano e do repositório;
nenhuma franquia da conta foi inspecionada. Não presumir custo zero.

Sequência proposta para cada mudança aprovada:

1. Obter a revisão de referência e instalar somente as dependências travadas
   pelo lock, em ambiente descartável. Essa instalação ocorrerá na etapa de
   implementação, não nesta auditoria.
2. Executar Ruff, `manage.py check` e
   `manage.py makemigrations --check --dry-run` contra configuração de teste;
   migrations inesperadas bloqueiam integração.
3. Executar a suíte completa no PostgreSQL 17 e guardar resumo dos resultados.
   Durante a escolha do provedor, validar também sua versão de PostgreSQL ou
   alinhar explicitamente as versões antes da homologação.
4. Depois de existir frontend, usar versões e lock definidos para instalar,
   testar e compilar Angular; não escolher uma cadeia Node/Angular por suposição.
5. Gerar artefatos sem banco, uploads, `.env`, cookies ou logs com dados pessoais.
   Construir a entrega uma vez e promover o mesmo artefato à homologação.
6. Executar testes de integração e o roteiro de apresentação; liberar produção
   apenas após aceite da entrega e dos controles de persistência/restauro.

CI não deve apontar para banco ou armazenamento de usuários. Os relatórios
registram revisão, versões, comandos e resultado real. A contagem de 591 é
referência histórica de parametrização, não meta fixa nem percentual de
cobertura; testes novos podem alterar a coleta legitimamente.

## 4. Alternativas reais de hospedagem

Comparação de arquitetura e orçamento, **sem provedor contratado**. Valores em
USD abaixo são referências publicadas consultadas em 04/11/2026, sem conversão
cambial, tributos ou promessa de capacidade. Revalidar preços e cotas antes de
contratar. Conta, região disponível, créditos e condições institucionais não
foram consultados.

| Alternativa | Backend, frontend e persistência propostos | Custo e manutenção | Aplicação ao prazo |
|---|---|---|---|
| **Máquina local ou infraestrutura institucional** | Backend Django e PostgreSQL em equipamento existente; Angular compilado servido pela mesma origem; diretório privado e backup fora do equipamento de execução | Custo incremental de hospedagem pode ser zero **se** recursos/licenças/rede já estiverem disponíveis; energia, trabalho, backup, domínio e suporte não são automaticamente gratuitos. Disponibilidade institucional pendente de confirmação | Preparar contingência local para a apresentação. Publicação institucional exige autorização, HTTPS, rede e responsável operacional; não presumir que já exista |
| **Render pago: Web Service + Render Postgres + Persistent Disk** | Serviço Python para Django e build Angular sob a mesma origem; PostgreSQL gerenciado pago; `PRIVATE_UPLOAD_ROOT` absoluto dentro do disco persistente, servido somente por endpoint autorizado | Somar computação web, banco, armazenamento de banco, disco de originais, backup externo, tráfego/builds excedentes e eventual domínio/plano da equipe. Cotação final pendente; a página de preços consultada não forneceu uma tabela de valores extraível com segurança | Candidato para reduzir administração de sistema operacional, se orçamento e ensaio confirmarem viabilidade. Disco local preserva o storage atual, mas impõe limitações de escala e interrupção no redeploy |
| **DigitalOcean Droplet Linux + Docker Compose** | VM com proxy HTTPS servindo Angular e encaminhando Django; PostgreSQL em volume persistente separado dos originais; backups externos à VM | Referência publicada: Basic Regular **2 GiB RAM, 1 vCPU, 50 GiB SSD, US$ 12/mês**. Somar backups externos, excedentes, domínio, impostos e manutenção. Esse tamanho é exemplo de orçamento, sem benchmark que comprove suficiência | Mais controle, maior responsabilidade da equipe por atualizações, firewall, certificados, banco, monitoramento e recuperação. Adequado se já houver experiência operacional; caso contrário aumenta o risco até 01/12 |

A viabilidade de executar Django no Render está descrita em
[Deploy a Django App on Render](https://render.com/docs/deploy-django). O guia
é referência de operação, não autorização para copiar configurações/dependências
que substituam `psycopg`, limites de upload ou storage privado existentes. O
Render documenta [TLS gerenciado](https://render.com/docs/tls); isso não dispensa
configurar corretamente o Django atrás do proxy. A referência da VM consta em
[Droplet Pricing](https://www.digitalocean.com/pricing/droplets). Orçamento do
Render deve ser confirmado em [Pricing](https://render.com/pricing).

### Por que o Render gratuito não atende à persistência proposta

A documentação [Deploy for Free](https://render.com/docs/free) informa:
aplicação Free suspende após 15 minutos sem tráfego, compartilha 750 horas/mês
por workspace e usa filesystem efêmero, sem disco persistente. PostgreSQL Free
tem 1 GB, expira em 30 dias e não inclui backups do serviço. Sites estáticos
podem ser gratuitos, sujeitos às cotas de tráfego e build. Logo, um frontend
estático gratuito não torna o conjunto ETL persistente e gratuito.

No Render pago, somente o caminho montado no disco é persistente. O disco
atende uma instância, impede múltiplas instâncias desse serviço e introduz
interrupção no redeploy. Essas condições constam em
[Persistent Disks](https://render.com/docs/disks). Armazenamento de objetos
privado seria alternativa futura para escala, mas exige adaptar e testar o
storage e seus contratos; não está implementado.

**Recomendação condicionada ao prazo:** manter uma demonstração local
reproduzível e avaliar primeiro o Render pago para homologação acessível. Se a
cotação não for viável e houver VM institucional disponível e responsável
confirmado, preferir essa infraestrutura. Contratar uma VPS nova exige reservar
o trabalho operacional; não escolher somente pelo menor preço anunciado.

## 5. Modelo preliminar de implantação

O desenho é **proposto** e representa contratos de implantação comuns às
alternativas, sem afirmar que os componentes foram criados. No Render, a borda
TLS é gerenciada; servir o Angular na origem do serviço exige preparar sua
entrega estática. Na VM, o proxy pode realizar essa entrega e o roteamento.

```mermaid
flowchart LR
    U["Navegador do usuário"] -->|HTTPS| EDGE["Borda HTTPS / proxy\norigem única proposta"]
    EDGE -->|"/app/ e assets"| SPA["Build estático Angular\nproposto"]
    EDGE -->|"/api/v1/ e rotas Django preservadas"| WEB["Servidor WSGI/ASGI de produção\nDjango + adaptadores DRF propostos"]
    WEB -->|"rede restrita / conexão protegida"| DB[("PostgreSQL persistente")]
    WEB -->|"leitura e escrita autorizadas"| PRIV[("Volume privado de originais\nsem publicação estática")]
    DB -.->|"backup consistente"| BACKUP["Destino de backup separado\nrestauro ensaiado"]
    PRIV -.->|"cópia coordenada + hashes"| BACKUP
    CI["CI proposta\ntestes + build"] -.->|"artefato validado"| HOM["Homologação isolada\naceite antes da promoção"]
    HOM -.->|"liberação aprovada"| WEB
```

O backend Django pode continuar na raiz durante toda essa implantação. Uma
mudança posterior para `backend/` deve cumprir os
[controles de caminhos, imports e volumes](../etapa-4a/migracao-e-equipe.md#3-viabilidade-e-riscos-de-mover-o-backend).
O nome físico do volume PostgreSQL existente não pode ser adivinhado ou
substituído ao mover o Compose.

## 6. Segurança e configuração da entrega futura

Escolher um servidor de produção WSGI/ASGI compatível com a implantação; um
servidor WSGI como Gunicorn é candidato para o fluxo síncrono atual, ainda não
instalado. `runserver` não é servidor de produção. Aplicar o
[Deployment checklist do Django 5.2](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
e executar `check --deploy` com as configurações efetivas do ambiente.

Controles a implementar e verificar na preparação do deploy:

- `DJANGO_DEBUG=False`, chave exclusiva de produção, hosts explícitos, cookies
  de sessão/CSRF seguros e HTTPS. Configurar confiança no proxy apenas conforme
  a infraestrutura real; cabeçalhos vindos diretamente do cliente não podem
  permitir simular HTTPS. Avaliar redirecionamento HTTPS e HSTS após validar a
  configuração, sem quebrar o ambiente local.
- Injetar `DJANGO_SECRET_KEY`, credenciais `POSTGRES_*`, limites ETL e
  `PRIVATE_UPLOAD_ROOT` por mecanismos privados do ambiente, preservando os
  nomes suportados atualmente. Quando o provedor exigir TLS no banco, planejar
  a configuração Django correspondente: ela não aparece pronta no código atual.
  Não publicar `.env`, URLs com senha ou valores de segredo em logs/artefatos.
- Servir somente build Angular e estáticos públicos na camada de arquivos.
  O diretório de originais fica fora dessa raiz; download passa por autorização
  Django. Assets não incluem chave de API ou credencial de banco.
- Preservar sessão e CSRF na mesma origem, com o contrato de cookie/header
  definido na [arquitetura-alvo](arquitetura-alvo.md). Se optar por origens
  diferentes, planejar CORS restrito, credenciais, origens CSRF confiáveis e
  cookies; um domínio comum de provedor não torna duas origens iguais. Nenhum
  desses controles é substituído por CORS ou por adotar JWT.
- Fallback de navegação Angular limitado a `/app/`; não transformar erro da API
  ou tentativa de acesso ao original em resposta HTML. Preservar `/importacoes/`,
  `/conta/` e `/admin/` durante a transição.
- Acesso do banco limitado à aplicação/administração necessária; impedir
  publicação indiscriminada da porta PostgreSQL. Logs operacionais usam IDs e
  estados sem replicar payloads, arquivos ou dados pessoais completos.

## 7. Backup, rollback e gates de implantação

Um volume persistente protege contra o ciclo de vida do processo, mas não
substitui backup. A documentação
[Backup and Restore do PostgreSQL 17](https://www.postgresql.org/docs/17/backup.html)
descreve dump SQL, cópia de filesystem e arquivamento contínuo; escolher o método
de acordo com o ambiente e seu teste de recuperação. Não copiar o diretório de
um banco ativo como se fosse um dump consistente.

Para esta entrega, propor backup coordenado em janela sem novas importações:
registrar revisão/configuração e estado das migrations; gerar backup do banco e
cópia dos originais com nomes relativos e hashes; guardar os dois em destino
separado e com acesso restrito; restaurar em ambiente isolado e verificar o
fluxo de download/auditoria. Antes de novas gravações, definir responsável,
periodicidade, retenção, RPO e RTO. São metas a aprovar, não valores medidos.

| Gate | Critério verificável para liberar a etapa |
|---|---|
| G1 — linha de base | Registrar revisão de referência, suíte verde no ambiente declarado, migrations e arquivos inventariados; validar backup/restauro antes de qualquer alteração que afete dados ou storage |
| G2 — fatia REST | Testes de contrato, autorização/CSRF, falha auditada e paridade com o serviço aprovados; rotas Django continuam funcionais |
| G3 — Angular | Build reproduzível e fluxo com API real aprovado; sessão expirada, mensagens de falha e acesso indevido cobertos; fallback Django ensaiado |
| G4 — homologação | `check --deploy` sem problemas relevantes não resolvidos, HTTPS/cookies corretos, estáticos disponíveis, originais privados e persistência demonstrada após reinício/redeploy |
| G5 — entrega | Roteiro sintético completo, backup/restauro ensaiado, responsável operacional e custo aceitos; alternativa local preparada antes da apresentação |

Rollback de interface/adaptadores: voltar ao artefato/configuração compatível e
às telas Django, conservando banco, auditoria e originais atuais. Planejar
migrations futuras de forma aditiva e compatível com a versão anterior enquanto
esse rollback for necessário. Não restaurar um backup antigo sobre gravações
posteriores como resposta automática a defeito de interface.

Se uma falha envolver corrupção ou esquema incompatível, interromper novas
gravações, preservar o estado atual e recuperar em ambiente separado, conciliando
dados posteriores antes de qualquer troca. Não prometer rollback sem perda de
dados se essa compatibilidade/recuperação não tiver sido ensaiada. A retirada
do legado ou qualquer migração destrutiva exige outra decisão arquitetural.

O calendário e a divisão entre três desenvolvedores constam do
[plano de migração desta entrega](plano-migracao.md), em continuidade às
[estimativas e equipe anteriores](../etapa-4a/migracao-e-equipe.md#7-estimativa-de-esforço-e-capacidade).
Nenhum deploy deve ocupar a primeira tentativa durante a apresentação de
01/12/2026; reservar homologação e ensaio antes dessa data.
