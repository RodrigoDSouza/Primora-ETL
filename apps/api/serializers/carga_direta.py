"""Contrato público de leitura da revisão direta na etapa Carga."""

from rest_framework import serializers

from apps.etl.services.review import _snapshot


class RegistroCargaDiretaSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="registro_bruto_id", read_only=True)
    cliente_id = serializers.IntegerField(source="pk", read_only=True)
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


class HistoricoRevisaoDiretaSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    versao = serializers.IntegerField(read_only=True)
    usuario_id = serializers.IntegerField(read_only=True)
    criado_em = serializers.DateTimeField(read_only=True)
    valores_anteriores = serializers.JSONField(read_only=True)
    valores_efetivos = serializers.JSONField(read_only=True)
    campos_alterados = serializers.JSONField(read_only=True)
    ocorrencias_validacao = serializers.JSONField(read_only=True)
    situacao = serializers.CharField(read_only=True)


class DetalheRegistroCargaDiretaSerializer(RegistroCargaDiretaSerializer):
    historico = serializers.SerializerMethodField()
    ultima_avaliacao = serializers.SerializerMethodField()

    class Meta:
        fields = (
            "id",
            "cliente_id",
            "execucao_id",
            "numero_linha",
            "dados_originais",
            "valores_tratados",
            "valores_efetivos",
            "situacao",
            "revisao_direta_id",
            "avaliacao_direta_id",
            "ocorrencias",
            "historico",
            "ultima_avaliacao",
        )

    def get_historico(self, cliente):
        revisions = getattr(cliente, "api_historico_revisoes", [])
        return HistoricoRevisaoDiretaSerializer(revisions, many=True).data

    def get_ultima_avaliacao(self, cliente):
        assessment = self._current_assessment(cliente)
        if assessment is None:
            return None
        return {
            "id": str(assessment.pk),
            "lote_id": str(assessment.lote_id),
            "situacao": assessment.situacao,
            "versao_regras": assessment.versao_regras,
            "criado_em": assessment.criado_em,
        }


class CorrecaoDiretaInputSerializer(serializers.Serializer):
    valores = serializers.DictField(allow_empty=False)

    def to_internal_value(self, data):
        from collections.abc import Mapping

        if isinstance(data, Mapping) and set(data) - set(self.fields):
            raise serializers.ValidationError(
                {"non_field_errors": ["Campos não permitidos na requisição."]}
            )
        return super().to_internal_value(data)


class RevalidacaoDiretaInputSerializer(serializers.Serializer):
    revisao_id = serializers.UUIDField()

    def to_internal_value(self, data):
        from collections.abc import Mapping

        if isinstance(data, Mapping) and set(data) - set(self.fields):
            raise serializers.ValidationError(
                {"non_field_errors": ["Campos não permitidos na requisição."]}
            )
        return super().to_internal_value(data)


class RevisaoDiretaCriadaSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    cliente_id = serializers.IntegerField(read_only=True)
    execucao_id = serializers.UUIDField(read_only=True)
    versao = serializers.IntegerField(read_only=True)
    valores_anteriores = serializers.JSONField(read_only=True)
    valores_efetivos = serializers.JSONField(read_only=True)
    campos_alterados = serializers.JSONField(read_only=True)
    situacao = serializers.CharField(read_only=True)
    criado_em = serializers.DateTimeField(read_only=True)
