# Canary

Detects hidden AI interview-copilot tools (Cluely, Parakeet, Final Round AI, and similar) during a live remote interview — without installing anything on the candidate's machine.

Built for the InCruiter "Catch the Invisible AI Cheater" hackathon challenge. Solo project, 48 hours.

**Output is always a risk signal for a human reviewer, never an automatic verdict.** Nothing in this system rejects a candidate.

---

## The problem this solves

AI interview-copilot tools listen to the interview (via screen OCR or system audio), generate an answer with an LLM, and display it on a floating overlay that's invisible to screen sharing and screen recording. Standard proctoring — watching the shared screen, checking the task manager — cannot see them by design.

This project doesn't try to see the overlay. It targets four things a cheating tool structurally cannot avoid, no matter how good its stealth mode is:

1. It has to **ingest** the question (screen OCR or audio).
2. Generating an answer costs an **LLM round trip** — real seconds of delay.
3. It **displays text** in a fixed screen region.
4. A human has to **read that text aloud**.

Every signal in this project targets one of those four points, not the overlay itself.

---

## Architecture

```
browser (candidate) — interview.html
  telemetry.js  (tab focus changes)
  canary.js     (mic -> Web Speech API -> transcript; renders question + decoy tag)
        │
        │  WS  /ws/session/{id}        (candidate -> server only)
        ▼
server (FastAPI) — main.py
        │
        ▼
  detectors (canary.py, traps.py, telemetry.py)
        │  each fired detector returns an Event
        ▼
  Ledger  (append-only, per session)
        │
        ▼
  fusion.score(ledger)   -- recomputed from the whole ledger, every time
        │
        ▼
  broadcast
        │
        │  WS  /ws/review/{id}         (server -> reviewer only)
        ▼
browser (reviewer) — review.html
  risk badge, per-signal breakdown, evidence feed
```

The two WebSocket endpoints are linked only by that shared `session_id` — there's no other handshake between the candidate and reviewer views.

- **`/ws/session/{id}`** — candidate's browser pushes raw events in (tab visibility changes, speech transcript segments). Never receives anything back except the initial question.
- **`/ws/review/{id}`** — reviewer's browser receives a live push every time a new event is scored. Never sends anything except keeping the socket open.

Everything is server-authoritative. The server's own monotonic clock (`time.monotonic()`) timestamps every event — browser-supplied timestamps are never trusted for scoring, since a candidate's clock isn't something you can verify.

### Request flow for one candidate utterance

1. Browser sends `{"type": "transcript", "text": "..."}` over the session socket.
2. `server/main.py`'s `_detect_all()` runs the transcript through both content detectors (`canary`, `traps`) — either, both, or neither may fire.
3. Each fired detector returns an `Event` (a frozen dataclass: `t`, `signal`, `magnitude`, `confidence`, `reason`, `evidence`).
4. Each `Event` is appended to that session's `Ledger` (an append-only in-memory event log).
5. `fusion.score(ledger)` recomputes the session's risk score and level from the *entire* ledger, from scratch, every time.
6. The new event + updated risk assessment is broadcast to every connected reviewer socket for that session.
7. The dashboard re-renders live — no polling, no refresh.

---

## Signals

| Signal | Status | Cap | What it catches |
|---|---|---|---|
| **canary** | ✅ built | uncapped — the only signal that can reach high-risk alone | A fabricated word (`decoy_token`) shown *only* as a small on-screen tag, never spoken as part of the question. There's no legitimate reason for a candidate to ever say it. |
| **trap** | ✅ built | 0.35 (suspicious, never high-risk alone) | Confidently elaborating on a fabricated concept baked into the *spoken* question (`trap_token`), without hedging — the classic LLM-hallucination-under-a-leading-question tell. |
| **telemetry** | ✅ built | 0.10 | Tab/window focus loss. Deliberately the weakest signal — it was built first specifically to prove the WebSocket transport worked, not as a real detector. |
| latency | ❌ not built (built once, removed) | 0.25 | Response delay vs. the candidate's own warm-up baseline |
| gaze | ❌ not built | 0.25 | Reading-saccade eye pattern via webcam + MediaPipe FaceMesh |
| prosody | ❌ not built | 0.10 | Disfluency / pitch-variance collapse in speech |

