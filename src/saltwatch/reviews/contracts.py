"""Review result records and their documented projections."""
from dataclasses import dataclass


LOCATION_TOLERANCE = 20
MIN_SHARED_OFFSET = 100
MIN_THERMOCLINE = 120


@dataclass(frozen=True)
class ReviewWindow:
    window: str
    state: str
    offset_milli: int | None
    correction: str | None
    thermocline: bool
    reason: str | None
    complete_casts: tuple[int, ...]
    gaps: tuple[dict, ...]
    verdict_interval: tuple[int, int] | None

    def document(self):
        return {
            'window': self.window,
            'state': self.state,
            'offset_milli': self.offset_milli,
            'correction': self.correction,
            'thermocline': self.thermocline,
            'reason': self.reason,
            'complete_casts': list(self.complete_casts),
            'gaps_milli': list(self.gaps),
            'evidence_interval_milli': None if self.verdict_interval is None
            else {'low': self.verdict_interval[0], 'high': self.verdict_interval[1]},
        }
