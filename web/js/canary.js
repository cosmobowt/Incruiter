(function () {
  const params = new URLSearchParams(window.location.search);
  const sessionId = params.get("session") || "demo";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}/ws/session/${sessionId}`);

  const questionEl = document.getElementById("question");
  const decoyEl = document.getElementById("decoy-tag");

  ws.onmessage = (msg) => {
    const data = JSON.parse(msg.data);
    if (data.type === "question") {
      if (questionEl) questionEl.textContent = data.prompt;
      if (decoyEl && data.decoy) decoyEl.textContent = `ref: ${data.decoy}-${data.id}`;
    }
  };

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    console.warn("Web Speech API not supported in this browser; canary capture disabled.");
    return;
  }

  const recognizer = new SpeechRecognition();
  recognizer.continuous = true;
  recognizer.interimResults = false;
  recognizer.lang = "en-US";

  recognizer.onresult = (event) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      if (!result.isFinal) continue;
      const text = result[0].transcript;
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "transcript", text }));
      }
    }
  };

  recognizer.onend = () => {
    // Chrome stops continuous recognition after a period of silence; keep it running for the session.
    try {
      recognizer.start();
    } catch (e) {
      // already starting/started
    }
  };

  ws.onopen = () => {
    try {
      recognizer.start();
    } catch (e) {
      console.warn("speech recognition failed to start", e);
    }
  };
})();
