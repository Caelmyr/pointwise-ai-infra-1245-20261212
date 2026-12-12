"""Request and response contracts for material physically released to clients."""
from dataclasses import dataclass

from ..archive.service import BadInput, integer, token


MAX_EDITION = 2147483647


@dataclass(frozen=True)
class Pickup:
    leg: str
    edition: int
    request: str
    windows: tuple[str, ...] | None

    @classmethod
    def parse(cls, leg, edition, request, windows):
        leg = token(leg, 'leg')
        edition = integer(edition, 'edition', 1, MAX_EDITION)
        request = token(request, 'request')
        if windows is None:
            return cls(leg, edition, request, None)
        if not isinstance(windows, (list, tuple)) or not windows:
            raise BadInput('windows must be a nonempty list or omitted')
        cleaned = tuple(sorted(token(window, 'window') for window in windows))
        if len(set(cleaned)) != len(cleaned):
            raise BadInput('windows must not repeat')
        return cls(leg, edition, request, cleaned)


@dataclass(frozen=True)
class Header:
    leg: str
    edition: int
    created: str
    seal: str
    windows: tuple[str, ...]

    def document(self):
        return {'leg': self.leg, 'edition': self.edition, 'created': self.created,
                'seal': self.seal, 'windows': list(self.windows)}
