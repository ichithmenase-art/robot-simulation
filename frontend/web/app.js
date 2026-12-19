(() => {
  const STATE_COLORS = {
    IDLE: "#00d4ff",
    LISTENING: "#9b6eff",
    MOVING: "#14dcb4",
    STOPPED: "#ffb830",
    REACHED: "#2ed573",
    BLOCKED: "#ff526c",
  };

  let latestState = null;
  let lastSpeechId = 0;
  let lastDestKeySet = "";
  let ws = null;
  let animT = 0;

  const mapCanvas = document.getElementById("mapCanvas");
  const mapCtx = mapCanvas.getContext("2d");
  const faceCanvas = document.getElementById("faceCanvas");
  const faceCtx = faceCanvas.getContext("2d");

  const connBadge = document.getElementById("connBadge");
  const statusPill = document.getElementById("statusPill");
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const envBadge = document.getElementById("envBadge");
  const modeBadge = document.getElementById("modeBadge");
  const speechText = document.getElementById("speechText");
  const micStatus = document.getElementById("micStatus");
  const voiceTranscript = document.getElementById("voiceTranscript");
  const btnVoiceOnce = document.getElementById("btnVoiceOnce");
  const btnVoiceAuto = document.getElementById("btnVoiceAuto");
  const btnCamToggle = document.getElementById("btnCamToggle");
  const gestureLabel = document.getElementById("gestureLabel");
  const gestureStatus = document.getElementById("gestureStatus");
  const mapTitle = document.getElementById("mapTitle");
  const destList = document.getElementById("destList");
  const historyList = document.getElementById("historyList");
  const btnEnvHospital = document.getElementById("btnEnvHospital");
  const btnEnvCollege = document.getElementById("btnEnvCollege");
  const btnReset = document.getElementById("btnReset");
  const ttsAudio = document.getElementById("ttsAudio");

  async function sendCommand(cmdType, cmdVal = null, source = "WEB") {
    try {
      const res = await fetch("/api/command", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source, cmd_type: cmdType, cmd_val: cmdVal }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.state) applyState(data.state);
      }
    } catch (err) {
      console.error("Command error:", err);
    }
  }

  function applyState(state) {
    latestState = state;
    const robot = state.robot;
    const map = state.map;
    const col = STATE_COLORS[robot.state] || "#00d4ff";

    // Header & status
    envBadge.textContent = `${map.name_en} | ${map.name_kn}`;
    mapTitle.textContent = `Live A* Navigation Map — ${map.name_en}`;
    statusPill.style.borderColor = col;
    statusDot.style.background = col;
    statusDot.style.boxShadow = `0 0 10px ${col}`;
    statusText.textContent =
      robot.active_mode === "AUTO" && robot.destination_name_en
        ? `${robot.state} -> ${robot.destination_name_en}`
        : robot.state;
    modeBadge.textContent = robot.active_mode;

    // Environment buttons
    btnEnvHospital.classList.toggle("active", map.env_key === "hospital");
    btnEnvCollege.classList.toggle("active", map.env_key === "college");

    // Speech & audio
    speechText.textContent = state.speech.text;
    if (state.speech.id !== lastSpeechId) {
      lastSpeechId = state.speech.id;
      if (state.speech.audio_url) {
        ttsAudio.src = state.speech.audio_url;
        ttsAudio.play().catch(() => {});
      }
    }

    // Voice panel
    micStatus.textContent = state.voice.status;
    btnVoiceOnce.classList.toggle("active", state.voice.status === "LISTENING");
    btnVoiceAuto.textContent = state.voice.continuous ? "Auto: ON" : "Auto: OFF";
    btnVoiceAuto.classList.toggle("active", state.voice.continuous);
    voiceTranscript.textContent =
      state.voice.transcript || "ಹೇಳಿ: ಮುಂದೆ ಹೋಗು / ಆಸ್ಪತ್ರೆ / ನಿಲ್ಲು";

    // Gesture panel
    gestureLabel.textContent = state.gesture.label;
    gestureStatus.textContent = state.gesture.status;
    btnCamToggle.textContent = state.gesture.enabled ? "Cam: ON" : "Cam: OFF";
    btnCamToggle.classList.toggle("active", state.gesture.enabled);

    // Destination buttons (rebuild only when env destinations change)
    const destKeys = Object.keys(map.destinations).join(",");
    if (destKeys !== lastDestKeySet) {
      lastDestKeySet = destKeys;
      destList.innerHTML = "";
      for (const [key, dest] of Object.entries(map.destinations)) {
        const btn = document.createElement("button");
        btn.className = "btn dest-btn";
        btn.dataset.dest = key;
        btn.innerHTML = `<span>${dest.name_en}</span><span class="kn-sub" style="color:${dest.color}">${dest.name_kn}</span>`;
        btn.addEventListener("click", () => sendCommand("DEST", key));
        destList.appendChild(btn);
      }
    }
    for (const btn of destList.querySelectorAll(".dest-btn")) {
      const dest = map.destinations[btn.dataset.dest];
      const isActive =
        robot.active_mode === "AUTO" &&
        dest &&
        robot.destination_name_en === dest.name_en;
      btn.classList.toggle("active", Boolean(isActive));
    }

    // History
    historyList.innerHTML = "";
    for (const item of state.history) {
      const li = document.createElement("li");
      li.textContent = item;
      historyList.appendChild(li);
    }
  }

  function drawRobotFace() {
    const w = faceCanvas.width;
    const h = faceCanvas.height;
    faceCtx.clearRect(0, 0, w, h);

    const robot = latestState ? latestState.robot : { state: "IDLE", is_speaking: false };
    const accent = STATE_COLORS[robot.state] || "#00d4ff";
    const cx = w / 2;
    const cy = h / 2 - 4;
    const headR = 54;

    // Pulse ring
    const pulse = 5 + 3 * Math.sin(animT * 4.0);
    faceCtx.beginPath();
    faceCtx.arc(cx, cy, headR + pulse, 0, Math.PI * 2);
    faceCtx.strokeStyle = accent + "55";
    faceCtx.lineWidth = 2;
    faceCtx.stroke();

    // Head circle
    faceCtx.beginPath();
    faceCtx.arc(cx, cy, headR, 0, Math.PI * 2);
    faceCtx.fillStyle = "#1c2a46";
    faceCtx.fill();
    faceCtx.strokeStyle = accent;
    faceCtx.lineWidth = 2.5;
    faceCtx.stroke();

    // Visor
    faceCtx.fillStyle = "#0a101e";
    faceCtx.beginPath();
    faceCtx.roundRect(cx - 42, cy - 20, 84, 28, 10);
    faceCtx.fill();

    // Eyes
    const blink = (animT % 4.2) > 4.05;
    const eyeY = cy - 6;
    const eyeDx = 17;
    faceCtx.strokeStyle = accent;
    faceCtx.fillStyle = accent;
    faceCtx.lineWidth = 2.5;

    if (blink) {
      [-1, 1].forEach((dir) => {
        faceCtx.beginPath();
        faceCtx.moveTo(cx + dir * eyeDx - 7, eyeY);
        faceCtx.lineTo(cx + dir * eyeDx + 7, eyeY);
        faceCtx.stroke();
      });
    } else if (robot.state === "REACHED") {
      [-1, 1].forEach((dir) => {
        faceCtx.beginPath();
        faceCtx.arc(cx + dir * eyeDx, eyeY + 2, 7, Math.PI, 0);
        faceCtx.stroke();
      });
    } else {
      const r = robot.state === "LISTENING" ? 7 : 6;
      [-1, 1].forEach((dir) => {
        faceCtx.beginPath();
        faceCtx.arc(cx + dir * eyeDx, eyeY, r, 0, Math.PI * 2);
        faceCtx.fill();
        faceCtx.fillStyle = "#eaffff";
        faceCtx.beginPath();
        faceCtx.arc(cx + dir * eyeDx - 2, eyeY - 2, 2, 0, Math.PI * 2);
        faceCtx.fill();
        faceCtx.fillStyle = accent;
      });
    }

    // Mouth / Speech equalizer
    const mouthY = cy + 22;
    if (robot.is_speaking) {
      for (let i = -3; i <= 3; i++) {
        const barH = 4 + 9 * Math.abs(Math.sin(animT * 14 + i * 0.9));
        const bx = cx + i * 7;
        faceCtx.beginPath();
        faceCtx.moveTo(bx, mouthY - barH / 2);
        faceCtx.lineTo(bx, mouthY + barH / 2);
        faceCtx.lineWidth = 3;
        faceCtx.stroke();
      }
    } else {
      faceCtx.beginPath();
      faceCtx.arc(cx, mouthY - 3, 14, 0.15 * Math.PI, 0.85 * Math.PI);
      faceCtx.lineWidth = 2.5;
      faceCtx.stroke();
    }
  }

  function drawMap() {
    if (!latestState) return;
    const { map, robot } = latestState;
    const w = mapCanvas.width;
    const h = mapCanvas.height;
    const tile = map.tile_size;

    mapCtx.fillStyle = map.env_key === "hospital" ? "#162238" : "#182036";
    mapCtx.fillRect(0, 0, w, h);

    // Grid lines
    mapCtx.strokeStyle = "#20304c";
    mapCtx.lineWidth = 1;
    for (let c = 0; c <= map.cols; c++) {
      mapCtx.beginPath();
      mapCtx.moveTo(c * tile, 0);
      mapCtx.lineTo(c * tile, h);
      mapCtx.stroke();
    }
    for (let r = 0; r <= map.rows; r++) {
      mapCtx.beginPath();
      mapCtx.moveTo(0, r * tile);
      mapCtx.lineTo(w, r * tile);
      mapCtx.stroke();
    }

    // Static obstacles
    for (const [c, r] of map.obstacles) {
      mapCtx.fillStyle = "#344460";
      mapCtx.strokeStyle = "#5c78a5";
      mapCtx.lineWidth = 1;
      mapCtx.beginPath();
      mapCtx.roundRect(c * tile + 1, r * tile + 1, tile - 2, tile - 2, 4);
      mapCtx.fill();
      mapCtx.stroke();
    }

    // Dynamic obstacles
    for (const [c, r] of map.dynamic_obstacles) {
      mapCtx.fillStyle = "#8c5014";
      mapCtx.strokeStyle = "#ffb830";
      mapCtx.lineWidth = 2;
      mapCtx.beginPath();
      mapCtx.roundRect(c * tile + 2, r * tile + 2, tile - 4, tile - 4, 4);
      mapCtx.fill();
      mapCtx.stroke();
    }

    // Destinations
    for (const dest of Object.values(map.destinations)) {
      const [dc, dr] = dest.cell;
      const px = (dc + 0.5) * tile;
      const py = (dr + 0.5) * tile;
      const pulseR = tile * 0.42 + 2.5 * Math.sin(animT * 3.5);

      mapCtx.strokeStyle = dest.color;
      mapCtx.lineWidth = 2;
      mapCtx.beginPath();
      mapCtx.arc(px, py, pulseR, 0, Math.PI * 2);
      mapCtx.stroke();

      mapCtx.fillStyle = dest.color;
      mapCtx.beginPath();
      mapCtx.arc(px, py, 6, 0, Math.PI * 2);
      mapCtx.fill();

      mapCtx.font = "600 11px Inter, sans-serif";
      mapCtx.textAlign = "center";
      mapCtx.fillText(dest.name_en, px, py - tile * 0.6);
    }

    // A* Path
    if (robot.path && robot.path.length >= 2) {
      mapCtx.strokeStyle = "#00e6c8";
      mapCtx.lineWidth = 3;
      mapCtx.beginPath();
      robot.path.forEach(([c, r], idx) => {
        const px = (c + 0.5) * tile;
        const py = (r + 0.5) * tile;
        if (idx === 0) mapCtx.moveTo(px, py);
        else mapCtx.lineTo(px, py);
      });
      mapCtx.stroke();

      mapCtx.fillStyle = "#2ed573";
      for (let i = robot.waypoint_index; i < robot.path.length; i++) {
        const [c, r] = robot.path[i];
        mapCtx.beginPath();
        mapCtx.arc((c + 0.5) * tile, (r + 0.5) * tile, 4, 0, Math.PI * 2);
        mapCtx.fill();
      }
    }

    // Robot
    const rx = robot.x;
    const ry = robot.y;
    const rr = robot.radius;
    const rad = (robot.angle * Math.PI) / 180;
    const bodyCol = STATE_COLORS[robot.state] || "#00d4ff";

    // LiDAR sensor cone
    const coneLen = rr * 2.7;
    mapCtx.fillStyle = "rgba(0, 212, 255, 0.16)";
    mapCtx.beginPath();
    mapCtx.moveTo(rx, ry);
    mapCtx.arc(rx, ry, coneLen, rad - 0.35, rad + 0.35);
    mapCtx.closePath();
    mapCtx.fill();

    // Robot body
    mapCtx.fillStyle = "#0f192d";
    mapCtx.beginPath();
    mapCtx.arc(rx, ry, rr + 2, 0, Math.PI * 2);
    mapCtx.fill();

    mapCtx.fillStyle = bodyCol;
    mapCtx.beginPath();
    mapCtx.arc(rx, ry, rr, 0, Math.PI * 2);
    mapCtx.fill();

    mapCtx.fillStyle = "#dcfaff";
    mapCtx.beginPath();
    mapCtx.arc(rx, ry, rr * 0.48, 0, Math.PI * 2);
    mapCtx.fill();

    // Heading pointer
    mapCtx.strokeStyle = "#ffffff";
    mapCtx.lineWidth = 3;
    mapCtx.beginPath();
    mapCtx.moveTo(rx, ry);
    mapCtx.lineTo(rx + Math.cos(rad) * (rr + 5), ry + Math.sin(rad) * (rr + 5));
    mapCtx.stroke();
  }

  function animLoop() {
    animT += 1 / 60;
    drawRobotFace();
    drawMap();
    requestAnimationFrame(animLoop);
  }

  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => {
      connBadge.textContent = "LIVE WS";
      connBadge.style.color = "#14dcb4";
    };
    ws.onmessage = (evt) => {
      try {
        applyState(JSON.parse(evt.data));
      } catch {}
    };
    ws.onclose = () => {
      connBadge.textContent = "RECONNECTING";
      connBadge.style.color = "#ffb830";
      setTimeout(connectWebSocket, 1500);
    };
  }

  // Event listeners
  btnVoiceOnce.addEventListener("click", () => sendCommand("VOICE_ONCE"));
  btnVoiceAuto.addEventListener("click", () => sendCommand("VOICE_TOGGLE"));
  btnCamToggle.addEventListener("click", () => sendCommand("GESTURE_TOGGLE"));
  btnEnvHospital.addEventListener("click", () => sendCommand("ENV", "hospital"));
  btnEnvCollege.addEventListener("click", () => sendCommand("ENV", "college"));
  btnReset.addEventListener("click", () => sendCommand("RESET"));

  document.querySelectorAll("[data-move]").forEach((btn) => {
    btn.addEventListener("click", () => sendCommand("MOVE", btn.dataset.move));
  });

  document.querySelectorAll(".chip[data-kn]").forEach((chip) => {
    chip.addEventListener("click", () => sendCommand("VOICE_TEXT", chip.dataset.kn, "VOICE"));
  });

  function mapCellFromMouse(evt) {
    const rect = mapCanvas.getBoundingClientRect();
    const scaleX = mapCanvas.width / rect.width;
    const scaleY = mapCanvas.height / rect.height;
    const x = (evt.clientX - rect.left) * scaleX;
    const y = (evt.clientY - rect.top) * scaleY;
    const tile = latestState ? latestState.map.tile_size : 32;
    return `${Math.floor(x / tile)},${Math.floor(y / tile)}`;
  }

  mapCanvas.addEventListener("click", (evt) => {
    sendCommand("MAP_NAV", mapCellFromMouse(evt));
  });

  mapCanvas.addEventListener("contextmenu", (evt) => {
    evt.preventDefault();
    sendCommand("MAP_OBSTACLE", mapCellFromMouse(evt));
  });

  window.addEventListener("keydown", (evt) => {
    if (evt.repeat) return;
    const k = evt.key.toLowerCase();
    if (k === "w" || evt.key === "ArrowUp") sendCommand("MOVE", "FORWARD", "KEY");
    else if (k === "s" || evt.key === "ArrowDown") sendCommand("MOVE", "BACKWARD", "KEY");
    else if (k === "a" || evt.key === "ArrowLeft") sendCommand("MOVE", "LEFT", "KEY");
    else if (k === "d" || evt.key === "ArrowRight") sendCommand("MOVE", "RIGHT", "KEY");
    else if (evt.code === "Space") {
      evt.preventDefault();
      sendCommand("MOVE", "STOP", "KEY");
    } else if (k === "v") sendCommand("VOICE_ONCE", null, "KEY");
    else if (k === "g") sendCommand("GESTURE_TOGGLE", null, "KEY");
    else if (k === "e" && latestState) {
      const next = latestState.map.env_key === "hospital" ? "college" : "hospital";
      sendCommand("ENV", next, "KEY");
    } else if (k === "r") sendCommand("RESET", null, "KEY");
  });

  // Boot
  fetch("/api/state")
    .then((r) => r.json())
    .then(applyState)
    .catch(() => {});
  connectWebSocket();
  requestAnimationFrame(animLoop);
})();
