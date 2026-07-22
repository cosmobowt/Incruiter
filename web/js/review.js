(function () {
  const params = new URLSearchParams(window.location.search);
  const sessionId = params.get("session") || "demo";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}/ws/review/${sessionId}`);

  const statusEl = document.getElementById("status");
  const scoreEl = document.getElementById("score");
  const badgeEl = document.getElementById("level-badge");
  const breakdownEl = document.getElementById("breakdown");
  const eventsEl = document.getElementById("events");
  const emptyStateEl = document.getElementById("empty-state");

  const SIGNAL_ORDER = ["canary", "trap", "latency", "gaze", "prosody", "telemetry"];
  let signalCaps = {};

  function renderBreakdown(contributions) {
    breakdownEl.innerHTML = "";
    for (const signal of SIGNAL_ORDER) {
      const value = (contributions && contributions[signal]) || 0;
      const cap = signalCaps[signal] || 1.0;
      const pct = Math.min(100, (value / cap) * 100);

      const row = document.createElement("div");
      row.className = "signal-row";
      row.innerHTML = `
        <span class="signal-name">${signal}</span>
        <span class="signal-bar-track"><span class="signal-bar-fill" style="width:${pct}%"></span></span>
        <span class="signal-value">${value.toFixed(2)}</span>
      `;
      breakdownEl.appendChild(row);
    }
  }

  ws.onopen = () => { statusEl.textContent = `Connected — session "${sessionId}"`; };
  ws.onclose = () => { statusEl.textContent = "Disconnected"; };

  ws.onmessage = (msg) => {
    const data = JSON.parse(msg.data);

    if (data.type === "config") {
      signalCaps = data.signal_caps;
      renderBreakdown({});
      return;
    }

    if (data.type === "update") {
      scoreEl.textContent = data.risk.score.toFixed(2);
      badgeEl.textContent = data.risk.level;
      badgeEl.className = `risk-badge ${data.risk.level}`;
      renderBreakdown(data.risk.contributions);

      if (emptyStateEl && emptyStateEl.isConnected) emptyStateEl.remove();

      const li = document.createElement("li");
      li.className = "event-card";
      const hasEvidence = data.event.evidence && Object.keys(data.event.evidence).length > 0;
      li.innerHTML = `
        <div class="event-head">
          <span class="event-signal">${data.event.signal}</span>
          <span class="event-time">t=${data.event.t.toFixed(1)}s</span>
        </div>
        <div class="event-reason"></div>
        ${hasEvidence ? '<div class="event-evidence"></div>' : ""}
      `;
      li.querySelector(".event-reason").textContent = data.event.reason;
      if (hasEvidence) {
        li.querySelector(".event-evidence").textContent = JSON.stringify(data.event.evidence);
      }
      eventsEl.prepend(li);
    }
  };
})();
