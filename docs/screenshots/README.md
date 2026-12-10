# Como reproduzir as capturas

As imagens foram capturadas no Edge em resolução de 1440 × 1000, com Angular, Django e PostgreSQL executados localmente. Os registros e a conta de demonstração são fictícios.

1. Inicie a aplicação conforme o [README principal](../../README.md#executar-localmente) e crie uma conta local de demonstração.
2. Salve o conteúdo abaixo como `lote-sintetico.csv` em UTF-8.
3. Na Extração, selecione o arquivo e envie para validação oficial. Confira a estrutura e a linha original.
4. Envie o arquivo para a Carga e acompanhe a execução. Na linha pendente, abra a ocorrência de CNPJ, informe `00AB1234000160` e salve a correção.
5. Aguarde a revalidação automática e baixe o CSV tratado. Confira o CNPJ corrigido no arquivo exportado.

```csv
id_cliente;razao_social;cnpj;telefone;email;bairro_informado;cep;cidade;uf;data_cadastro;vendedor_responsavel
00017;Empresa Sintética Alfa;00AB123400015Z;+55 (11) 90000-0000;;Centro;00123000;São Paulo;SP;01/02/2026;Operador Demo
```
