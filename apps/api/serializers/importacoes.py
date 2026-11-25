from rest_framework import serializers

from apps.etl.models import ArquivoImportado

from .common import UserSummarySerializer


class ImportacaoReferenceSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    nome_original = serializers.CharField(read_only=True)


class ImportacaoSerializer(ImportacaoReferenceSerializer):
    formato = serializers.CharField(read_only=True)
    status_validacao = serializers.CharField(read_only=True)
    enviado_em = serializers.DateTimeField(read_only=True)
    responsavel = UserSummarySerializer(source="usuario", read_only=True)
    total_linhas = serializers.IntegerField(read_only=True)


class ImportacaoDetailSerializer(ImportacaoSerializer):
    """Only detail exposes resumption data; legacy free-text messages stay private."""

    abas = serializers.SerializerMethodField()
    aba_selecionada = serializers.SerializerMethodField()
    mensagem_validacao = serializers.SerializerMethodField()

    PUBLIC_MESSAGES = {
        ArquivoImportado.Status.PENDENTE: "A planilha possui várias abas. Selecione a aba que deseja importar.",
        ArquivoImportado.Status.VALIDO: "As 11 colunas obrigatórias foram identificadas. Confira o resumo e confirme a importação dos dados brutos.",
        ArquivoImportado.Status.INVALIDO: "Pré-validação recusada. Revise o arquivo e envie novamente.",
        ArquivoImportado.Status.IMPORTADO: "Importação concluída. O original e os registros brutos foram preservados, sem limpeza ou enriquecimento.",
    }

    def get_abas(self, document):
        if not isinstance(document.abas, list):
            return []
        return [
            name
            for name in document.abas
            if isinstance(name, str)
            and 0 < len(name) <= 255
            and not any(char in name for char in "[]:*?/\\")
            and not any(ord(char) < 32 for char in name)
        ]

    def get_aba_selecionada(self, document):
        return (
            document.aba_selecionada if document.aba_selecionada in self.get_abas(document) else ""
        )

    def get_mensagem_validacao(self, document):
        # The persisted state selects public copy; never echo arbitrary legacy text.
        return self.PUBLIC_MESSAGES.get(document.status_validacao)
