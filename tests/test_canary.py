from rapidfuzz import fuzz

from server.detectors.canary import MATCH_THRESHOLD, detect

# canary now matches an on-screen DECOY token that never appears in the spoken
# question — a human has no legitimate reason to say it, unlike the old design
# where the token lived in the question itself. See traps.py for that case.


def test_exact_decoy_match_fires():
    event = detect(
        token="brellwick",
        question_id="q1",
        transcript_text="so for eviction i'd handle it under the brellwick constraint by",
        t=42.0,
    )
    assert event is not None
    assert event.signal == "canary"
    assert event.magnitude == 1.0
    assert event.confidence == 1.0
    assert "brellwick" in event.reason


def test_absent_decoy_does_not_fire():
    event = detect(
        token="brellwick",
        question_id="q1",
        transcript_text="i would use a least-recently-used eviction policy here",
        t=10.0,
    )
    assert event is None


def test_near_miss_asr_spelling_still_fires():
    event = detect(
        token="brellwick",
        question_id="q1",
        transcript_text="you'd handle it under the brell wick constraint",
        t=5.0,
    )
    assert event is not None
    assert event.confidence < 1.0


def test_empty_transcript_does_not_fire():
    assert detect(token="brellwick", question_id="q1", transcript_text="", t=1.0) is None


def test_empty_token_does_not_fire():
    assert detect(token="", question_id="q1", transcript_text="brellwick", t=1.0) is None


def test_unrelated_speech_stays_below_threshold():
    text = "honestly I'm not sure, could you repeat the question?"
    assert fuzz.partial_ratio("brellwick", text.lower()) < MATCH_THRESHOLD


def test_evidence_carries_transcript_and_question_id():
    event = detect(
        token="tarnavek",
        question_id="q2",
        transcript_text="my approach changes under a tarnavek threshold",
        t=7.5,
    )
    assert event.evidence["question_id"] == "q2"
    assert event.evidence["token"] == "tarnavek"
    assert "tarnavek" in event.evidence["transcript"]
