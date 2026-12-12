"""Public request documents for the local HTTP desk."""
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from ..archive.service import BadInput, decode_document


MAX_BODY = 4 * 1024 * 1024


@dataclass(frozen=True)
class Response:
    status: int
    body: dict


def body_fields(raw, required, optional=()):
    if not isinstance(raw, dict):
        raise BadInput('request body must be a JSON object')
    missing = set(required) - raw.keys()
    extra = raw.keys() - (set(required) | set(optional))
    if missing or extra:
        raise BadInput(f'bad fields: missing={sorted(missing)}, extra={sorted(extra)}')
    return raw


def decode_body(data):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise BadInput('request body must be UTF-8') from exc
    return decode_document(text)


def target(path):
    try:
        parsed = urlsplit(path)
        fields = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=8, strict_parsing=True)
    except ValueError as exc:
        raise BadInput('invalid query parameters') from exc
    if any(len(values) != 1 for values in fields.values()):
        raise BadInput('query parameters must occur once')
    return parsed.path, {key: values[0] for key, values in fields.items()}
