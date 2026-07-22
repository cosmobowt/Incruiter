from dataclasses import dataclass, field


SIGNAL_IDS = frozenset({"canary", "trap", "latency", "gaze", "prosody", "telemetry"})


@dataclass(frozen=True)
class Event:
    t: float          # seconds since session start, server clock
    signal: str       # one of SIGNAL_IDS
    magnitude: float  # 0..1
    confidence: float # 0..1
    reason: str       # human-readable, rendered in the dashboard
    evidence: dict = field(default_factory=dict)  # clip range, transcript span, question id

    def __post_init__(self):
        if self.signal not in SIGNAL_IDS:
            raise ValueError(f"unknown signal id: {self.signal!r}")
        if not 0.0 <= self.magnitude <= 1.0:
            raise ValueError(f"magnitude out of range: {self.magnitude!r}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"confidence out of range: {self.confidence!r}")


class Ledger:
    """Append-only timeline of Events for one interview session."""

    def __init__(self):
        self._events: list[Event] = []

    def append(self, event: Event) -> None:
        self._events.append(event)

    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    def by_signal(self, signal: str) -> tuple[Event, ...]:
        return tuple(e for e in self._events if e.signal == signal)

    def __len__(self) -> int:
        return len(self._events)
