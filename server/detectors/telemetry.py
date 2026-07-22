from server.scoring.ledger import Event

# Contribution deliberately exceeds the telemetry cap (fusion.SIGNAL_CAPS) so
# the fusion engine's per-signal capping is what limits it, not this value.
TAB_HIDDEN_MAGNITUDE = 0.4


def detect(raw: dict, t: float) -> Event | None:
    """Pure: raw browser telemetry payload -> Event, or None if not scorable."""
    if raw.get("type") == "visibility_change" and raw.get("state") == "hidden":
        return Event(
            t=t,
            signal="telemetry",
            magnitude=TAB_HIDDEN_MAGNITUDE,
            confidence=1.0,
            reason="candidate tab lost focus",
            evidence={"type": "visibility_change", "state": "hidden"},
        )
    return None
