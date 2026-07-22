import time

from fastapi import WebSocket

from server.scoring.ledger import Ledger
from server.session.script import load_questions


class Session:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.ledger = Ledger()
        self.reviewers: set[WebSocket] = set()
        self._started_at = time.monotonic()
        self.questions = load_questions()
        self.question_index = 0

    def elapsed(self) -> float:
        return time.monotonic() - self._started_at

    def current_question(self) -> dict:
        return self.questions[self.question_index]


class SessionStore:
    """In-memory session_id -> Session. Fine for a single-process demo."""

    def __init__(self):
        self._sessions: dict[str, Session] = {}

    def get_or_create(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            self._sessions[session_id] = Session(session_id)
        return self._sessions[session_id]
