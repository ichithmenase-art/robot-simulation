(() => {
  const STATE_COLORS = {
    IDLE: "#00d4ff",
    NAVIGATING: "#14dcb4",
    PAUSED: "#ffb830",
    STOPPED: "#ff526c",
    REACHED: "#2ed573",
    BLOCKED: "#ff526c",
  };

  let state = null;
  let lastWpCount = 0;

  const canvas = document.getElementById("campusCanvas");
  const ctx = canvas.getContext("2d");
  const wpSelect = document.getElementById("wpSelect");
  const wpButtons = document.getElementById("wpButtons");
  const connBadge = document.getElementById("connBadge");
  const statusPill = document.getElementById("statusPill");
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const statusMsg = document.getElementById("statusMsg");
  const telePos = document.getElementById("telePos");
  const teleHeading = document.getElementById("teleHeading");
  const teleDist = document.getElementById("teleDist");
  const teleEta = document.getElementById("teleEta");
  const speedSlider = document.getElementById("speedSlider");
  const speedValue = document.getElementById("speedValue");

  async function sendAction(payload) {
    const res = await fetch("/api/campus/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.state) applyState(data.state);
    }
  }

  function worldToScreen(wx, wy, bounds) {
    const spanX = Math.max(1, bounds.max_x - bounds.min_x);
    const spanY = Math.max(1, bounds.max_y - bounds.min_y);
    const pad = 28;
    const scale = Math.min((canvas.width - pad * 2) / spanX, (canvas.height - pad * 2) / spanY);
    const ox = (canvas.width - spanX * scale) / 2;
    const oy = (canvas.height - spanY * scale) / 2;
    // +X is East (right), +Y is North (up -> smaller canvas Y)
    return [
      ox + (wx - bounds.min_x) * scale,
      canvas.height - oy - (wy - bounds.min_y) * scale,
      scale,
    ];
  }

  function screenToWorld(sx, sy, bounds) {
    const spanX = Math.max(1, bounds.max_x - bounds.min_x);
    const spanY = Math.max(1, bounds.max_y - bounds.min_y);
    const pad = 28;
    const scale = Math.min((canvas.width - pad * 2) / spanX, (canvas.height - pad * 2) / spanY);
    const ox = (canvas.width - spanX * scale) / 2;
    const oy = (canvas.height - spanY * scale) / 2;
    const wx = (sx - ox) / scale + bounds.min_x;
    const wy = (canvas.height - oy - sy) / scale + bounds.min_y;
    return [wx, wy];
  }

  function drawCampus() {
    if (!state) return;
    const { bounds, grounds, roads, buildings, waypoints, robot } = state;

    ctx.fillStyle = "#0b1220";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Grounds & Pitches
    for (const g of grounds) {
      ctx.beginPath();
      g.polygon.forEach(([x, y], i) => {
        const [sx, sy] = worldToScreen(x, y, bounds);
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.closePath();
      if (g.kind === "pitch") {
        ctx.fillStyle = "rgba(46, 213, 115, 0.16)";
        ctx.strokeStyle = "#2ed573";
      } else {
        ctx.fillStyle = "rgba(30, 48, 80, 0.25)";
        ctx.strokeStyle = "rgba(80, 120, 180, 0.4)";
      }
      ctx.lineWidth = 1.5;
      ctx.fill();
      ctx.stroke();
    }

    // Roads (highway=*)
    for (const r of roads) {
      ctx.beginPath();
      r.points.forEach(([x, y], i) => {
        const [sx, sy] = worldToScreen(x, y, bounds);
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.strokeStyle = r.highway === "secondary" ? "#64748b" : "#334155";
      ctx.lineWidth = r.highway === "secondary" ? 9 : r.highway === "service" ? 6 : 4;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.stroke();

      ctx.strokeStyle = "rgba(56, 189, 248, 0.35)";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    // Building footprints (solid obstacles)
    for (const b of buildings) {
      let sumX = 0, sumY = 0;
      ctx.beginPath();
      b.polygon.forEach(([x, y], i) => {
        const [sx, sy] = worldToScreen(x, y, bounds);
        sumX += sx;
        sumY += sy;
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.closePath();
      ctx.fillStyle = "rgba(255, 184, 48, 0.18)";
      ctx.strokeStyle = "#ffb830";
      ctx.lineWidth = 2;
      ctx.fill();
      ctx.stroke();

      const cx = sumX / b.polygon.length;
      const cy = sumY / b.polygon.length;
      ctx.fillStyle = "#fde68a";
      ctx.font = "600 11px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(b.name, cx, cy + 4);
    }

    // Planned A* path
    if (robot.path && robot.path.length >= 2) {
      ctx.beginPath();
      robot.path.forEach(([x, y], i) => {
        const [sx, sy] = worldToScreen(x, y, bounds);
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.strokeStyle = "#00ffd5";
      ctx.lineWidth = 4;
      ctx.stroke();
    }

    // Waypoints
    for (const [id, wp] of Object.entries(waypoints)) {
      const [sx, sy] = worldToScreen(wp.x, wp.y, bounds);
      const isDest = robot.dest_id === id;
      ctx.fillStyle = id === "main_gate" ? "#00d4ff" : isDest ? "#2ed573" : "#94a3b8";
      ctx.beginPath();
      ctx.arc(sx, sy, isDest ? 7 : 5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#eaf3ff";
      ctx.font = "600 10px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(wp.name, sx, sy - 10);
    }

    // Live Robot Marker
    const [rx, ry] = worldToScreen(robot.x, robot.y, bounds);
    const col = STATE_COLORS[robot.state] || "#00d4ff";
    // heading_deg: 90 = North (canvas -Y), 0 = East (canvas +X)
    const rad = (-robot.heading_deg * Math.PI) / 180;

    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.arc(rx, ry, 9, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(rx, ry);
    ctx.lineTo(rx + Math.cos(rad) * 16, ry + Math.sin(rad) * 16);
    ctx.stroke();

    // Compass indicator (North +Y)
    ctx.fillStyle = "rgba(15, 23, 42, 0.8)";
    ctx.fillRect(canvas.width - 68, 12, 54, 54);
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1;
    ctx.strokeRect(canvas.width - 68, 12, 54, 54);
    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 12px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("N (+Y)", canvas.width - 41, 30);
    ctx.fillText("E (+X)", canvas.width - 41, 52);
  }

  function applyState(s) {
    state = s;
    const robot = s.robot;
    const col = STATE_COLORS[robot.state] || "#00d4ff";

    statusPill.style.borderColor = col;
    statusDot.style.background = col;
    statusText.textContent = robot.state;
    statusMsg.textContent = robot.status_message;

    telePos.textContent = `(${robot.x}, ${robot.y})`;
    teleHeading.textContent = `${robot.heading_deg}°`;
    teleDist.textContent = `${robot.distance_remaining_m} m`;
    teleEta.textContent = `${robot.eta_sec} s`;

    const keys = Object.keys(s.waypoints);
    if (keys.length !== lastWpCount) {
      lastWpCount = keys.length;
      wpSelect.innerHTML = "";
      wpButtons.innerHTML = "";
      for (const [id, wp] of Object.entries(s.waypoints)) {
        const opt = document.createElement("option");
        opt.value = id;
        opt.textContent = `${wp.name} (${wp.name_kn})`;
        wpSelect.appendChild(opt);

        if (id !== "main_gate") {
          const btn = document.createElement("button");
          btn.className = "btn dest-btn";
          btn.innerHTML = `<span>${wp.name}</span><span class="kn-sub">${wp.name_kn}</span>`;
          btn.addEventListener("click", () => sendAction({ action: "waypoint", value: id }));
          wpButtons.appendChild(btn);
        }
      }
    }
    drawCampus();
  }

  document.getElementById("btnNavigate").addEventListener("click", () => {
    sendAction({ action: "waypoint", value: wpSelect.value });
  });
  document.getElementById("btnPause").addEventListener("click", () => sendAction({ action: "pause" }));
  document.getElementById("btnResume").addEventListener("click", () => sendAction({ action: "resume" }));
  document.getElementById("btnStop").addEventListener("click", () => sendAction({ action: "stop" }));
  document.getElementById("btnReset").addEventListener("click", () => sendAction({ action: "reset" }));

  speedSlider.addEventListener("input", () => {
    speedValue.textContent = `${Number(speedSlider.value).toFixed(1)} m/s`;
    sendAction({ action: "speed", value: speedSlider.value });
  });

  canvas.addEventListener("click", (evt) => {
    if (!state) return;
    const rect = canvas.getBoundingClientRect();
    const sx = ((evt.clientX - rect.left) * canvas.width) / rect.width;
    const sy = ((evt.clientY - rect.top) * canvas.height) / rect.height;
    const [wx, wy] = screenToWorld(sx, sy, state.bounds);
    sendAction({ action: "point", x: wx, y: wy });
  });

  function connectWS() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/campus`);
    ws.onopen = () => {
      connBadge.textContent = "LIVE WS";
      connBadge.style.color = "#14dcb4";
    };
    ws.onmessage = (evt) => {
      try { applyState(JSON.parse(evt.data)); } catch {}
    };
    ws.onclose = () => {
      connBadge.textContent = "RECONNECTING";
      setTimeout(connectWS, 1500);
    };
  }

  fetch("/api/campus/state").then((r) => r.json()).then(applyState).catch(() => {});
  connectWS();
})();