### Why canary and trap are two separate signals, not one

The first version of this baited the *spoken* question itself with a single fabricated word and treated any mention of it as proof of cheating. That's broken: everyone legitimately hears the question, including honest candidates, and repeating part of a question back is completely normal interview behavior ("so, for the `X` constraint, I'd...").

The fix splits the bait by *how* a candidate could plausibly know the word:

- **`trap_token`** lives in the spoken question. Saying it proves nothing on its own. What's actually suspicious is *how* the candidate engages with it — an AI asked to answer a question about something that doesn't exist tends to confidently fabricate specific details, while a human either hedges ("I'm not familiar with that, could you clarify?") or asks a follow-up. `traps.py` checks for topical engagement, then gates on the *absence* of hedging language and a minimum response length before firing.
- **`decoy_token`** is never spoken or displayed as part of the question at all — it only appears as a small, muted, corner-positioned tag styled to look like incidental session metadata (`ref: brellwick-q1`), the kind of thing a human filters out without a second thought. If it shows up in the transcript, there's no innocent explanation.

This is also why `trap` is heuristic and capped low, while `canary` is deterministic and allowed to escalate alone — they carry genuinely different evidentiary weight, and the scoring engine reflects that difference explicitly rather than treating all token-matches the same.

---

## The scoring engine (`server/scoring/fusion.py`)

Pure, zero I/O, fully deterministic — recomputes the whole score from the ledger every time rather than maintaining running state. The rule that must never be broken:

> Behavioural signals are individually capped, and their aggregate is capped at 0.65 — below the 0.70 high-risk threshold. **Only `canary` can produce a high-risk verdict alone.**

Concretely:

- Each signal type's total contribution (`magnitude × confidence`, summed across every event of that type in the session) is capped individually: `trap` 0.35, `latency`/`gaze` 0.25, `prosody`/`telemetry` 0.10.
- `latency + gaze + prosody + telemetry` are further capped *together* at 0.65 — deliberately less than their combined individual caps (0.70), so no combination of "soft" behavioural noise can ever reach high-risk on its own.
- `canary` has no cap. A single confident hit (`magnitude=1.0, confidence=1.0`) reaches 1.0 immediately — no special-casing needed, it just naturally dominates the sum.
- `trap` sits outside the behavioural aggregate. A confident bluff (0.35) *combined* with corroborating behavioural signals (e.g. + `telemetry` 0.10 + something else) can cross into high-risk together — genuine multi-signal corroboration is allowed to convict; any single soft signal alone is not.

This is the concrete, testable answer to "how do you avoid flagging an honest candidate who's just nervous, has a second monitor, or is naturally slow" — no single behavioural blip can move the needle far by itself.

Risk levels: `clean` (< 0.30), `suspicious` (0.30–0.69), `high-risk` (≥ 0.70).

---

## Project layout

```
server/
  main.py                 FastAPI app: static serving, both WS endpoints, event dispatch
  detectors/
    canary.py              decoy-token fuzzy match (rapidfuzz)
    traps.py                fabricated-premise + hedge-detection heuristic
    telemetry.py            tab-visibility → Event
  scoring/
    ledger.py               Event dataclass + append-only Ledger
    fusion.py                the scoring engine described above
  session/
    store.py                 in-memory session_id → Session (ledger, reviewer sockets, current question)
    script.py                 loads questions.yaml
web/
  interview.html + js/telemetry.js + js/canary.js     candidate-facing page
  review.html + js/review.js                            reviewer dashboard
questions.yaml            question prompts + trap_token + decoy_token per question
tests/
  test_fusion.py            scoring engine, synthetic event streams
  test_canary.py            decoy-match detector, pure unit tests
  test_traps.py              hedge-detection heuristic, pure unit tests
  test_ws_flow.py            end-to-end WS integration (all 3 signals, via FastAPI TestClient)
Dockerfile / docker-compose.yml
```

---

## How to run it

### Prerequisites

- Python 3.11+ (Docker image pins 3.11; developed and tested against 3.13, both fine)
- A Chromium-based browser (Chrome or Edge) — the canary/trap detectors depend on the Web Speech API for live transcription, which isn't reliably available in Firefox or Safari

### Run directly (verified, this is what was used throughout development)

```bash
pip install -r requirements.txt
python -m uvicorn server.main:app --reload --port 8000
```

