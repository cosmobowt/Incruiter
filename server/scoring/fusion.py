from dataclasses import dataclass

from .ledger import Ledger

# Per-signal-type ceiling on total contribution within a session.
# `canary` has no ceiling here: a planted-token match is deterministic
# proof and is the only signal allowed to carry the score past
# HIGH_RISK_THRESHOLD on its own.
SIGNAL_CAPS = {
    "trap": 0.35,
    "latency": 0.25,
    "gaze": 0.25,
    "prosody": 0.10,
    "telemetry": 0.10,
}

BEHAVIOURAL_SIGNALS = ("latency", "gaze", "prosody", "telemetry")
BEHAVIOURAL_AGGREGATE_CAP = 0.65  # stays below HIGH_RISK_THRESHOLD by design

HIGH_RISK_THRESHOLD = 0.70
SUSPICIOUS_THRESHOLD = 0.30

RISK_CLEAN = "clean"
RISK_SUSPICIOUS = "suspicious"
RISK_HIGH_RISK = "high-risk"


@dataclass(frozen=True)
class RiskAssessment:
    score: float
    level: str
    contributions: dict[str, float]


def _capped_contribution(events, cap: float | None) -> float:
    total = sum(e.magnitude * e.confidence for e in events)
    return total if cap is None else min(total, cap)


def score(ledger: Ledger) -> RiskAssessment:
    contributions: dict[str, float] = {}

    canary_total = _capped_contribution(ledger.by_signal("canary"), None)
    contributions["canary"] = canary_total

    trap_total = _capped_contribution(ledger.by_signal("trap"), SIGNAL_CAPS["trap"])
    contributions["trap"] = trap_total

    behavioural_raw = 0.0
    for signal in BEHAVIOURAL_SIGNALS:
        capped = _capped_contribution(ledger.by_signal(signal), SIGNAL_CAPS[signal])
        contributions[signal] = capped
        behavioural_raw += capped
    behavioural_total = min(behavioural_raw, BEHAVIOURAL_AGGREGATE_CAP)

    total = min(1.0, canary_total + trap_total + behavioural_total)

    if total >= HIGH_RISK_THRESHOLD:
        level = RISK_HIGH_RISK
    elif total >= SUSPICIOUS_THRESHOLD:
        level = RISK_SUSPICIOUS
    else:
        level = RISK_CLEAN

    return RiskAssessment(score=total, level=level, contributions=contributions)
