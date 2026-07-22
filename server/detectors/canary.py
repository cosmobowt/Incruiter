from rapidfuzz import fuzz

from server.scoring.ledger import Event

MATCH_THRESHOLD = 80  # rapidfuzz partial_ratio, 0..100


def detect(token: str, question_id: str, transcript_text: str, t: float) -> Event | None:
    """Pure: does transcript_text contain a fuzzy match of the planted token?"""
    if not token or not transcript_text:
        return None

    match_score = fuzz.partial_ratio(token.lower(), transcript_text.lower())
    if match_score < MATCH_THRESHOLD:
        return None

    return Event(
        t=t,
        signal="canary",
        magnitude=1.0,
        confidence=match_score / 100,
        reason=f"planted token '{token}' spoken verbatim",
        evidence={
            "question_id": question_id,
            "token": token,
            "transcript": transcript_text,
            "match_score": match_score,
        },
    )
