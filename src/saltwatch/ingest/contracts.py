"""Probe records produced by the floating stations."""
from dataclasses import dataclass

from ..archive.service import BadInput, integer, member, token


BANDS = ('shallow', 'deep')
PROBES = ('primary', 'twin')
QUALITY = ('ok', 'suspect', 'masked')
MAX_SALINITY = 50000
MAX_REVISION = 2147483647
MAX_CAST = 99999999
MAX_DOCUMENT_ROWS = 25000


@dataclass(frozen=True)
class ProbeRow:
    window: str
    cast: int
    band: str
    probe: str
    milli: int | None
    quality: str
    revision: int

    @property
    def key(self) -> str:
        return f'{self.window}|{self.cast:08d}|{self.band}|{self.probe}'

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict) or set(row) != set(cls.__annotations__):
            raise BadInput('probe row must contain window, cast, band, probe, milli, quality, revision')
        quality = member(row['quality'], 'quality', QUALITY)
        measured = row['milli']
        if quality == 'ok' or measured is not None:
            measured = integer(measured, 'milli', 0, MAX_SALINITY)
        return cls(token(row['window'], 'window'), integer(row['cast'], 'cast', 1, MAX_CAST),
                   member(row['band'], 'band', BANDS), member(row['probe'], 'probe', PROBES),
                   measured, quality, integer(row['revision'], 'revision', 1, MAX_REVISION))


def row_list(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_DOCUMENT_ROWS:
        raise BadInput(f'rows must be a list of 1 to {MAX_DOCUMENT_ROWS} records')
    return value
