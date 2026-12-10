"""JSON de comandos sem chaves duplicadas ou constantes não finitas."""

import codecs
import json

from django.conf import settings
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("non_finite")


class StrictJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        encoding = (parser_context or {}).get("encoding", settings.DEFAULT_CHARSET)
        try:
            return json.load(
                codecs.getreader(encoding)(stream),
                object_pairs_hook=_pairs,
                parse_constant=_constant,
            )
        except (ValueError, UnicodeError, LookupError, RecursionError):
            raise ParseError("JSON inválido; use chaves únicas e valores finitos.") from None
