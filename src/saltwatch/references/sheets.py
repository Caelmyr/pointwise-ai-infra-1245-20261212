"""Read the shore station's flat reference sheet without unit conversion."""
import csv
from io import StringIO

from ..archive.service import BadInput
from ..ingest.contracts import MAX_DOCUMENT_ROWS
from .contracts import ReferenceRow


COLUMNS = tuple(ReferenceRow.__annotations__)


def _number(text, field, line):
    if not text.isascii() or not text.isdecimal() or len(text) > 10:
        raise BadInput(f'sheet line {line}: invalid {field}')
    return int(text)


def read_sheet(text):
    source = StringIO(text, newline='')
    reader = csv.DictReader(source, strict=True)
    output = []
    try:
        headings = reader.fieldnames
        if headings is None or len(headings) != len(COLUMNS) or set(headings) != set(COLUMNS):
            raise BadInput('reference sheet header must list every reference row field once')
        for row in reader:
            line = reader.line_num
            if None in row or None in row.values():
                raise BadInput(f'sheet line {line}: wrong number of fields')
            if len(output) >= MAX_DOCUMENT_ROWS:
                raise BadInput('reference sheet has too many records')
            for name in ('cast', 'revision'):
                row[name] = _number(row[name], name, line)
            row['milli'] = _number(row['milli'], 'milli', line) if row['milli'] else None
            try:
                ReferenceRow.parse(row)
            except BadInput as exc:
                raise BadInput(f'sheet line {line}: {exc}') from exc
            output.append(row)
    except csv.Error as exc:
        raise BadInput(f'malformed reference sheet near line {reader.line_num}') from exc
    if not output:
        raise BadInput('reference sheet needs at least one observation')
    return output
