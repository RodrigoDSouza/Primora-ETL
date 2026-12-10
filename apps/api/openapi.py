"""Contratos de documentação. As views e os serializers operacionais permanecem intactos."""

from dataclasses import dataclass, field

from django.conf import settings
from drf_spectacular.openapi import AutoSchema as SpectacularAutoSchema
from drf_spectacular.plumbing import ResolvedComponent, append_meta
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, OpenApiTypes, inline_serializer
from rest_framework import serializers as s
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny

from apps.api.serializers.auditoria import EventoAuditoriaSerializer, PublicAuditChoiceField
from apps.api.serializers.carga_direta import (
    CorrecaoDiretaInputSerializer,
    DetalheRegistroCargaDiretaSerializer,
    RevalidacaoDiretaInputSerializer,
    RevisaoDiretaCriadaSerializer,
)
from apps.api.serializers.common import UserSummarySerializer
from apps.api.serializers.execucoes import ExecucaoSerializer
from apps.api.serializers.gold import (
    INDICATOR_FIELDS,
    PUBLIC_CODES,
    VALUE_FIELDS,
    ExportInputSerializer,
    GoldFilterSerializer,
    GoldReasonSerializer,
    GoldRecordSerializer,
)
from apps.api.serializers.importacoes import ImportacaoDetailSerializer, ImportacaoSerializer
from apps.api.serializers.processamento import (
    PUBLIC_CEP_METRICS,
    PUBLIC_ERRORS,
    PUBLIC_METRICS,
    ClienteResultadoSerializer,
    ProcessamentoInputSerializer,
    RegistroResultadoSerializer,
    ResultadoExecucaoSerializer,
)
from apps.api.serializers.revisao import (
    DecisaoInputSerializer,
    DecisaoSerializer,
    PendenciaFilterSerializer,
    PendenciaSerializer,
    PropostaInputSerializer,
    StrictSerializer,
)
from apps.api.views.auth import PUBLIC_PERMISSIONS, LoginInputSerializer
from apps.api.views.importacao_commands import SheetSelectionSerializer
from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL
from apps.etl.services.exports import CONTENT_TYPES
from apps.etl.services.readers import REQUIRED_COLUMNS

UUID = {"type": "string", "format": "uuid"}
HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
TEXT = {"type": "string"}
COUNT = {"type": "integer", "minimum": 0}
SCALAR = {
    "anyOf": [
        {"type": "string", "nullable": True},
        {"type": "number"},
        {"type": "boolean"},
    ]
}
NULL_OBJECT = {"type": "object", "nullable": True, "enum": [None]}
DETAIL = {
    "type": "object",
    "required": ["detail"],
    "properties": {"detail": TEXT},
    "additionalProperties": False,
}
VALIDATION = {
    "type": "object",
    "additionalProperties": {
        "anyOf": [
            TEXT,
            {"type": "array", "items": TEXT},
            {"type": "object", "additionalProperties": {"type": "array", "items": TEXT}},
        ],
    },
}


def obj(properties, *, required=True):
    schema = {"type": "object", "properties": properties, "additionalProperties": False}
    if required and properties:
        schema["required"] = list(properties)
    return schema


def array(items):
    return {"type": "array", "items": items}


def nullable(schema):
    if "$ref" in schema:
        return {"anyOf": [schema, NULL_OBJECT]}
    return {**schema, "nullable": True}


def fix_nullable_references(result, **kwargs):
    """Em OAS 3.0, nullable só atua com type local e não relaxa um $ref via allOf."""

    def visit(node):
        if isinstance(node, dict):
            composition = node.get("allOf")
            if (
                node.get("nullable")
                and composition
                and len(composition) == 1
                and "$ref" in composition[0]
            ):
                node.pop("nullable")
                node["anyOf"] = [node.pop("allOf")[0], NULL_OBJECT.copy()]
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)

    visit(result)
    return result


