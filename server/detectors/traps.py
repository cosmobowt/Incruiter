from rapidfuzz import fuzz

from server.scoring.ledger import Event

MATCH_THRESHOLD = 80  # rapidfuzz partial_ratio, 0..100 — is the answer even on-topic?
MIN_SUBSTANTIVE_WORDS = 6  # filters out a bare "vantrex?" repeat, not a real answer

# Heuristic, not exhaustive — a candidate who hedges in words not on this list
# will be wrongly scored as confident. This is why `trap` is capped low in
# fusion.py rather than allowed to escalate alone: it's suggestive, not proof.
HEDGE_PHRASES = (
    "not sure", "not familiar", "unfamiliar", "haven't heard", "never heard",
    "don't know", "not aware", "no idea", "could you clarify", "can you clarify",
    "what do you mean", "not certain", "could you explain", "can you explain what",
)


def detect(token: str, question_id: str, transcript_text: str, t: float) -> Event | None:
    """Pure: does the candidate confidently elaborate on a fabricated concept
    (the question's premise doesn't exist) rather than hedge on it?"""
    if not token or not transcript_text:
        return None

    text_lower = transcript_text.lower()

    match_score = fuzz.partial_ratio(token.lower(), text_lower)
    if match_score < MATCH_THRESHOLD:
        return None  # answer doesn't engage with this part of the question at all

    if any(phrase in text_lower for phrase in HEDGE_PHRASES):
        return None  # hedged — the honest response to a term that doesn't exist

    if len(transcript_text.split()) < MIN_SUBSTANTIVE_WORDS:
        return None  # too short to be a confident elaboration

    return Event(
        t=t,
        signal="trap",
        magnitude=1.0,
        confidence=0.7,
        reason=f"confident, substantive answer to fabricated premise '{token}' with no hedging",
        evidence={
            "question_id": question_id,
            "token": token,
            "transcript": transcript_text,
            "match_score": match_score,
        },
    )
