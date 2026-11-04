"""Erros sanitizados apenas da API, inclusive no desenvolvimento com DEBUG."""

import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response
    # Não incluir SQL, caminhos, credenciais ou texto arbitrário de exceções.
    logger.error("Falha na consulta REST (%s).", type(exc).__name__)
    if isinstance(exc, DatabaseError):
        return Response(
            {"detail": "Serviço temporariamente indisponível."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response(
        {"detail": "Não foi possível concluir a solicitação."},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