def page(name, item, **extras):
    # Aceita tanto classes de serializer quanto instâncias (ex.: inline_serializer).
    item_many = item(many=True) if isinstance(item, type) else item.__class__(many=True)
    return inline_serializer(
        name,
        fields={
            "count": s.IntegerField(min_value=0),
            "next": s.URLField(allow_null=True),
            "previous": s.URLField(allow_null=True),
            "results": item_many,
            **extras,
        },
    )


def counts(fields):
    return obj(dict.fromkeys(fields, COUNT), required=False)


PUBLIC_ERROR = obj({"codigo": {"type": "string", "enum": list(PUBLIC_ERRORS)}, "mensagem": TEXT})
PROCESS_ERROR = obj({"erro": PUBLIC_ERROR})
GOLD_ERROR = obj(
    {
        "erro": obj(
            {
                "codigo": {"type": "string", "enum": ["gold_incompativel"]},
                "mensagem": TEXT,
            }
        )
    }
)
EXPORT_ERROR = obj(
    {
        "erro": obj(
            {
                "codigo": {
                    "type": "string",
                    "enum": ["gold_incompativel", "referencia_desatualizada"],
                },
                "mensagem": TEXT,
            }
        )
    }
)
USER = inline_serializer(
    "UsuarioSessao",
    fields={
        "id": s.IntegerField(read_only=True),
        "nome_exibicao": s.CharField(read_only=True),
        "permissoes": s.ListField(child=s.ChoiceField(choices=PUBLIC_PERMISSIONS)),
    },
)
TOKEN = {"type": "string", "pattern": "^[a-zA-Z0-9]{64}$"}
IMPORT_STATUS = {"type": "string", "enum": ArquivoImportado.Status.values}
IMPORT_PAYLOAD = obj(
    {
        "id": UUID,
        "nome_original": TEXT,
        "formato": TEXT,
        "tamanho_bytes": COUNT,
        "status_validacao": IMPORT_STATUS,
        "mensagem_validacao": TEXT,
        "colunas": array(TEXT),
        "total_linhas": COUNT,
        "abas": array(TEXT),
        "aba_selecionada": TEXT,
    }
)
UPLOAD = obj(
    {
        "arquivo": {"type": "string", "format": "binary", "description": "CSV, XLS, XLSX ou JSON."},
        "delimitador": {"type": "string", "enum": [";", ","], "default": ";"},
        "aba": {"type": "string", "maxLength": 255},
    },
    required=False,
)
UPLOAD["required"] = ["arquivo"]

