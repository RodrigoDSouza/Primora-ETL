from django.contrib import admin

from .models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    ConsultaCEP,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
    ResultadoValidacao,
)
from .presentation import format_phone


class ReadOnlyImportAdmin(admin.ModelAdmin):
    """Inspeção administrativa sem editar/excluir originais ou contornar a confirmação."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ArquivoImportado)
class ArquivoImportadoAdmin(ReadOnlyImportAdmin):
    list_display = (
        "nome_original",
        "usuario",
        "formato",
        "tamanho_bytes",
        "status_validacao",
        "enviado_em",
    )
    list_filter = ("formato", "status_validacao")
    search_fields = ("nome_original", "sha256", "usuario__username")
    # Não produzir links de armazenamento/caminhos privados no admin.
    exclude = ("arquivo",)


@admin.register(ExecucaoETL)
class ExecucaoETLAdmin(ReadOnlyImportAdmin):
    list_display = (
        "id",
        "arquivo",
        "usuario",
        "tipo",
        "status",
        "total_linhas",
        "versao_regras",
        "iniciado_em",
    )
    list_filter = ("tipo", "status")


@admin.register(RegistroBruto)
class RegistroBrutoAdmin(ReadOnlyImportAdmin):
    list_display = ("id", "execucao", "numero_linha", "status_leitura")
    list_select_related = ("execucao", "execucao__arquivo")
    list_filter = ("status_leitura",)


@admin.register(ClienteTratado)
class ClienteTratadoAdmin(ReadOnlyImportAdmin):
    list_display = ("id_cliente", "execucao", "status_cnpj", "status_qualidade", "processado_em")
    list_filter = ("status_qualidade", "status_cnpj", "status_cep")
    exclude = ("telefone",)
    readonly_fields = ("telefone_apresentado", "telefone_armazenado")

    @admin.display(description="Telefone (apresentação)")
    def telefone_apresentado(self, obj):
        return format_phone(obj.telefone)

    @admin.display(description="Telefone (armazenado; E.164 quando válido)")
    def telefone_armazenado(self, obj):
        return obj.telefone


@admin.register(AlteracaoAuditada)
class AlteracaoAuditadaAdmin(ReadOnlyImportAdmin):
    list_display = ("cliente", "execucao", "campo", "codigo_regra", "versao_regra", "criado_em")
    list_filter = ("campo", "codigo_regra", "versao_regra")

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj is not None and obj.campo == "telefone":
            return (*fields, "telefone_tratado_apresentado")
        return fields

    @admin.display(description="Telefone tratado (apresentação)")
    def telefone_tratado_apresentado(self, obj):
        return format_phone(obj.valor_tratado)


@admin.register(ResultadoValidacao)
class ResultadoValidacaoAdmin(ReadOnlyImportAdmin):
    list_display = ("cliente", "execucao", "campo", "codigo_regra", "severidade")
    list_filter = ("campo", "severidade", "codigo_regra")


@admin.register(ConsultaCEP)
class ConsultaCEPAdmin(ReadOnlyImportAdmin):
    list_display = ("cep", "execucao", "resultado", "consultado_em", "versao_regra")
    list_filter = ("resultado", "versao_regra")


@admin.register(EventoAuditoria)
class EventoAuditoriaAdmin(ReadOnlyImportAdmin):
    actions = None
    list_display = (
        "criado_em",
        "operacao",
        "origem",
        "usuario_iniciador",
        "arquivo_identificador",
        "execucao_identificador",
        "resultado",
    )
    list_filter = ("operacao", "origem", "resultado")
    list_select_related = ("usuario_iniciador", "usuario_decisor")
    date_hierarchy = "criado_em"
    fields = (
        "id",
        "criado_em",
        "operacao",
        "origem",
        "usuario_iniciador",
        "usuario_decisor",
        "arquivo_identificador",
        "execucao_identificador",
        "evento_origem",
        "entidade",
        "registro_id",
        "resultado",
        "codigo_regra",
        "versao_regra",
        "metadados",
    )
    readonly_fields = fields

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm("etl.view_eventoauditoria")

    @admin.display(description="Arquivo (ID)")
    def arquivo_identificador(self, obj):
        return obj.arquivo_id

    @admin.display(description="Execução (ID)")
    def execucao_identificador(self, obj):
        return obj.execucao_id
