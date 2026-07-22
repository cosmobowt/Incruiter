from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from server.detectors import canary as canary_detector
from server.detectors import telemetry as telemetry_detector
from server.detectors import traps as trap_detector
from server.scoring import fusion
from server.scoring.ledger import Event
from server.session.store import Session, SessionStore

app = FastAPI()
store = SessionStore()


def _redirect_preserving_query(request: Request, path: str) -> RedirectResponse:
    suffix = f"?{request.query_params}" if request.query_params else ""
    return RedirectResponse(f"{path}{suffix}")


@app.get("/")
def root(request: Request):
    return _redirect_preserving_query(request, "/interview")


@app.get("/interview")
def interview_page(request: Request):
    return _redirect_preserving_query(request, "/static/interview.html")


@app.get("/review")
def review_page(request: Request):
    return _redirect_preserving_query(request, "/static/review.html")


async def broadcast(session: Session, payload: dict) -> None:
    dead = []
    for ws in session.reviewers:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        session.reviewers.discard(ws)


def _detect_all(raw: dict, session: Session) -> list[Event]:
    kind = raw.get("type")
    t = session.elapsed()

    if kind == "visibility_change":
        event = telemetry_detector.detect(raw, t)
        return [event] if event else []

    if kind == "transcript":
        question = session.current_question()
        text = raw.get("text", "")
        events = []

        decoy_event = canary_detector.detect(
            token=question["decoy_token"],
            question_id=question["id"],
            transcript_text=text,
            t=t,
        )
        if decoy_event:
            events.append(decoy_event)

        trap_event = trap_detector.detect(
            token=question["trap_token"],
            question_id=question["id"],
            transcript_text=text,
            t=t,
        )
        if trap_event:
            events.append(trap_event)

        return events

    return []


@app.websocket("/ws/session/{session_id}")
async def ws_session(websocket: WebSocket, session_id: str):
    await websocket.accept()
    session = store.get_or_create(session_id)

    question = session.current_question()
    await websocket.send_json({
        "type": "question",
        "id": question["id"],
        "prompt": question["prompt"],
        "decoy": question["decoy_token"],
    })

    try:
        while True:
            raw = await websocket.receive_json()
            for event in _detect_all(raw, session):
                session.ledger.append(event)
                assessment = fusion.score(session.ledger)
                await broadcast(session, {
                    "type": "update",
                    "event": {
                        "t": event.t,
                        "signal": event.signal,
                        "magnitude": event.magnitude,
                        "confidence": event.confidence,
                        "reason": event.reason,
                        "evidence": event.evidence,
                    },
                    "risk": {
                        "score": assessment.score,
                        "level": assessment.level,
                        "contributions": assessment.contributions,
                    },
                })
    except WebSocketDisconnect:
        pass


@app.websocket("/ws/review/{session_id}")
async def ws_review(websocket: WebSocket, session_id: str):
    await websocket.accept()
    session = store.get_or_create(session_id)
    session.reviewers.add(websocket)

    await websocket.send_json({
        "type": "config",
        "signal_caps": {**fusion.SIGNAL_CAPS, "canary": 1.0},
        "high_risk_threshold": fusion.HIGH_RISK_THRESHOLD,
        "suspicious_threshold": fusion.SUSPICIOUS_THRESHOLD,
    })

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        session.reviewers.discard(websocket)


app.mount("/static", StaticFiles(directory="web"), name="static")