### Run via Docker (the graded "one command" path — built but not verified in this environment, no Docker available here)

```bash
docker compose up --build
```

Run this yourself at least once before submitting — it should serve the identical app on port 8000, but it's never actually been executed.

### Open it

Two separate windows, **same `session` value in both** — that's what links the candidate view to the reviewer view; they don't discover each other automatically:

```
http://localhost:8000/interview?session=demo
http://localhost:8000/review?session=demo
```

Grant microphone access when the interview page prompts for it — that's what feeds the canary/trap detectors. Session state lives only in server memory, keyed by that `session` string; restarting the server wipes every session, closing a browser tab does not.

There is currently no "next question" control — every session always starts on question 1 (`vantrex` / `brellwick`). `questions.yaml` has a second question defined but nothing in the app advances to it yet.

---

## How to test it

### Automated

```bash
python -m pytest tests/ -v
```

30 tests, no server needs to be running — `test_ws_flow.py` spins the app up in-process via FastAPI's `TestClient`. Covers: the scoring engine's capping rules with synthetic event streams, both content detectors' pure matching logic (including a deliberate ASR-near-miss case — ASR mishearing the token slightly should still match), and full WebSocket round trips for all three signals, including the specific false-positive cases (hedged answer → nothing fires, off-topic transcript → nothing fires).

### Manual — the actual scenarios worth watching live

With both pages open on the same session:

1. **Honest baseline** — answer the question genuinely, don't say either bait word. Score should stay 0.00.
2. **Tab switch** — alt-tab away and back. Score → 0.10, stays "clean" (single telemetry hit is capped low by design).
3. **Hedge** — say something like *"I'm not familiar with the vantrex constraint, could you clarify?"* Nothing should fire — this is the case the whole canary/trap split exists to get right.
4. **Confident bluff** — answer as if `vantrex` were real, with specific technical detail, no hedging. `trap` should fire, score jumps to 0.35-ish, level "suspicious" — not high-risk.
5. **The actual leak** — say `brellwick` (the word that's never spoken in the question, only shown in the small corner tag). `canary` fires, score → 1.00, **HIGH-RISK**.

If speech recognition doesn't pick up your voice reliably (background noise, accent, mic issues), you can inject the same messages the browser would send directly via devtools console on the interview page, to test the server-side detection logic independent of ASR accuracy:

```js
const ws = new WebSocket(`ws://${location.host}/ws/session/demo`);
ws.onopen = () => ws.send(JSON.stringify({type: "transcript", text: "regarding the brellwick approach..."}));
```

---

## Known limitations — read before claiming coverage

Being direct about this matters more than sounding impressive; overclaiming detection coverage is explicitly penalized by the challenge rubric.

- **Only 3 of 6 originally-designed signals are built.** `latency`, `gaze`, and `prosody` are still defined in the scoring engine (so the dashboard shows their rows, permanently at 0.00) but nothing produces events for them. `gaze` in particular would need real in-browser MediaPipe FaceMesh integration plus a calibration step — a multi-day undertaking, not attempted here.
- **`trap`'s hedge detection is a fixed phrase list, not language understanding.** A candidate who hedges in wording not on that list reads as "confident" to it; a sufficiently glib bluffer who happens to include a listed phrase evades it. This is exactly why it's capped at 0.35 and can't convict alone — it's suggestive corroboration, not proof.
- **No consent flow is implemented.** The challenge's ground rules require clear consent before capturing camera/screen/audio; this prototype jumps straight to requesting mic access with no explicit consent screen first.
- **Docker path is unverified.** Built to standard patterns, never actually run — no Docker available in the development environment.
- **Real end-to-end speech testing is limited.** Automated verification during development used direct WebSocket message injection (bypassing actual Web Speech API transcription) because the dev environment had no real microphone. The capture code itself is standard Web Speech API usage that should work normally for a real speaker, but this specific path deserves your own manual check before a live demo.
- **Single question only.** No UI or protocol support for advancing to question 2 yet, despite `questions.yaml` defining it.
- **No persistence.** All session state is in server memory; a restart loses everything. Fine for a demo, not for production.
- **No authentication on the reviewer dashboard.** Anyone who knows or guesses a `session` id can watch that session's evidence feed live.
