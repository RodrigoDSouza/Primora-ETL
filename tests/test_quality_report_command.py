"""Quality CLI: real isolated PostgreSQL and subprocess exit/stdout/stderr contracts."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator

from apps.etl.management.commands import relatorio_qualidade as command_module
from apps.etl.management.commands.relatorio_qualidade import Command
from apps.etl.services import gold
from apps.etl.services.quality_report import ERRORS, build_quality_report

from .test_gold import gold_factory as gold_factory
from .test_gold import gold_row as gold_row
from .test_gold import history
from .test_gold import postal_row as postal_row
from .test_quality_report import isolated_postgresql_only as isolated_postgresql_only
from .test_quality_report import snapshot_factory as snapshot_factory

pytestmark = pytest.mark.django_db(transaction=True)


def run(*arguments, **options):
    stdout, stderr = io.StringIO(), io.StringIO()
    call_command("relatorio_qualidade", *arguments, stdout=stdout, stderr=stderr, **options)
    return stdout.getvalue(), stderr.getvalue()


def cli_environment():
    # The child reads committed test fixtures, never the development database.
    name = connection.settings_dict["NAME"]
    assert name.startswith("test_") and name not in {"primora", "primora_backend_dev"}
    return dict(os.environ, POSTGRES_DB=name, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")


def cli(*arguments):
    return subprocess.run(
        [sys.executable, "-B", "manage.py", "relatorio_qualidade", *map(str, arguments)],
        cwd=Path(__file__).resolve().parents[1],
        env=cli_environment(),
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--execucao", str(uuid4())],
        ["--proprietario-id", "1"],
        ["--execucao", "private-invalid-uuid", "--proprietario-id", "1"],
        ["--execucao", str(uuid4()), "--proprietario-id", "0"],
        ["--execucao", str(uuid4()), "--proprietario-id", "-1"],
        ["--execucao", str(uuid4()), "--proprietario-id", "1.0"],
        ["--execucao", str(uuid4()), "--proprietario-id", "private-invalid-id"],
        ["--execucao", str(uuid4()), "--proprietario-id", "١"],
        ["--execucao", str(uuid4()), "--proprietario-id", str(2**63)],
        ["--execucao", str(uuid4()), "--proprietario-id", "1", "--todos", "private-argument"],
    ],
)
def test_invalid_arguments_are_sanitized_before_queries(arguments):
    stdout, stderr = io.StringIO(), io.StringIO()
    with CaptureQueriesContext(connection) as queries:
        with pytest.raises(CommandError) as caught:
            call_command("relatorio_qualidade", *arguments, stdout=stdout, stderr=stderr)
    assert list(queries) == []
    assert stdout.getvalue() == "" and stderr.getvalue() == ""
    assert command_module.ARGUMENT_ERROR in str(caught.value)
    assert "private" not in str(caught.value)


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, " 1", "1.0", None])
def test_handle_revalidates_unconverted_programmatic_options(value):
    command = Command(stdout=io.StringIO(), stderr=io.StringIO())
    with CaptureQueriesContext(connection) as queries:
        with pytest.raises(CommandError, match="Informe"):
            command.handle(execucao=uuid4(), proprietario_id=value)
    assert list(queries) == []


def test_command_delegates_once_and_outputs_only_deterministic_json(
    snapshot_factory, user, monkeypatch
):
    execution = snapshot_factory()
    expected = build_quality_report(execucao_id=execution.pk, user=user)
    delegated = Mock(wraps=build_quality_report)
    monkeypatch.setattr(command_module, "build_quality_report", delegated)
    with CaptureQueriesContext(connection) as queries:
        first, error = run(execucao=str(execution.pk), proprietario_id=user.pk)
    second, _ = run("--execucao", str(execution.pk), "--proprietario-id", str(user.pk))
    assert error == "" and first == second
    assert json.loads(first) == expected
    assert (
        first
        == json.dumps(expected, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    )
    assert delegated.call_count == 2
    for invocation in delegated.call_args_list:
        assert invocation.kwargs["execucao_id"] == execution.pk
        owner = invocation.kwargs["user"]
        assert owner.pk == user.pk and owner.is_active
        assert "password" in owner.get_deferred_fields()
    sql = [query["sql"].upper() for query in queries]
    assert not any(
        statement.lstrip().startswith(("INSERT", "UPDATE", "DELETE")) for statement in sql
    )
    assert not any('"PASSWORD"' in statement for statement in sql)


@pytest.mark.parametrize("kind", ["missing", "inactive"])
def test_owner_must_exist_and_be_active(user, monkeypatch, kind):
    delegated = Mock()
    monkeypatch.setattr(command_module, "build_quality_report", delegated)
    owner_id = 2147483647
    if kind == "inactive":
        user.is_active = False
        user.save(update_fields=["is_active"])
        owner_id = user.pk
    with pytest.raises(CommandError) as caught:
        run(execucao=uuid4(), proprietario_id=owner_id)
    assert str(caught.value) == command_module.OWNER_ERROR
    delegated.assert_not_called()


@pytest.mark.parametrize("privilege", ["ordinary", "staff", "superuser", "auditor"])
def test_no_extra_scope_for_privileged_owners(snapshot_factory, user, other_user, privilege):
    execution = snapshot_factory()
    if privilege == "staff":
        other_user.is_staff = True
        other_user.save()
    elif privilege == "superuser":
        other_user.is_superuser = True
        other_user.save()
    elif privilege == "auditor":
        other_user.user_permissions.add(Permission.objects.get(codename="view_all_audit"))
    for identifier in (execution.pk, uuid4()):
        with pytest.raises(CommandError) as caught:
            run(execucao=identifier, proprietario_id=other_user.pk)
        assert str(caught.value) == ERRORS["execucao_indisponivel"]


@pytest.mark.parametrize(
    "error",
    [
        DatabaseError("private database credentials"),
        RuntimeError("private technical details"),
        PermissionDenied("private authorization details"),
        ValidationError("private domain details", code="unknown-private-code"),
        ValidationError({"private-field": ["private validation details"]}),
        ValidationError("private substituted message", code="snapshot_inconsistente"),
    ],
)
def test_errors_are_sanitized_without_partial_output_or_logging(user, monkeypatch, caplog, error):
    monkeypatch.setattr(command_module, "build_quality_report", Mock(side_effect=error))
    stdout, stderr = io.StringIO(), io.StringIO()
    with pytest.raises(CommandError) as caught:
        call_command(
            "relatorio_qualidade",
            execucao=uuid4(),
            proprietario_id=user.pk,
            stdout=stdout,
            stderr=stderr,
        )
    assert stdout.getvalue() == stderr.getvalue() == ""
    assert "private" not in str(caught.value) and "private" not in caplog.text
    assert caught.value.__cause__ is None
    if isinstance(error, PermissionDenied):
        assert str(caught.value) == ERRORS["execucao_indisponivel"]
    elif getattr(error, "code", None) == "snapshot_inconsistente":
        assert str(caught.value) == ERRORS["snapshot_inconsistente"]
    else:
        assert str(caught.value) == command_module.TECHNICAL_ERROR


def test_owner_lookup_failure_is_sanitized_before_service(user, monkeypatch):
    manager = command_module.get_user_model().objects
    monkeypatch.setattr(manager, "only", Mock(side_effect=DatabaseError("private connection")))
    with pytest.raises(CommandError) as caught:
        run(execucao=uuid4(), proprietario_id=user.pk)
    assert str(caught.value) == command_module.TECHNICAL_ERROR


@pytest.mark.parametrize("bad_result", [{"private": float("nan")}, {"private": object()}])
def test_serialization_finishes_before_output(user, monkeypatch, bad_result):
    monkeypatch.setattr(command_module, "build_quality_report", Mock(return_value=bad_result))
    stdout, stderr = io.StringIO(), io.StringIO()
    with pytest.raises(CommandError, match="Não foi possível"):
        call_command(
            "relatorio_qualidade",
            execucao=uuid4(),
            proprietario_id=user.pk,
            stdout=stdout,
            stderr=stderr,
        )
    assert stdout.getvalue() == stderr.getvalue() == ""


def test_keyboard_interrupt_is_not_converted(user, monkeypatch):
    monkeypatch.setattr(command_module, "build_quality_report", Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        run(execucao=uuid4(), proprietario_id=user.pk)


def test_cli_success_is_json_and_read_only(snapshot_factory, user):
    execution = snapshot_factory()
    before = history()
    result = cli("--execucao", execution.pk, "--proprietario-id", user.pk)
    assert result.returncode == 0 and result.stderr == ""
    assert json.loads(result.stdout) == build_quality_report(execucao_id=execution.pk, user=user)
    assert history() == before


@pytest.mark.parametrize(
    "kind",
    [
        "missing-args",
        "invalid-argument",
        "missing-execution",
        "missing-owner",
        "inactive-owner",
        "wrong-owner",
        "inconsistent-snapshot",
    ],
)
def test_real_cli_errors_have_nonzero_exit_stderr_and_no_stdout(
    snapshot_factory, user, other_user, kind
):
    execution = snapshot_factory()
    args = ["--execucao", str(execution.pk), "--proprietario-id", str(user.pk)]
    if kind == "missing-args":
        args = []
    elif kind == "invalid-argument":
        args[1] = "private-invalid-uuid"
    elif kind == "missing-execution":
        args[1] = str(uuid4())
    elif kind == "missing-owner":
        args[3] = "2147483647"
    elif kind == "inactive-owner":
        user.is_active = False
        user.save(update_fields=["is_active"])
    elif kind == "wrong-owner":
        args[3] = str(other_user.pk)
    elif kind == "inconsistent-snapshot":
        execution.total_linhas += 1
        execution.save(update_fields=["total_linhas"])
    result = cli(*args)
    if kind == "inconsistent-snapshot":
        assert ERRORS["snapshot_inconsistente"] in result.stderr
    assert result.returncode != 0 and result.stdout == ""
    assert result.stderr and "private" not in result.stderr and "Traceback" not in result.stderr


def test_cli_boundary_sanitizes_technical_failure(user, monkeypatch):
    monkeypatch.setattr(
        command_module, "build_quality_report", Mock(side_effect=RuntimeError("private error"))
    )
    stdout, stderr = io.StringIO(), io.StringIO()
    command = Command(stdout=stdout, stderr=stderr)
    with pytest.raises(SystemExit) as caught:
        command.run_from_argv(
            [
                "manage.py",
                "relatorio_qualidade",
                "--execucao",
                str(uuid4()),
                "--proprietario-id",
                str(user.pk),
            ]
        )
    assert caught.value.code != 0 and stdout.getvalue() == ""
    assert command_module.TECHNICAL_ERROR in stderr.getvalue()
    assert "private" not in stderr.getvalue() and "Traceback" not in stderr.getvalue()


def test_help_documents_scope_without_authentication(capsys):
    command = Command()
    with pytest.raises(SystemExit) as caught:
        command.run_from_argv(["manage.py", "relatorio_qualidade", "--help"])
    output = capsys.readouterr().out
    assert caught.value.code == 0
    assert "não autentica" in output and "operador" in output
    assert "--todos" not in output


def test_real_pipeline_snapshots_gold_and_openapi_are_preserved(gold_factory, user):
    execution = gold_factory()
    before = history()
    projection = gold.project_gold(execucao_id=execution.pk, user=user)
    schema = SchemaGenerator().get_schema(request=None, public=True)
    first, errors = run(execucao=execution.pk, proprietario_id=user.pk)
    second, _ = run(execucao=execution.pk, proprietario_id=user.pk)
    assert errors == "" and first == second
    assert history() == before
    assert gold.project_gold(execucao_id=execution.pk, user=user) == projection
    assert SchemaGenerator().get_schema(request=None, public=True) == schema


OWNER_VALUES = [
    pytest.param(1, 1, id="minimum"),
    pytest.param(2**63 - 1, 2**63 - 1, id="maximum"),
    pytest.param("1", 1, id="text-minimum"),
    pytest.param("0001", 1, id="text-leading-zeroes"),
    pytest.param(str(2**63 - 1), 2**63 - 1, id="text-maximum"),
    pytest.param(0, None, id="zero"),
    pytest.param(-1, None, id="negative"),
    pytest.param(2**63, None, id="above-limit"),
    pytest.param(10**5000, None, id="huge-positive-int"),
    pytest.param(-(10**5000), None, id="huge-negative-int"),
    pytest.param("9" * 5001, None, id="huge-positive-text"),
    pytest.param("-" + "9" * 5001, None, id="huge-negative-text"),
]


@pytest.mark.parametrize("value,expected", OWNER_VALUES)
def test_owner_validator_handles_integer_bounds_without_decimal_conversion(value, expected):
    with CaptureQueriesContext(connection) as queries:
        if expected is None:
            with pytest.raises(command_module.argparse.ArgumentTypeError) as caught:
                command_module.owner_identifier(value)
            assert str(caught.value) == command_module.ARGUMENT_ERROR
        else:
            assert command_module.owner_identifier(value) == expected
    assert list(queries) == []


@pytest.mark.parametrize("value,expected", OWNER_VALUES)
def test_handle_validates_owner_before_database_queries(value, expected, monkeypatch):
    # Valid arguments reach the resolver unchanged; the resolver double doesn't
    # touch PostgreSQL. Invalid arguments must not even resolve the user model.
    class Missing(Exception):
        pass

    resolver = Mock()
    resolver.DoesNotExist = Missing
    resolver.objects.only.return_value.get.side_effect = Missing
    model = Mock(return_value=resolver)
    monkeypatch.setattr(command_module, "get_user_model", model)
    command = Command(stdout=io.StringIO(), stderr=io.StringIO())
    with CaptureQueriesContext(connection) as queries:
        with pytest.raises(CommandError) as caught:
            command.handle(execucao=uuid4(), proprietario_id=value)
    assert list(queries) == []
    if expected is None:
        model.assert_not_called()
        assert str(caught.value) == command_module.ARGUMENT_ERROR
    else:
        resolver.objects.only.return_value.get.assert_called_once_with(pk=expected, is_active=True)
        assert str(caught.value) == command_module.OWNER_ERROR


@pytest.mark.parametrize(
    "value", ["9" * 5001, "-" + "9" * 5001], ids=["positive-text", "negative-text"]
)
def test_parser_and_call_command_reject_huge_text_without_queries(value):
    with CaptureQueriesContext(connection) as queries:
        with pytest.raises(CommandError) as caught:
            run("--execucao", str(uuid4()), "--proprietario-id", value)
    assert list(queries) == []
    assert command_module.ARGUMENT_ERROR in str(caught.value)
    assert value not in str(caught.value)


class OutputProbe:
    """Caller-owned stream: record delivery attempts, never retry or undo bytes."""

    def __init__(self, phase=None, error=None, prefix=False):
        self.phase, self.error, self.prefix = phase, error, prefix
        self.text = ""
        self.calls = []

    def write(self, text):
        self.calls.append("write")
        if self.phase == "write":
            if self.prefix:
                self.text += text[:11]
            raise self.error
        self.text += text
        return len(text)

    def flush(self):
        self.calls.append("flush")
        if self.phase == "flush":
            raise self.error


OUTPUT_FAILURES = [
    pytest.param("write", ValueError("private-closed-stream"), False, id="closed-write"),
    pytest.param("flush", ValueError("private-closed-flush"), False, id="closed-flush"),
    pytest.param("write", OSError("private-write-details"), False, id="before-write"),
    pytest.param("write", OSError("private-partial-details"), True, id="after-prefix"),
    pytest.param("flush", OSError("private-flush-details"), False, id="flush-only"),
    pytest.param(
        "write", UnicodeEncodeError("ascii", "á", 0, 1, "private-encoding"), False, id="encoding"
    ),
    pytest.param("write", BrokenPipeError("private-pipe-details"), False, id="broken-pipe-write"),
    pytest.param("flush", BrokenPipeError("private-pipe-flush"), False, id="broken-pipe-flush"),
]


@pytest.mark.parametrize("phase,error,prefix", OUTPUT_FAILURES)
def test_output_failures_are_sanitized_without_retry_or_data_changes(
    snapshot_factory, user, phase, error, prefix, monkeypatch, caplog
):
    execution = snapshot_factory()
    before = history()
    writer = OutputProbe(phase, error, prefix)
    stderr = io.StringIO()
    # A library invocation must not redirect or close any process descriptors.
    redirect = Mock(side_effect=AssertionError("must not touch caller descriptors"))
    platform = Mock(wraps=os)
    platform.dup2 = redirect
    monkeypatch.setattr(command_module, "os", platform)
    with pytest.raises(CommandError) as caught:
        call_command(
            "relatorio_qualidade",
            execucao=execution.pk,
            proprietario_id=user.pk,
            stdout=writer,
            stderr=stderr,
        )
    assert str(caught.value) == command_module.TECHNICAL_ERROR
    assert caught.value.__cause__ is None
    assert "private" not in str(caught.value) and "private" not in caplog.text
    assert writer.calls == (["write"] if phase == "write" else ["write", "flush"])
    if prefix:
        assert len(writer.text) == 11
    elif phase == "write":
        assert writer.text == ""
    else:
        assert json.loads(writer.text)["total_registros"] == 1
    redirect.assert_not_called()
    assert history() == before


def test_success_writes_once_flushes_and_preserves_json(snapshot_factory, user):
    execution = snapshot_factory()
    writer = OutputProbe()
    call_command(
        "relatorio_qualidade",
        execucao=execution.pk,
        proprietario_id=user.pk,
        stdout=writer,
        stderr=io.StringIO(),
    )
    assert writer.calls == ["write", "flush"]
    assert json.loads(writer.text) == build_quality_report(execucao_id=execution.pk, user=user)


@pytest.mark.parametrize("phase", ["write", "flush"])
@pytest.mark.parametrize(
    "error",
    [
        pytest.param(KeyboardInterrupt("synthetic"), id="keyboard"),
        pytest.param(SystemExit(7), id="system-exit"),
    ],
)
def test_output_external_interruptions_propagate_unchanged(snapshot_factory, user, phase, error):
    execution = snapshot_factory()
    writer = OutputProbe(phase, error)
    with pytest.raises(type(error)) as caught:
        call_command(
            "relatorio_qualidade",
            execucao=execution.pk,
            proprietario_id=user.pk,
            stdout=writer,
            stderr=io.StringIO(),
        )
    assert caught.value is error
    assert writer.calls == (["write"] if phase == "write" else ["write", "flush"])


@pytest.mark.parametrize("phase,error,prefix", OUTPUT_FAILURES)
def test_cli_output_failure_has_controlled_nonzero_status(
    snapshot_factory, user, phase, error, prefix, monkeypatch
):
    execution = snapshot_factory()
    writer = OutputProbe(phase, error, prefix)
    stderr = io.StringIO()
    redirect = Mock(side_effect=AssertionError("custom CLI streams must remain caller-owned"))
    platform = Mock(wraps=os)
    platform.dup2 = redirect
    monkeypatch.setattr(command_module, "os", platform)
    command = Command(stdout=writer, stderr=stderr)
    with pytest.raises(SystemExit) as caught:
        command.run_from_argv(
            [
                "manage.py",
                "relatorio_qualidade",
                "--execucao",
                str(execution.pk),
                "--proprietario-id",
                str(user.pk),
            ]
        )
    assert caught.value.code == 1
    assert command_module.TECHNICAL_ERROR in stderr.getvalue()
    assert "private" not in stderr.getvalue() and "Traceback" not in stderr.getvalue()
    assert writer.calls.count("write") == 1
    redirect.assert_not_called()


def test_real_cli_closed_pipe_has_no_traceback_or_shutdown_flush_error(snapshot_factory, user):
    execution = snapshot_factory()
    before = history()
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "manage.py",
                "relatorio_qualidade",
                "--execucao",
                str(execution.pk),
                "--proprietario-id",
                str(user.pk),
            ],
            cwd=Path(__file__).resolve().parents[1],
            env=cli_environment(),
            stdout=write_fd,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            timeout=30,
        )
    finally:
        os.close(write_fd)
    assert result.returncode == 1
    assert command_module.TECHNICAL_ERROR in result.stderr
    assert "Traceback" not in result.stderr and "Exception ignored" not in result.stderr
    assert "BrokenPipeError" not in result.stderr and "OSError" not in result.stderr
    assert history() == before


def test_real_cli_closed_stdout_descriptor_does_not_fail_again_at_shutdown(snapshot_factory, user):
    execution = snapshot_factory()
    script = """