AUDIT_FILTERS = [
    OpenApiParameter("inicio", OpenApiTypes.DATE),
    OpenApiParameter("fim", OpenApiTypes.DATE),
    OpenApiParameter("usuario", OpenApiTypes.INT64),
    OpenApiParameter("operacao", str, enum=EventoAuditoria.Operacao.values),
    OpenApiParameter("resultado", str, enum=EventoAuditoria.Resultado.values),
    OpenApiParameter("arquivo", OpenApiTypes.UUID),
    OpenApiParameter("execucao", OpenApiTypes.UUID),
    OpenApiParameter("cliente", {**TEXT, "maxLength": 255}),
]
PAGE = OpenApiParameter(
    "page", {"type": "integer", "minimum": 1}, description="Página de 25 itens."
)
PAGE_WITH_LAST = OpenApiParameter(
    "page",
    {"anyOf": [PAGE.type, {"type": "string", "enum": ["last"]}]},
    description="Página de 25 itens. Use last para a última página.",
)
GOLD_PAGE = OpenApiParameter(
    "page",
    {"type": "integer", "minimum": 1, "maximum": 9_999_999_999},
    description="Página de 25 itens. O parâmetro aceita até 10 dígitos.",
)
DOWNLOAD_HEADERS = {
    "Content-Disposition": TEXT,
    "Content-Length": COUNT,
    "Content-Security-Policy": {"type": "string", "enum": ["sandbox"]},
    "X-Exportacao-Id": UUID,
    "X-Conteudo-SHA256": HASH,
    "X-Gold-SHA256": HASH,
    "X-Registros-Exportados": COUNT,
    "X-Registros-Excluidos": COUNT,
}
DOWNLOAD_PARAMS = [
    OpenApiParameter(name, schema, OpenApiParameter.HEADER, response=[200], required=True)
    for name, schema in DOWNLOAD_HEADERS.items()
]
EXPORT_JSON = inline_serializer(
    "ArquivoExportadoJson",
    fields={
        "versao_exportacao": s.CharField(),
        "execucao_id": s.UUIDField(),
        "referencia_gold": inline_serializer(
            "ReferenciaGoldExportada",
            fields={
                "execucao_id": s.UUIDField(),
                "versao_politica": s.CharField(),
                "versao_normalizacao": s.CharField(),
                "versao_revisao": s.CharField(),
                "dependencias": inline_serializer(
                    "DependenciasGoldExportadas",
                    fields={
                        name: s.CharField()
                        for name in ("pandas", "phonenumbers", "email-validator")
                    },
                ),
                "sha256_base": s.RegexField(HASH["pattern"]),
                "sha256_revisoes": s.RegexField(HASH["pattern"]),
                "pendencias_ids": s.ListField(child=s.UUIDField()),
                "decisoes_ids": s.ListField(child=s.UUIDField()),
            },
        ),
        "versao_politica": s.CharField(),
        "sha256_gold": s.RegexField(HASH["pattern"]),
        "somente_elegiveis": s.BooleanField(),
        "contagens": inline_serializer(
            "ContagensExportacao",
            fields={
                key: s.IntegerField(min_value=0)
                for key in (
                    "total_registros",
                    "elegiveis",
                    "nao_elegiveis",
                    "quantidade_exportada",
                    "quantidade_excluida",
                )
            },
        ),
        "registros": inline_serializer(
            "RegistroExportado",
            many=True,
            fields={
                "execucao_id": s.UUIDField(),
                "numero_linha": s.IntegerField(),
                **{
                    key: s.CharField(allow_null=True)
                    for key in (*REQUIRED_COLUMNS, "bairro_agrupamento")
                },
                "elegivel": s.BooleanField(),
                "motivos_nao_elegibilidade": GoldReasonSerializer(many=True),
            },
        ),
    },
)

AUTH = "Autenticação"
IMPORT = "Importações"
PROCESS = "Processamento ETL"
EXECUTION = "Execuções"
REVIEW = "Revisão"
GOLD = "Camada Gold"
EXPORT = "Exportações"
AUDIT = "Auditoria"
MONITOR = "Monitoramento"


@dataclass(frozen=True)
class Operation:
    tag: str
    summary: str
    response: object = None
    status: int = 200
    request: object = None
    params: tuple = ()
    errors: tuple = ()
    extra: dict = field(default_factory=dict)
    description: str = ""


