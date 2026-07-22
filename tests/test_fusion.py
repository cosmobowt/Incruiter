import pytest

from server.scoring.fusion import (
    BEHAVIOURAL_AGGREGATE_CAP,
    HIGH_RISK_THRESHOLD,
    RISK_CLEAN,
    RISK_HIGH_RISK,
    RISK_SUSPICIOUS,
    SIGNAL_CAPS,
    score,
)
from server.scoring.ledger import Event, Ledger


def make_ledger(*events: Event) -> Ledger:
    ledger = Ledger()
    for event in events:
        ledger.append(event)
    return ledger


def test_empty_session_is_clean():
    result = score(make_ledger())
    assert result.level == RISK_CLEAN
    assert result.score == 0.0


def test_confident_canary_hit_is_high_risk_alone():
    ledger = make_ledger(
        Event(t=12.0, signal="canary", magnitude=1.0, confidence=1.0,
              reason="planted token 'zephyr-9' spoken verbatim", evidence={"question_id": "q3"})
    )
    result = score(ledger)
    assert result.level == RISK_HIGH_RISK
    assert result.score >= HIGH_RISK_THRESHOLD


def test_weak_canary_hit_does_not_force_high_risk():
    ledger = make_ledger(
        Event(t=12.0, signal="canary", magnitude=0.4, confidence=0.5, reason="partial fuzzy match")
    )
    result = score(ledger)
    assert result.level != RISK_HIGH_RISK


def test_trap_alone_cannot_reach_high_risk():
    ledger = make_ledger(
        Event(t=5.0, signal="trap", magnitude=1.0, confidence=1.0, reason="confident answer to fabricated premise")
    )
    result = score(ledger)
    assert result.score == pytest.approx(SIGNAL_CAPS["trap"])
    assert result.level != RISK_HIGH_RISK


def test_all_behavioural_signals_maxed_stays_below_high_risk():
    ledger = make_ledger(
        Event(t=1.0, signal="latency", magnitude=1.0, confidence=1.0, reason="slow relative to baseline"),
        Event(t=2.0, signal="gaze", magnitude=1.0, confidence=1.0, reason="reading saccade pattern"),
        Event(t=3.0, signal="prosody", magnitude=1.0, confidence=1.0, reason="disfluency collapse"),
        Event(t=4.0, signal="telemetry", magnitude=1.0, confidence=1.0, reason="tab lost focus repeatedly"),
    )
    result = score(ledger)
    assert result.score == pytest.approx(BEHAVIOURAL_AGGREGATE_CAP)
    assert result.level == RISK_SUSPICIOUS
    assert result.score < HIGH_RISK_THRESHOLD


def test_repeated_events_of_one_signal_are_capped_not_summed():
    ledger = make_ledger(*[
        Event(t=float(i), signal="latency", magnitude=1.0, confidence=1.0, reason="slow response")
        for i in range(10)
    ])
    result = score(ledger)
    assert result.contributions["latency"] == pytest.approx(SIGNAL_CAPS["latency"])


def test_trap_plus_full_behavioural_can_combine_into_high_risk():
    ledger = make_ledger(
        Event(t=1.0, signal="trap", magnitude=1.0, confidence=1.0, reason="confident answer to fabricated premise"),
        Event(t=2.0, signal="latency", magnitude=1.0, confidence=1.0, reason="slow relative to baseline"),
        Event(t=3.0, signal="gaze", magnitude=1.0, confidence=1.0, reason="reading saccade pattern"),
        Event(t=4.0, signal="prosody", magnitude=1.0, confidence=1.0, reason="disfluency collapse"),
        Event(t=5.0, signal="telemetry", magnitude=1.0, confidence=1.0, reason="tab lost focus repeatedly"),
    )
    result = score(ledger)
    assert result.level == RISK_HIGH_RISK


def test_score_never_exceeds_one():
    ledger = make_ledger(
        Event(t=1.0, signal="canary", magnitude=1.0, confidence=1.0, reason="token match"),
        Event(t=2.0, signal="trap", magnitude=1.0, confidence=1.0, reason="fabricated premise"),
    )
    result = score(ledger)
    assert result.score <= 1.0


def test_event_rejects_unknown_signal():
    with pytest.raises(ValueError):
        Event(t=0.0, signal="not-a-real-signal", magnitude=0.5, confidence=0.5, reason="bogus")


def test_event_rejects_out_of_range_magnitude():
    with pytest.raises(ValueError):
        Event(t=0.0, signal="latency", magnitude=1.5, confidence=0.5, reason="bogus")