import os, sys, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from apps.etl.management.commands.relatorio_qualidade import Command
command = Command()
original_write = command.stdout.write
def write_with_closed_descriptor(value):
    # Close stdout exactly at delivery; earlier closes can be reused by psycopg.
    os.close(1)
    return original_write(value)
command.stdout.write = write_with_closed_descriptor
command.run_from_argv(['manage.py', 'relatorio_qualidade', '--execucao', sys.argv[1], '--proprietario-id', sys.argv[2]])
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(execution.pk), str(user.pk)],
        cwd=Path(__file__).resolve().parents[1],
        env=cli_environment(),
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 1 and result.stdout == ""
    assert command_module.TECHNICAL_ERROR in result.stderr
    assert "Traceback" not in result.stderr and "Exception ignored" not in result.stderr


def test_actual_closed_text_stream_is_sanitized(snapshot_factory, user):
    execution = snapshot_factory()
    writer = io.StringIO()
    writer.close()
    with pytest.raises(CommandError) as caught:
        call_command(
            "relatorio_qualidade",
            execucao=execution.pk,
            proprietario_id=user.pk,
            stdout=writer,
            stderr=io.StringIO(),
        )
    assert str(caught.value) == command_module.TECHNICAL_ERROR
    assert caught.value.__cause__ is None