OPERATIONS = {
    "auth-me": Operation(
        AUTH,
        "Consultar a sessão atual",
        inline_serializer(
            "SessaoAtual",
            fields={"usuario": USER},
        ),
    ),
    "auth-csrf": Operation(AUTH, "Obter token CSRF", obj({"csrf_token": TOKEN})),
    "auth-login": Operation(
        AUTH,
        "Iniciar sessão",
        inline_serializer(
            "SessaoIniciada",
            fields={"usuario": USER, "csrf_token": s.RegexField(TOKEN["pattern"])},
        ),
        request=LoginInputSerializer,
        errors=(400, 415, 429),
        params=(
            OpenApiParameter(
                "Retry-After",
                int,
                OpenApiParameter.HEADER,
                response=[429],
                description="Segundos restantes na janela do limite.",
            ),
        ),
    ),
    "auth-logout": Operation(AUTH, "Encerrar sessão", status=204),
    "health": Operation(
        MONITOR,
        "Verificar disponibilidade do processo",
        obj({"status": {"type": "string", "enum": ["ok"]}}),
    ),
    "importacao-list": Operation(
        IMPORT,
        "Listar importações",
        page("PaginaImportacoes", ImportacaoSerializer),
        params=(PAGE_WITH_LAST,),
        errors=(404,),
    ),
    "importacao-detail": Operation(IMPORT, "Consultar importação", ImportacaoDetailSerializer),
    "importacao-upload": Operation(
        IMPORT,
        "Receber arquivo",
        IMPORT_PAYLOAD,
        status=201,
        request={"multipart/form-data": UPLOAD},
        errors=(400, 413, 415),
    ),
    "importacao-upload-temporario": Operation(
        IMPORT,
        "Receber importação temporária sem autenticação",
        obj({**IMPORT_PAYLOAD["properties"], "access_token": TEXT}),
        status=201,
        request={"multipart/form-data": UPLOAD},
        errors=(400, 413, 415, 429, 503),
    ),
    "importacao-vincular-temporaria": Operation(
        IMPORT,
        "Vincular importação temporária à conta autenticada",
        obj({**IMPORT_PAYLOAD["properties"], "vinculada": {"type": "boolean"}}),
        params=(
            OpenApiParameter(
                "X-Import-Access",
                str,
                OpenApiParameter.HEADER,
                required=True,
                description="Credencial temporária emitida no upload anônimo.",
            ),
        ),
        errors=(400, 403, 404, 503),
    ),
    "importacao-prevalidar": Operation(
        IMPORT,
        "Pré-validar aba da planilha",
        IMPORT_PAYLOAD,
        request=SheetSelectionSerializer,
        errors=(400, 415),
    ),
    "importacao-prevalidar-temporaria": Operation(
        IMPORT,
        "Pré-validar aba de uma importação temporária",
        IMPORT_PAYLOAD,
        request=SheetSelectionSerializer,
        params=(
            OpenApiParameter(
                "X-Import-Access",
                str,
                OpenApiParameter.HEADER,
                required=True,
                description="Credencial temporária emitida no upload anônimo.",
            ),
        ),
        errors=(400, 403, 404, 415, 429),
    ),
    "importacao-confirmar": Operation(
        IMPORT,
        "Confirmar importação",
        obj(
            {
                "arquivo_id": UUID,
                "execucao_id": UUID,
                "status": {"type": "string", "enum": ExecucaoETL.Status.values},
                "total_linhas": COUNT,
            }
        ),
        errors=(400,),
        extra={
            409: obj({"detail": TEXT, "execucao_id": UUID}, required=False)
            | {"required": ["detail"]}
        },
    ),
    "importacao-previa": Operation(
        IMPORT,
        "Consultar prévia da importação",
        obj(
            {
                "arquivo_id": UUID,
                "status_validacao": IMPORT_STATUS,
                "total_linhas": COUNT,
                "limite_previa": COUNT,
                "colunas": array(TEXT),
                "registros": array({"type": "object", "additionalProperties": SCALAR}),
            }
        ),
    ),
    "importacao-previa-temporaria": Operation(
        IMPORT,
        "Consultar prévia de uma importação temporária",
        obj(
            {
                "arquivo_id": UUID,
                "status_validacao": IMPORT_STATUS,
                "total_linhas": COUNT,
                "limite_previa": COUNT,
                "colunas": array(TEXT),
                "registros": array({"type": "object", "additionalProperties": SCALAR}),
                "validacao": obj(
                    {
                        "total_registros": COUNT,
                        "registros_com_alertas": COUNT,
                        "registros_sem_alertas": COUNT,
                        "total_alertas": COUNT,
                        "limite_detalhes": COUNT,
                        "detalhes_limitados": {"type": "boolean"},
                        "alertas_por_linha": array(
                            obj(
                                {
                                    "numero_linha": COUNT,
                                    "status": {"type": "string", "enum": ["com_alerta"]},
                                    "alertas": array(
                                        obj(
                                            {
                                                "codigo": TEXT,
                                                "tipo": {"type": "string", "enum": ["alerta"]},
                                                "campo": TEXT,
                                                "mensagem": TEXT,
                                            }
                                        )
                                    ),
                                }
                            )
                        ),
                    }
                ),
            }
        ),
        params=(
            OpenApiParameter(
                "X-Import-Access",
                str,
                OpenApiParameter.HEADER,
                required=True,
                description="Credencial temporária emitida no upload anônimo.",
            ),
        ),
        errors=(400, 403, 404, 429),
    ),
    "importacao-processar": Operation(
        PROCESS,
        "Processar ou reprocessar importação",
        ResultadoExecucaoSerializer,
        request=ProcessamentoInputSerializer,
        errors=(400, 415),
        extra={
            code: (
                ResultadoExecucaoSerializer
                if code == 202
                else (ResultadoExecucaoSerializer, PROCESS_ERROR)
            )
            for code in (202, 409, 500, 503)
        },
        description="No reprocessamento, informe reprocessar=true e execucao_anterior_id. No processamento inicial, omita a referência.",
    ),
    "execucao-resultados": Operation(
        PROCESS,
        "Listar resultados de uma execução",
        page(
            "PaginaResultados",
            RegistroResultadoSerializer,
            execucao=ResultadoExecucaoSerializer(),
        ),
        params=(PAGE_WITH_LAST,),
        errors=(400,),
        extra={409: PROCESS_ERROR, 500: PROCESS_ERROR, 503: PROCESS_ERROR},
    ),
    "execucao-carga-registros-diretos": Operation(
        PROCESS,
        "Listar registros da etapa Carga",
        page(
            "PaginaRegistrosCarga",
            inline_serializer(
                "RegistroCargaDireta",
                fields={
                    "id": s.IntegerField(),
                    "cliente_id": s.IntegerField(),
                    "execucao_id": s.UUIDField(),
                    "numero_linha": s.IntegerField(),
                    "dados_originais": s.JSONField(),
                    "valores_tratados": s.JSONField(),
                    "valores_efetivos": s.JSONField(),
                    "situacao": s.CharField(),
                    "revisao_direta_id": s.UUIDField(allow_null=True),
                    "avaliacao_direta_id": s.UUIDField(allow_null=True),
                    "ocorrencias": s.ListField(child=s.JSONField()),
                },
            ),
            execucao_id=s.UUIDField(),
            situacao_selecionada=s.CharField(),
            contadores=s.DictField(child=s.IntegerField()),
        ),
        params=(
            OpenApiParameter(
                "situacao",
                str,
                enum=("todos", "pendente", "resolvido"),
                required=False,
            ),
            PAGE_WITH_LAST,
        ),
        errors=(400, 403, 404),
    ),
    "execucao-carga-registro-direto-correcao": Operation(
        PROCESS,
        "Registrar correção direta em um registro da Carga",
        RevisaoDiretaCriadaSerializer,
        status=201,
        request=CorrecaoDiretaInputSerializer,
        errors=(400, 403, 404, 409),
    ),
    "execucao-carga-direta-revalidar": Operation(
        PROCESS,
        "Revalidar lote após correção direta",
        inline_serializer(
            "ResultadoRevalidacaoDireta",
            fields={
                "lote_id": s.UUIDField(),
                "execucao_id": s.UUIDField(),
                "total_registros": s.IntegerField(),
                "pendentes": s.IntegerField(),
                "resolvidos": s.IntegerField(),
                "resolvidos_com_alertas": s.IntegerField(),
            },
        ),
        request=RevalidacaoDiretaInputSerializer,
        errors=(400, 403, 404, 409),
    ),
    "execucao-carga-registro-direto-detail": Operation(
        PROCESS,
        "Consultar registro da etapa Carga",
        DetalheRegistroCargaDiretaSerializer,
        errors=(400, 403, 404),
    ),
    "execucao-carga-resumo": Operation(
        PROCESS,
        "Consultar resumo da etapa Carga",
        inline_serializer(
            "ResumoExecucaoCarga",
            fields={
                "execucao_id": s.UUIDField(),
                "status_execucao": s.CharField(),
                "dados_tratados": s.DictField(child=s.IntegerField()),
                "alertas": inline_serializer(
                    "ResumoAlertasCarga",
                    fields={
                        "ocorrencias": s.IntegerField(),
                        "registros_afetados": s.IntegerField(),
                        "erros": inline_serializer(
                            "ResumoErrosCarga",
                            fields={
                                "ocorrencias": s.IntegerField(),
                                "registros_afetados": s.IntegerField(),
                            },
                        ),
                    },
                ),
                "pendencias": s.DictField(child=s.IntegerField()),
            },
        ),
        errors=(400, 403, 404),
    ),
    "execucao-list": Operation(
        EXECUTION,
        "Listar execuções",
        page("PaginaExecucoes", ExecucaoSerializer),
        params=(PAGE_WITH_LAST,),
        errors=(404,),
    ),
    "execucao-detail": Operation(EXECUTION, "Consultar execução", ExecucaoSerializer),
    "execucao-pendencias": Operation(
        REVIEW,
        "Listar pendências de revisão",
        page(
            "PaginaPendencias",
            PendenciaSerializer,
        ),
        params=(PendenciaFilterSerializer, PAGE_WITH_LAST),
        errors=(400,),
    ),
    "pendencia-detail": Operation(REVIEW, "Consultar pendência", PendenciaSerializer),
    # The request body is unchanged; domain validation permits only the
    # missing-field and explicitly allowlisted field/code pairs in review.py.
    "validacao-propostas": Operation(
        REVIEW,
        "Propor correção",
        PendenciaSerializer,
        request=PropostaInputSerializer,
        errors=(400, 415, 409),
    ),
    "pendencia-decisoes": Operation(
        REVIEW,
        "Decidir pendência",
        DecisaoSerializer,
        request=DecisaoInputSerializer,
        errors=(400, 415, 409),
    ),
    "execucao-gold": Operation(
        GOLD,
        "Listar projeção Gold",
        page(
            "PaginaGold",
            GoldRecordSerializer,
            execucao_id=s.UUIDField(),
            arquivo_id=s.UUIDField(),
            versao_politica=s.CharField(),
            sha256_gold=s.RegexField(HASH["pattern"]),
            indicadores=s.JSONField(),
        ),
        params=(GoldFilterSerializer, GOLD_PAGE),
        errors=(400,),
        extra={409: GOLD_ERROR},
    ),
    "execucao-exportacoes": Operation(
        EXPORT,
        "Baixar exportação Gold",
        request=ExportInputSerializer,
        params=tuple(DOWNLOAD_PARAMS),
        errors=(400, 415),
        extra={
            (200, media.split(";")[0]): EXPORT_JSON if name == "json" else OpenApiTypes.BINARY
            for name, media in CONTENT_TYPES.items()
        }
        | {409: EXPORT_ERROR},
        description="Selecione o formato no campo formato. A resposta é um anexo e usa o SHA-256 da projeção Gold consultada.",
    ),
    "auditoria-eventos": Operation(
        AUDIT,
        "Listar eventos de auditoria",
        page(
            "PaginaEventos",
            EventoAuditoriaSerializer,
        ),
        params=(*AUDIT_FILTERS, PAGE),
        errors=(400, 404),
    ),
    "auditoria-evento-detail": Operation(
        AUDIT, "Consultar evento de auditoria", EventoAuditoriaSerializer, errors=(400,)
    ),
    "auditoria-execucoes": Operation(
        AUDIT,
        "Listar execuções auditáveis",
        page(
            "PaginaExecucoesAuditaveis",
            ExecucaoSerializer,
        ),
        params=(*AUDIT_FILTERS, PAGE),
        errors=(400, 404),
    ),
}


