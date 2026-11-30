"""Contrato público de leitura da revisão direta na etapa Carga."""

from rest_framework import serializers

from apps.etl.services.review import _snapshot


class RegistroCargaDiretaSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="registro_bruto_id", read_only=True)
    cliente_id = serializers.IntegerField(read_only=True)
    execucao_id = serializers.UUIDField(read_only=True)
    numero_linha = serializers.IntegerField(source="registro_bruto.numero_linha", read_only=True)
    dados_originais = serializers.JSONField(source="registro_bruto.dados_originais", read_only=True)
    valores_tratados = serializers.SerializerMethodField()
    valores_efetivos = serializers.SerializerMethodField()
    situacao = serializers.CharField(read_only=True)
    revisao_direta_id = serializers.SerializerMethodField()
    avaliacao_direta_id = serializers.SerializerMethodField()
    ocorrencias = serializers.SerializerMethodField()

    @staticmethod
    def _current_assessment(cliente):
        assessment = getattr(cliente, "api_avaliacao_atual", None)
        revision = getattr(cliente, "api_revisao_atual", None)
        if assessment is None:
            return None
        if assessment.revisao_id != (revision.pk if revision is not None else None):
            return None
        return assessment

    def get_valores_tratados(self, cliente):
        return _snapshot(cliente)

    def get_valores_efetivos(self, cliente):
        assessment = self._current_assessment(cliente)
        if assessment is not None:
            return assessment.valores_efetivos
        revision = getattr(cliente, "api_revisao_atual", None)
        if revision is not None:
            return revision.valores_efetivos
        return _snapshot(cliente)

    def get_revisao_direta_id(self, cliente):
        revision = getattr(cliente, "api_revisao_atual", None)
        return str(revision.pk) if revision is not None else None

    def get_avaliacao_direta_id(self, cliente):
        assessment = self._current_assessment(cliente)
        return str(assessment.pk) if assessment is not None else None

    def get_ocorrencias(self, cliente):
        assessment = self._current_assessment(cliente)
        if assessment is not None:
            return assessment.ocorrencias
        revision = getattr(cliente, "api_revisao_atual", None)
        if revision is not None:
            return revision.ocorrencias_validacao
        return [
            {
                "campo": item.campo,
                "codigo": item.codigo_regra,
                "severidade": item.severidade,
                "mensagem": item.mensagem,
                "bloqueante": item.severidade == "erro",
                "origem": "tratamento",
            }
            for item in getattr(cliente, "api_validacoes_atuais", [])
        ]
