(function () {
  const params = new URLSearchParams(window.location.search);
  const sessionId = params.get("session") || "demo";

  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}/ws/session/${sessionId}`);

  const statusEl = document.getElementById("status");

  ws.onopen = () => {
    statusEl.textContent = `Connected — session "${sessionId}"`;
  };
  ws.onclose = () => {
    statusEl.textContent = "Disconnected";
  };

  document.addEventListener("visibilitychange", () => {
    if (ws.readyState !== WebSocket.OPEN) return;
    if (!document.hidden) return;
    ws.send(JSON.stringify({ type: "visibility_change", state: "hidden" }));
  });
})();
