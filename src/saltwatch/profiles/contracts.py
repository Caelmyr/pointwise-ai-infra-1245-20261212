"""Field profile data and readiness contract."""
from dataclasses import asdict, dataclass


MIN_FIELD_CASTS = 2


@dataclass(frozen=True)
class FieldPoint:
    cast: int
    shallow_milli: float
    deep_milli: float

    @property
    def gradient_milli(self):
        return self.deep_milli - self.shallow_milli

    def document(self):
        return {**asdict(self), 'gradient_milli': self.gradient_milli}


@dataclass(frozen=True)
class Summary:
    count: int
    mean: float | None
    variance: float | None
    low: float | None
    high: float | None


@dataclass(frozen=True)
class WindowProfile:
    window: str
    observed: int
    points: tuple[FieldPoint, ...]
    flags: dict[int, dict[str, str]]
    shallow: Summary
    deep: Summary
    gradient: Summary

    @property
    def state(self) -> str:
        if not self.points:
            return 'unavailable'
        if self.flags or len(self.points) < MIN_FIELD_CASTS:
            return 'incomplete'
        return 'ready'

    def document(self):
        return {
            'window': self.window, 'state': self.state, 'observed': self.observed,
            'points': [point.document() for point in self.points],
            'excluded': [{'cast': cast, 'bands': bands} for cast, bands in self.flags.items()],
            'statistics': {name: asdict(getattr(self, name)) for name in ('shallow', 'deep', 'gradient')},
        }
