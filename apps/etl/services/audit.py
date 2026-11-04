"""Eventos de operação; valores cadastrais continuam nas evidências específicas.

Os chamadores fornecem contexto confiável de Python, nunca IDs vindos do formulário.
A escrita participa da transação do chamador e não usa callbacks após o commit.
"""

import re
from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError

from apps.etl.models import EventoAuditoria


@dataclass(frozen=True)
class AuditContext:
    usuario_iniciador: object = None
    canal: str = "comando"

    def __post_init__(self):
        if self.canal not in {"web", "comando", "sistema"}:
            raise ValidationError("Canal de auditoria inválido.")
        user = self.usuario_iniciador
        if user is not None and (not user.is_authenticated or user.pk is None):
            raise PermissionDenied
        if self.canal == "web" and user is None:
            raise PermissionDenied

    @classmethod
    def for_user(cls, user):
        if user is None:
            raise PermissionDenied
        return cls(usuario_iniciador=user, canal="web")

    @classmethod
    def system(cls):
        # O terminal não autentica uma identidade Django para seu operador.
        return cls()

    @property
    def origem(self):
        return (
            EventoAuditoria.Origem.USUARIO
            if self.usuario_iniciador is not None
            else EventoAuditoria.Origem.SISTEMA
        )


def operation_context(user, context=None):
    """Valida o usuário de autorização e evita associar outro solicitante humano."""
    if user is None or not user.is_authenticated or user.pk is None:
        raise PermissionDenied
    context = context if context is not None else AuditContext.for_user(user)
    if not isinstance(context, AuditContext):
        raise ValidationError("Contexto de auditoria inválido.")
    if context.usuario_iniciador is not None and context.usuario_iniciador.pk != user.pk:
        raise PermissionDenied
    return context


COUNT_FIELDS = frozenset(
    {
        "total_linhas",
        "recebidos",
        "tratados",
        "registros_com_alertas",
        "campos_normalizados",
        "requisicoes",
        "ceps_distintos",
        "consultas_com_tentativas",
        "bairros_preenchidos",
    }
)
BOOL_FIELDS = frozenset({"consultar_cep", "verificar_fontes"})
REASONS = frozenset({"falha_persistencia", "falha_tratamento", "original_indisponivel"})


def _safe_metadata(metadata, context):
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValidationError("Os metadados devem ser um dicionário técnico.")
    safe = {"canal": context.canal}
    for key, value in metadata.items():
        if key in COUNT_FIELDS and type(value) is int and value >= 0:
            safe[key] = value
        elif key in BOOL_FIELDS and type(value) is bool:
            safe[key] = value
        elif key == "execucao_anterior":
            try:
                safe[key] = str(UUID(str(value)))
            except (ValueError, TypeError, AttributeError) as exc:
                raise ValidationError("Referência técnica inválida.") from exc
        elif key == "motivo" and isinstance(value, str) and value in REASONS:
            safe[key] = value
        else:
            # Recusar em vez de guardar texto livre, payload ou exceção por acidente.
            raise ValidationError("Metadado de auditoria não permitido.")
    return safe


def record_event(
    *,
    operacao,
    context,
    resultado,
    origem=None,
    arquivo=None,
    execucao=None,
    evento_origem=None,
    codigo_regra="",
    versao_regra="",
    metadados=None,
    usuario_decisor=None,
    entidade="",
    registro_id="",
):
    """Registra uma transição conhecida; não constitui API pública de autoria."""
    if not isinstance(context, AuditContext):
        raise ValidationError("Contexto de auditoria inválido.")
    origem = context.origem if origem is None else origem
    if (
        operacao not in EventoAuditoria.Operacao.values
        or origem not in EventoAuditoria.Origem.values
        or resultado not in EventoAuditoria.Resultado.values
    ):
        raise ValidationError("Evento de auditoria inválido.")
    if origem == EventoAuditoria.Origem.USUARIO and context.usuario_iniciador is None:
        raise PermissionDenied
    if usuario_decisor is not None and (
        operacao
        not in {
            EventoAuditoria.Operacao.CORRECAO_APROVADA,
            EventoAuditoria.Operacao.CORRECAO_REJEITADA,
        }
        or origem != EventoAuditoria.Origem.USUARIO
        or usuario_decisor != context.usuario_iniciador
    ):
        raise ValidationError("Decisor humano incompatível com o evento.")
    if execucao is not None:
        if arquivo is not None and arquivo.pk != execucao.arquivo_id:
            raise ValidationError("Arquivo e execução de auditoria incompatíveis.")
        arquivo = execucao.arquivo if arquivo is None else arquivo
    if evento_origem is not None:
        if not isinstance(evento_origem, EventoAuditoria) or evento_origem._state.adding:
            raise ValidationError("O evento de origem deve estar persistido.")
        # Releitura impede aceitar arquivo/identidade alterados no objeto em memória.
        try:
            persisted_parent = EventoAuditoria.objects.filter(pk=evento_origem.pk).first()
        except (ValueError, TypeError, ValidationError) as exc:
            raise ValidationError("Evento de origem inválido.") from exc
        if persisted_parent is None:
            raise ValidationError("O evento de origem deve estar persistido.")
        if persisted_parent.arquivo_id != (arquivo.pk if arquivo is not None else None):
            raise ValidationError("O evento de origem pertence a outro contexto de arquivo.")
        evento_origem = persisted_parent
    if not entidade:
        if execucao is not None:
            entidade, registro_id = "execucao_etl", str(execucao.pk)
        elif arquivo is not None:
            entidade, registro_id = "arquivo_importado", str(arquivo.pk)
    if entidade not in {"", "arquivo_importado", "execucao_etl", "cliente_tratado"}:
        raise ValidationError("Entidade de auditoria inválida.")
    if registro_id:
        try:
            if not (str(registro_id).isascii() and str(registro_id).isdigit()):
                UUID(str(registro_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValidationError("Identificador técnico inválido.") from exc
    if len(str(registro_id)) > 64:
        raise ValidationError("Identificador técnico inválido.")
    if codigo_regra and not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", codigo_regra):
        raise ValidationError("Código técnico de regra inválido.")
    if versao_regra and not re.fullmatch(r"[0-9][a-zA-Z0-9.+-]{0,31}", versao_regra):
        raise ValidationError("Versão técnica de regra inválida.")
    event = EventoAuditoria(
        operacao=operacao,
        origem=origem,
        resultado=resultado,
        usuario_iniciador=context.usuario_iniciador,
        usuario_decisor=usuario_decisor,
        arquivo=arquivo,
        execucao=execucao,
        evento_origem=evento_origem,
        entidade=entidade,
        registro_id=str(registro_id),
        codigo_regra=codigo_regra,
        versao_regra=versao_regra,
        metadados=_safe_metadata(metadados, context),
    )
    event.save(force_insert=True)
    return event
