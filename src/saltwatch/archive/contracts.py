"""Shared archive types and validation for persisted keys."""
import json
import math
import re
from enum import Enum
from typing import Any


class BadInput(ValueError):
    """The supplied command or observation violates the input contract."""


class Missing(LookupError):
    """A requested resource is absent."""


class Conflict(RuntimeError):
    """The request conflicts with earlier state or cannot be applied yet."""


class Feed(Enum):
    PROBES = 'probe_observation'
    REFERENCES = 'reference_observation'


IDENTIFIER = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z')


def token(value: Any, label: str) -> str:
    if not isinstance(value, str) or IDENTIFIER.fullmatch(value) is None:
        raise BadInput(f'{label} must be an identifier of 1 to 64 characters')
    return value


def integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise BadInput(f'{label} must be an integer in [{minimum}, {maximum}]')
    return value


def member(value: Any, label: str, options: tuple[str, ...]) -> str:
    if value not in options:
        raise BadInput(f'{label} must be one of {", ".join(options)}')
    return value


def encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    output = {}
    for key, value in pairs:
        if key in output:
            raise BadInput(f'duplicate JSON field {key}')
        output[key] = value
    return output


def decode_document(text: str) -> Any:
    def reject(spelling):
        raise BadInput(f'invalid JSON number {spelling}')

    def finite_value(spelling):
        value = float(spelling)
        if not math.isfinite(value):
            reject(spelling)
        return value

    try:
        return json.loads(text, object_pairs_hook=_unique_fields, parse_constant=reject, parse_float=finite_value)
    except BadInput:
        raise
    except (ValueError, RecursionError) as exc:
        raise BadInput('malformed JSON document') from exc
