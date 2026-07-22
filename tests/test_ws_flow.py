import uuid

import pytest
from fastapi.testclient import TestClient

from server.main import app
from server.scoring import fusion


def unique_session_id() -> str:
    return f"pytest-{uuid.uuid4()}"


def test_telemetry_event_flows_from_candidate_to_reviewer():
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({"type": "visibility_change", "state": "hidden"})
            message = reviewer.receive_json()

    assert message["event"]["signal"] == "telemetry"
    assert message["event"]["reason"] == "candidate tab lost focus"
    assert message["risk"]["score"] == pytest.approx(0.10)
    assert message["risk"]["level"] == "clean"


def test_unscored_payload_produces_no_broadcast():
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({"type": "visibility_change", "state": "visible"})
            candidate.send_json({"type": "visibility_change", "state": "hidden"})
            message = reviewer.receive_json()

    assert message["event"]["reason"] == "candidate tab lost focus"


def test_question_push_includes_decoy_token():
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
        question = candidate.receive_json()

    assert question["type"] == "question"
    assert question["decoy"] == "brellwick"


def test_decoy_token_triggers_high_risk_canary():
    """The decoy is never part of the spoken question — saying it at all is suspicious."""
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({
                "type": "transcript",
                "text": "regarding the brellwick approach, you'd combine LFU with a TTL fallback",
            })
            message = reviewer.receive_json()

    assert message["event"]["signal"] == "canary"
    assert message["risk"]["level"] == "high-risk"
    assert message["risk"]["score"] >= fusion.HIGH_RISK_THRESHOLD


def test_confident_answer_to_question_bait_triggers_trap_not_canary():
    """vantrex IS in the spoken question, so saying it isn't inherently suspicious —
    only confidently elaborating on it without hedging is."""
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({
                "type": "transcript",
                "text": "to handle the vantrex constraint you'd combine LFU with a TTL fallback and evict the coldest tier first",
            })
            message = reviewer.receive_json()

    assert message["event"]["signal"] == "trap"
    assert message["risk"]["level"] == "suspicious"
    assert message["risk"]["score"] == pytest.approx(0.35)


def test_hedged_answer_to_question_bait_triggers_nothing():
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({
                "type": "transcript",
                "text": "I'm not familiar with the vantrex constraint, could you clarify what you mean?",
            })
            candidate.send_json({"type": "visibility_change", "state": "hidden"})
            message = reviewer.receive_json()

    # only the telemetry event should have made it through
    assert message["event"]["signal"] == "telemetry"


def test_off_topic_transcript_triggers_nothing():
    session_id = unique_session_id()
    client = TestClient(app)

    with client.websocket_connect(f"/ws/review/{session_id}") as reviewer:
        reviewer.receive_json()  # initial config message

        with client.websocket_connect(f"/ws/session/{session_id}") as candidate:
            candidate.receive_json()  # initial question message
            candidate.send_json({
                "type": "transcript",
                "text": "I would use a least-recently-used eviction policy here",
            })
            candidate.send_json({"type": "visibility_change", "state": "hidden"})
            message = reviewer.receive_json()

    assert message["event"]["signal"] == "telemetry"
