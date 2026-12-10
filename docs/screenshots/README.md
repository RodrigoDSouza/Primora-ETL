# Capturas de tela do Primora ETL

Este diretório destina-se a **capturas reais** da aplicação Angular em execução, usando **exclusivamente dados sintéticos**.

## Capturas recomendadas

| Arquivo proposto | Tela/estado | O que deve mostrar |
|---|---|---|
| `01-inicio.png` | Início | Identidade visual e chamada principal |
| `02-extracao.png` | Extração | Upload, formatos de arquivo e seleção |
| `03-validacao.png` | Validação | Prévia dos dados originais e alertas |
| `04-carga.png` | Carga | Resumo, registros e estados |
| `05-correcao.png` | Carga — detalhe | Campo editado, validação e histórico |
| `06-exportacao.png` | Carga — Gold | Elegibilidade e opção de exportação |

## Como produzir

1. Inicie **PostgreSQL**, **Django** e **Angular** conforme o [README principal](../../README.md#executar-localmente).
2. Importe `data/samples/clientes_exemplo.csv`, que contém dados sintéticos, ou outra amostra fictícia adequada. Crie um usuário de demonstração sem dados pessoais.
3. Navegue pelo fluxo **Extração → Validação → Carga** e capture as telas com a ferramenta de captura do sistema operacional, preferencialmente com o navegador em largura constante (por exemplo, 1440 × 900).
4. Retire nomes, e-mails, tokens, dados pessoais ou identificadores reais. **Não** altere o conteúdo da interface para fazer uma funcionalidade parecer existente.
5. Salve os arquivos com os nomes da tabela nesta pasta, revise a legibilidade e então inclua as referências no README principal.

## Padrão de publicação

- Usar imagens em PNG e largura legível.
- Acrescentar textos alternativos descritivos.
- Não adicionar screenshots fabricadas, wireframes ou imagens de apresentação como se fossem capturas reais do sistema.
- Evitar QR codes, chaves, URLs autenticadas e metadados sensíveis.
- Só mostrar estados funcionais realmente reproduzidos no ambiente de demonstração.

**Situação:** capturas de interface ainda não anexadas. O diagrama Mermaid no README principal é uma visualização da arquitetura, não um screenshot.
