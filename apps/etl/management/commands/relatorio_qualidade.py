"""Read-only quality report CLI.

--proprietario-id establishes scope; it does not authenticate the terminal
operator. Access to this command/database remains an operating-system concern.
No privileged/global scope, authentication session or audit write is created.
"""

import argparse
import json
import os
import re
import sys
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.etl.services.quality_report import ERRORS, build_quality_report

ARGUMENT_ERROR = "Informe --execucao UUID e --proprietario-id inteiro positivo válidos."
OWNER_ERROR = "Proprietário indisponível."
TECHNICAL_ERROR = "Não foi possível concluir o relatório de qualidade."


def execution_uuid(value):
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise argparse.ArgumentTypeError(ARGUMENT_ERROR) from None


def owner_identifier(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise argparse.ArgumentTypeError(ARGUMENT_ERROR)
    # Reject arbitrary-size Python ints before str() can hit Python's decimal
    # conversion limit. Text arguments retain the existing grammar and bounds.
    if isinstance(value, int):
        if not 0 < value <= 2**63 - 1:
            raise argparse.ArgumentTypeError(ARGUMENT_ERROR)
        return value
    text = value
    if not re.fullmatch(r"[0-9]{1,19}", text) or not 0 < int(text) <= 2**63 - 1:
        raise argparse.ArgumentTypeError(ARGUMENT_ERROR)
    return int(text)


class Command(BaseCommand):
    help = (
        "Emite JSON do snapshot tratado, somente leitura. --proprietario-id define "
        "o escopo, mas não autentica o operador do terminal; o acesso operacional "
        "ao comando e ao banco precisa ser controlado."
    )
    # Keep report stdout free from automatic check/migration messages.
    # Run manage.py check separately; the service enforces its own preconditions.
    requires_system_checks = []
    requires_migrations_checks = False

    def create_parser(self, prog_name, subcommand, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        parser = super().create_parser(prog_name, subcommand, **kwargs)
        original_error = parser.error

        def sanitized_error(message):
            # argparse normally reflects invalid values and unknown arguments.
            original_error(ARGUMENT_ERROR)

        parser.error = sanitized_error
        return parser

    def add_arguments(self, parser):
        parser.add_argument(
            "--execucao", type=execution_uuid, required=True, help="UUID do tratamento concluído."
        )
        parser.add_argument(
            "--proprietario-id",
            type=owner_identifier,
            required=True,
            help="ID do proprietário ativo; não autentica o operador.",
        )

    def handle(self, *args, **options):
        # call_command() may override parsed defaults with unconverted kwargs.
        try:
            identifier = execution_uuid(options.get("execucao"))
            owner_id = owner_identifier(options.get("proprietario_id"))
        except argparse.ArgumentTypeError:
            raise CommandError(ARGUMENT_ERROR) from None
        user_model = get_user_model()
        try:
            owner = user_model.objects.only("pk", "is_active").get(pk=owner_id, is_active=True)
            result = build_quality_report(execucao_id=identifier, user=owner)
            payload = json.dumps(
                result, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
            )
        except user_model.DoesNotExist:
            raise CommandError(OWNER_ERROR) from None
        except PermissionDenied:
            raise CommandError(ERRORS["execucao_indisponivel"]) from None
        except ValidationError as error:
            code = getattr(error, "code", None)
            message = (
                ERRORS.get(code, TECHNICAL_ERROR) if isinstance(code, str) else TECHNICAL_ERROR
            )
            raise CommandError(message) from None
        except Exception:
            # CLI boundary: never print technical exception text or log payloads.
            # BaseException (including KeyboardInterrupt) deliberately propagates.
            raise CommandError(TECHNICAL_ERROR) from None
        # Serialize completely before the single success write. Returning None
        # prevents BaseCommand.execute() from writing a second representation.
        try:
            self.stdout.write(payload)
            # Django OutputWrapper.write() doesn't flush the underlying stream.
            self.stdout.flush()
        except (OSError, ValueError) as error:
            # ValueError covers UnicodeError and operations on closed streams.
            self._discard_failed_cli_stdout(error)
            raise CommandError(TECHNICAL_ERROR) from None

    def _discard_failed_cli_stdout(self, error):
        """Avoid an unsanitized second flush at process shutdown (e.g. EPIPE).

        Only the real process stdout of a CLI invocation is affected. Redirect
        its fd to the null device, rather than retrying delivery or closing or
        replacing caller-owned streams. No already emitted bytes are recovered.
        Library callers retain ownership of their buffers and cleanup policy.
        """
        if not (
            isinstance(error, OSError)
            and getattr(self, "_called_from_command_line", False)
            and getattr(self.stdout, "_out", None) is sys.stdout
        ):
            return
        try:
            descriptor = sys.stdout.fileno()
            if descriptor != 1:
                return
            null_descriptor = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(null_descriptor, descriptor)
            finally:
                if null_descriptor != descriptor:
                    os.close(null_descriptor)
        except (OSError, ValueError, AttributeError):
            # Best-effort runtime cleanup must not replace the sanitized error.
            pass
