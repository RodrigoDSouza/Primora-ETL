from django.contrib import admin

from .models import ArquivoImportado, ExecucaoETL, RegistroBruto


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
    list_display = ("id", "arquivo", "usuario", "status", "total_linhas", "iniciado_em")
    list_filter = ("status",)


@admin.register(RegistroBruto)
class RegistroBrutoAdmin(ReadOnlyImportAdmin):
    list_display = ("id", "execucao", "numero_linha", "status_leitura")
    list_select_related = ("execucao", "execucao__arquivo")
    list_filter = ("status_leitura",)
