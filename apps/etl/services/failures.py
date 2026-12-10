"""Classificação estruturada, sem interpretar mensagens de exceção."""

FAILURE_KEY = "_falha_codigo"
TECHNICAL_FAILURE = "falha_tecnica"
DEPENDENCY_UNAVAILABLE = "dependencia_indisponivel"


def sqlstate(exc):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        code = getattr(exc, "sqlstate", None)
        if isinstance(code, str) and len(code) == 5:
            return code
        exc = exc.__cause__
    return None


def classify_failure(exc):
    code = sqlstate(exc)
    if code and (code.startswith("08") or code in {"57P01", "57P02", "57P03", "53300"}):
        return DEPENDENCY_UNAVAILABLE
    return TECHNICAL_FAILURE


def execution_failure_code(execution):
    metrics = execution.metricas
    code = metrics.get(FAILURE_KEY) if isinstance(metrics, dict) else None
    # Legados sem classificação não comprovam indisponibilidade.
    return DEPENDENCY_UNAVAILABLE if code == DEPENDENCY_UNAVAILABLE else TECHNICAL_FAILURE
