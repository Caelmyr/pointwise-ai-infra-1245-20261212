"""Validation and small summary types for operator replay commands."""
from dataclasses import asdict, dataclass

from ..archive.service import integer


@dataclass(frozen=True)
class ReplayPlan:
    casts: int
    rounds: int
    seed: int
    max_chunk: int

    @classmethod
    def build(cls, casts, rounds, seed, max_chunk):
        return cls(integer(casts, 'casts', 2, 6000), integer(rounds, 'rounds', 1, 50),
                   integer(seed, 'seed', 0, 2147483647), integer(max_chunk, 'max chunk', 1, 25000))

    def fields(self):
        return asdict(self)


@dataclass(frozen=True)
class Workload:
    rows: list[dict]
    casts: int
    windows: tuple[str, ...]

    @property
    def samples(self):
        return len(self.rows)
