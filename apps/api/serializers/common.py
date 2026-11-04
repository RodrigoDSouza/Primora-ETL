from rest_framework import serializers


class UserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    nome_exibicao = serializers.SerializerMethodField()

    def get_nome_exibicao(self, user):
        return user.get_full_name().strip() or user.get_username()
