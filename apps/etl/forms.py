from pathlib import Path

from django import forms
from django.conf import settings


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
