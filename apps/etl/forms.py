from datetime import date
from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q

from .models import EventoAuditoria
from .services.audit_history import visible_events, visible_executions, visible_files


class UploadForm(forms.Form):
    arquivo = forms.FileField(
        label="Arquivo de clientes",
        widget=forms.ClearableFileInput(
            attrs={"class": "form-control", "accept": ".csv,.xls,.xlsx,.json"}
        ),
    )
    delimitador = forms.ChoiceField(
        label="Separador do CSV",
        choices=[(";", "Ponto e vírgula (;)"), (",", "Vírgula (,)")],
        initial=";",
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    aba = forms.CharField(
        label="Aba da planilha (opcional)",
        max_length=255,
        required=False,
        strip=False,
        help_text="Se houver mais de uma aba, você poderá escolher após enviar.",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    def clean_arquivo(self):
        arquivo = self.cleaned_data["arquivo"]
        if Path(arquivo.name).suffix.lower() not in {".csv", ".xls", ".xlsx", ".json"}:
            raise forms.ValidationError("Formato não permitido. Envie CSV, XLS, XLSX ou JSON.")
        if arquivo.size > settings.ETL_MAX_UPLOAD_BYTES:
            raise forms.ValidationError("O arquivo excede o limite de tamanho permitido.")
        if arquivo.size == 0:
            raise forms.ValidationError("O arquivo está vazio.")
        return arquivo

    def clean_delimitador(self):
        return self.cleaned_data.get("delimitador") or ";"


class SheetSelectionForm(forms.Form):
    aba = forms.ChoiceField(
        label="Selecione a aba", widget=forms.Select(attrs={"class": "form-select"})
    )

    def __init__(self, *args, sheet_names, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["aba"].choices = [(name, name) for name in sheet_names]


class ProcessForm(forms.Form):
    reprocessar = forms.BooleanField(required=False, widget=forms.HiddenInput)
    execucao_anterior = forms.UUIDField(required=False, widget=forms.HiddenInput)


class AuditHistoryFilterForm(forms.Form):
    inicio = forms.DateField(
        label="De",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    fim = forms.DateField(
        label="Até",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    usuario = forms.ModelChoiceField(
        label="Usuário solicitante ou decisor",
        queryset=None,
        required=False,
        empty_label="Todos no meu escopo",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    operacao = forms.ChoiceField(
        label="Tipo de operação",
        required=False,
        choices=[("", "Todas as operações"), *EventoAuditoria.Operacao.choices],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    arquivo = forms.UUIDField(
        label="Arquivo (UUID)",
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Identificador do arquivo"}
        ),
    )
    execucao = forms.UUIDField(
        label="Execução (UUID)",
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Identificador da execução"}
        ),
    )
    cliente = forms.CharField(
        label="Cliente (ID informado)",
        required=False,
        max_length=255,
        strip=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "ID exato do cliente"}
        ),
    )
    resultado = forms.ChoiceField(
        label="Resultado",
        required=False,
        choices=[("", "Todos os resultados"), *EventoAuditoria.Resultado.choices],
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        events = visible_events(user)
        self.fields["usuario"].queryset = (
            get_user_model()
            .objects.filter(
                Q(eventos_auditoria_iniciados__in=events)
                | Q(eventos_auditoria_decididos__in=events)
            )
            .distinct()
            .order_by(get_user_model().USERNAME_FIELD)
        )

    def clean_arquivo(self):
        value = self.cleaned_data.get("arquivo")
        if value and not visible_files(self.user).filter(pk=value).exists():
            raise forms.ValidationError("Arquivo indisponível para consulta.")
        return value

    def clean_execucao(self):
        value = self.cleaned_data.get("execucao")
        if value and not visible_executions(self.user).filter(pk=value).exists():
            raise forms.ValidationError("Execução indisponível para consulta.")
        return value

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("inicio"), cleaned.get("fim")
        if start and end and start > end:
            raise forms.ValidationError("A data inicial deve ser anterior ou igual à data final.")
        if end == date.max:
            self.add_error("fim", "Escolha uma data final anterior a 31/12/9999.")
        if cleaned.get("arquivo") and cleaned.get("execucao"):
            if (
                not visible_executions(self.user)
                .filter(pk=cleaned["execucao"], arquivo_id=cleaned["arquivo"])
                .exists()
            ):
                raise forms.ValidationError("O arquivo e a execução selecionados não correspondem.")
        return cleaned
