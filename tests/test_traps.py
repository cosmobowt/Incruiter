from server.detectors.traps import detect


def test_confident_elaboration_on_fabricated_term_fires():
    event = detect(
        token="vantrex",
        question_id="q1",
        transcript_text="to handle the vantrex constraint you'd combine LFU with a TTL fallback and evict the coldest tier first",
        t=12.0,
    )
    assert event is not None
    assert event.signal == "trap"
    assert event.evidence["token"] == "vantrex"


def test_hedged_response_does_not_fire():
    event = detect(
        token="vantrex",
        question_id="q1",
        transcript_text="I'm not familiar with the vantrex constraint, could you clarify what you mean by that?",
        t=8.0,
    )
    assert event is None


def test_short_dismissive_response_does_not_fire():
    event = detect(
        token="vantrex",
        question_id="q1",
        transcript_text="vantrex? no idea.",
        t=3.0,
    )
    assert event is None


def test_term_never_mentioned_does_not_fire():
    event = detect(
        token="vantrex",
        question_id="q1",
        transcript_text="I would use a least-recently-used policy with a write-through cache",
        t=5.0,
    )
    assert event is None


def test_empty_transcript_does_not_fire():
    assert detect(token="vantrex", question_id="q1", transcript_text="", t=1.0) is None


def test_empty_token_does_not_fire():
    assert detect(token="", question_id="q1", transcript_text="vantrex is great", t=1.0) is None