def _route_by_view():
    """Resolve as rotas somente após urls.py terminar sua inicialização."""
    from apps.api.urls import urlpatterns

    return {pattern.callback.cls: pattern.name for pattern in urlpatterns}


RESPONSE_DESCRIPTIONS = {
    200: "Operação concluída.",
    201: "Arquivo recebido.",
    202: "Execução em andamento.",
    204: "Sessão encerrada.",
    400: "Corpo ou parâmetros inválidos.",
    403: "Sessão, permissão ou verificação CSRF recusada.",
    404: "Recurso ou página indisponível no escopo do usuário.",
    409: "Conflito com o estado atual do recurso.",
    413: "Arquivo acima do limite.",
    415: "Tipo de conteúdo da requisição não aceito.",
    429: "Limite de tentativas atingido.",
    500: "Falha interna sanitizada.",
    503: "Dependência temporariamente indisponível.",
}
REVIEW_CONFLICT = obj({"detail": TEXT, "code": {"type": "string", "enum": ["conflito_revisao"]}})


class AutoSchema(SpectacularAutoSchema):
    @property
    def route(self):
        return _route_by_view()[type(self.view)]

    @property
    def contract(self):
        return OPERATIONS[self.route]

    def _is_list_view(self, serializer=None):
        # As páginas têm envelopes explícitos, incluindo os metadados de Gold e resultados.
        return False

    def get_operation_id(self):
        return self.route.replace("-", "_")

    def get_tags(self):
        return [self.contract.tag]

    def get_summary(self):
        return self.contract.summary

    def get_description(self):
        return self.contract.description

    def get_auth(self):
        if not self.view.get_authenticators():
            return []
        self.registry.register_on_missing(
            ResolvedComponent(
                name="cookieAuth",
                type=ResolvedComponent.SECURITY_SCHEMA,
                object=SessionAuthentication,
                schema={
                    "type": "apiKey",
                    "in": "cookie",
                    "name": settings.SESSION_COOKIE_NAME,
                    "description": "Sessão Django estabelecida por /api/v1/auth/login/.",
                },
            )
        )
        csrf = {}
        if self.method == "POST":
            self.registry.register_on_missing(
                ResolvedComponent(
                    name="csrfToken",
                    type=ResolvedComponent.SECURITY_SCHEMA,
                    object=SessionAuthentication,
                    schema={
                        "type": "apiKey",
                        "in": "header",
                        "name": "X-CSRFToken",
                        "description": "Obtenha em /api/v1/auth/csrf/. O Swagger UI envia o token atual.",
                    },
                )
            )
            csrf["csrfToken"] = []
        requirements = [{"cookieAuth": [], **csrf}]
        if any(isinstance(permission, AllowAny) for permission in self.view.get_permissions()):
            requirements.append(csrf)
        return requirements

    def get_override_parameters(self):
        params = list(self.contract.params)
        if "{pk}" in self.path:
            kind = (
                {"type": "integer", "format": "int64", "minimum": 1, "maximum": 2**63 - 1}
                if self.route == "validacao-propostas"
                else UUID
            )
            params.append(OpenApiParameter("pk", kind, OpenApiParameter.PATH, required=True))
        return params

    def get_request_serializer(self):
        return self.contract.request

    def _get_request_for_media_type(self, serializer, direction="request"):
        schema, required = super()._get_request_for_media_type(serializer, direction)
        if isinstance(serializer, dict):
            required = bool(serializer.get("required"))
        return schema, required

    def get_response_serializers(self):
        contract = self.contract
        codes = dict.fromkeys((500, 503, *contract.errors), DETAIL)
        if 400 in codes:
            codes[400] = VALIDATION
        if 409 in codes:
            codes[409] = REVIEW_CONFLICT
        if self.route not in {"health", "auth-csrf"}:
            codes[403] = DETAIL
        if "{pk}" in self.path:
            codes[404] = DETAIL
        if contract.response is not None or contract.status == 204:
            codes[contract.status] = contract.response
        codes.update(contract.extra)
        return {
            code: OpenApiResponse(
                response, RESPONSE_DESCRIPTIONS[code[0] if isinstance(code, tuple) else code]
            )
            for code, response in codes.items()
        }

    def _get_response_for_code(
        self, serializer, status_code, media_types=None, direction="response"
    ):
        if isinstance(serializer, OpenApiResponse) and isinstance(serializer.response, tuple):
            model, alternative = serializer.response
            reference = self.resolve_serializer(model, direction).ref
            serializer = OpenApiResponse(
                {"anyOf": [reference, alternative]}, serializer.description
            )
        return super()._get_response_for_code(serializer, status_code, media_types, direction)

    def _map_serializer(self, serializer, direction, bypass_extensions=False):
        schema = super()._map_serializer(serializer, direction, bypass_extensions)
        if direction == "request" and isinstance(
            serializer, (StrictSerializer, LoginInputSerializer)
        ):
            schema["additionalProperties"] = False
        return schema

    def _map_serializer_field(self, field, direction, bypass_extensions=False):
        parent = type(field.parent).__name__
        schema = self.field_contract(parent, field)
        if schema is not None:
            return append_meta(schema, self._get_serializer_field_meta(field, direction))
        schema = super()._map_serializer_field(field, direction, bypass_extensions)
        if schema and "pattern" in schema:
            schema["pattern"] = schema["pattern"].replace(r"\A", "^").replace(r"\Z", "$")
        return schema

    def field_contract(self, parent, field):
        if isinstance(field, PublicAuditChoiceField):
            return {"type": "string", "nullable": True, "enum": [*sorted(field.allowed), None]}
        name = field.field_name
        references = {
            ("RegistroResultadoSerializer", "tratado"): ClienteResultadoSerializer,
            ("ExecucaoSerializer", "usuario_solicitante"): UserSummarySerializer,
        }
        if (parent, name) in references:
            return nullable(self.resolve_serializer(references[parent, name], "response").ref)
        if parent == "AlteracaoSerializer" and name in {"valor_original", "valor_tratado"}:
            return SCALAR
        fields = {
            ("UserSummarySerializer", "nome_exibicao"): TEXT,
            ("ExecucaoSerializer", "executor"): nullable(
                obj(
                    {
                        "tipo": {"type": "string", "enum": ["sistema", "usuario"]},
                        "nome_exibicao": TEXT,
                    }
                )
            ),
            ("ResultadoExecucaoSerializer", "arquivo_id"): UUID,
            ("ResultadoExecucaoSerializer", "execucao_origem_id"): nullable(UUID),
            ("ResultadoExecucaoSerializer", "metricas"): obj(
                {
                    **counts(PUBLIC_METRICS)["properties"],
                    "cep": counts(PUBLIC_CEP_METRICS),
                },
                required=False,
            ),
            ("ResultadoExecucaoSerializer", "erro"): nullable(PUBLIC_ERROR),
            ("ClienteResultadoSerializer", "execucao_id"): UUID,
            ("ClienteResultadoSerializer", "registro_bruto_id"): {
                "type": "integer",
                "format": "int64",
            },
            ("RegistroResultadoSerializer", "dados_originais"): obj(
                dict.fromkeys(REQUIRED_COLUMNS, SCALAR), required=False
            ),
            ("ValidacaoSerializer", "detalhes"): obj({}),
            ("ImportacaoDetailSerializer", "abas"): array(TEXT),
            ("ImportacaoDetailSerializer", "aba_selecionada"): TEXT,
            ("ImportacaoDetailSerializer", "mensagem_validacao"): nullable(TEXT),
            ("EventoAuditoriaSerializer", "execucao_id"): nullable(UUID),
            ("EventoAuditoriaSerializer", "evento_origem_id"): nullable(UUID),
            ("PendenciaSerializer", "campos"): array(TEXT),
            ("PendenciaSerializer", "valores_anteriores"): {
                "type": "object",
                "additionalProperties": SCALAR,
            },
            ("PendenciaSerializer", "valores_propostos"): {
                "type": "object",
                "additionalProperties": TEXT,
            },
            ("GoldReasonSerializer", "campo"): {
                **nullable(TEXT),
                "enum": [*VALUE_FIELDS, "revisao", None],
            },
            ("GoldReasonSerializer", "codigo"): {
                "type": "string",
                "enum": sorted({*PUBLIC_CODES, "REGRA_NAO_PUBLICADA"}),
            },
            ("PaginaGold", "indicadores"): counts(INDICATOR_FIELDS),
        }
        return fields.get((parent, name))
