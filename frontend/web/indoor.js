(() => {
  const STATE_COLORS = {
    IDLE: "#00d4ff",
    NAVIGATING: "#14dcb4",
    PAUSED: "#ffb830",
    STOPPED: "#ff9f43",
    REACHED: "#2ed573",
    UNREACHABLE: "#ff526c",
  };

  let state = null;
  let lastBuildingId = "";
  let lastSpeechId = 0;
  let searchQuery = "";
  let animT = 0;

  const canvas = document.getElementById("indoorCanvas");
  const ctx = canvas.getContext("2d");

  const buildingSelect = document.getElementById("buildingSelect");
  const searchInput = document.getElementById("searchInput");
  const startSelect = document.getElementById("startSelect");
  const destSelect = document.getElementById("destSelect");
  const obsTypeSelect = document.getElementById("obsTypeSelect");
  const floorTabs = document.getElementById("floorTabs");
  const errorBanner = document.getElementById("errorBanner");

  const buildingBadge = document.getElementById("buildingBadge");
  const connBadge = document.getElementById("connBadge");
  const statusPill = document.getElementById("statusPill");
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const mapTitle = document.getElementById("mapTitle");

  const telePos = document.getElementById("telePos");
  const teleDest = document.getElementById("teleDest");
  const teleDist = document.getElementById("teleDist");
  const teleTime = document.getElementById("teleTime");
  const progressPct = document.getElementById("progressPct");
  const progressFill = document.getElementById("progressFill");
  const spokenEn = document.getElementById("spokenEn");
  const spokenKn = document.getElementById("spokenKn");
  const stepsList = document.getElementById("stepsList");

  const speedSlider = document.getElementById("speedSlider");
  const speedValue = document.getElementById("speedValue");
  const voiceTextInput = document.getElementById("voiceTextInput");
  const ttsAudio = document.getElementById("ttsAudio");

  async function sendAction(payload) {
    try {
      const res = await fetch("/api/indoor/action", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.state) applyState(data.state);
      }
    } catch (err) {
      console.error("Indoor action failed:", err);
    }
  }

  function populateDropdowns(s) {
    // Buildings
    buildingSelect.innerHTML = "";
    for (const b of s.building.available) {
      const opt = document.createElement("option");
      opt.value = b.id;
      opt.textContent = `${b.name}`;
      if (b.id === s.building.id) opt.selected = true;
      buildingSelect.appendChild(opt);
    }

    // All rooms across floors
    const allRooms = [];
    for (const f of Object.values(s.floors)) {
      for (const r of f.rooms) allRooms.push(r);
    }

    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? allRooms.filter(
          (r) =>
            r.name.toLowerCase().includes(q) ||
            r.name_kn.toLowerCase().includes(q) ||
            r.category.toLowerCase().includes(q)
        )
      : allRooms;

    const fillSelect = (sel, selectedId) => {
      sel.innerHTML = "";
      for (const r of filtered) {
        const opt = document.createElement("option");
        opt.value = r.id;
        opt.textContent = `F${r.floor} — ${r.name} (${r.name_kn})`;
        if (r.id === selectedId) opt.selected = true;
        sel.appendChild(opt);
      }
    };

    fillSelect(startSelect, s.navigation.start_id);
    fillSelect(destSelect, s.navigation.dest_id);

    // Floor tabs
    floorTabs.innerHTML = "";
    for (const fKey of Object.keys(s.floors)) {
      const btn = document.createElement("button");
      btn.className = "btn btn-xs";
      btn.dataset.floor = fKey;
      btn.textContent = `Floor ${fKey}`;
      btn.addEventListener("click", () => sendAction({ action: "floor", value: fKey }));
      floorTabs.appendChild(btn);
    }
  }

  function applyState(s) {
    state = s;
    const nav = s.navigation;
    const col = STATE_COLORS[nav.state] || "#00d4ff";

    buildingBadge.textContent = `${s.building.name} | ${s.building.name_kn}`;
    mapTitle.textContent = `${s.building.name} — Floor ${nav.active_floor}`;
    statusPill.style.borderColor = col;
    statusDot.style.background = col;
    statusDot.style.boxShadow = `0 0 10px ${col}`;
    statusText.textContent = nav.state;

    if (s.building.id !== lastBuildingId) {
      lastBuildingId = s.building.id;
      populateDropdowns(s);
    }

    startSelect.value = nav.start_id;
    destSelect.value = nav.dest_id;

    for (const btn of floorTabs.querySelectorAll("button")) {
      btn.classList.toggle("active", Number(btn.dataset.floor) === nav.active_floor);
    }

    if (nav.error_message) {
      errorBanner.hidden = false;
      errorBanner.textContent = `${nav.error_message} (${nav.spoken_kn})`;
    } else {
      errorBanner.hidden = true;
    }

    // Telemetry
    const mk = nav.marker;
    telePos.textContent = `Floor ${mk.floor} (${Math.floor(mk.x)}, ${Math.floor(mk.y)})`;
    const destRoom = Object.values(s.floors)
      .flatMap((f) => f.rooms)
      .find((r) => r.id === nav.dest_id);
    teleDest.textContent = destRoom ? destRoom.name : nav.dest_id;
    teleDist.textContent = `${nav.distance_remaining_m} m`;
    teleTime.textContent = `${nav.time_remaining_sec} s`;
    progressPct.textContent = `${nav.progress}%`;
    progressFill.style.width = `${nav.progress}%`;

    spokenEn.textContent = nav.spoken_en;
    spokenKn.textContent = nav.spoken_kn;

    // Steps list
    stepsList.innerHTML = "";
    nav.steps.forEach((step, idx) => {
      const li = document.createElement("li");
      if (idx === nav.current_step_index) li.className = "active-step";
      li.innerHTML = `<span>${step.text_en}</span><span class="step-kn">${step.text_kn}</span>`;
      stepsList.appendChild(li);
    });

    // Audio playback
    if (s.speech && s.speech.id !== lastSpeechId) {
      lastSpeechId = s.speech.id;
      if (s.speech.audio_url) {
        ttsAudio.src = s.speech.audio_url;
        ttsAudio.play().catch(() => {});
      }
    }
  }

  function drawMap() {
    if (!state) return;
    const { building, floors, obstacles, navigation } = state;
    const floorData = floors[String(navigation.active_floor)];
    if (!floorData) return;

    const tile = canvas.width / building.cols;
    ctx.fillStyle = "#0e1628";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Walls
    ctx.fillStyle = "#22304a";
    for (const [c, r] of floorData.walls) {
      ctx.fillRect(c * tile, r * tile, tile, tile);
    }

    // Walkable corridors
    ctx.fillStyle = "#17233b";
    ctx.strokeStyle = "#223354";
    ctx.lineWidth = 1;
    for (const [c, r] of floorData.walkable) {
      ctx.fillRect(c * tile, r * tile, tile, tile);
      ctx.strokeRect(c * tile, r * tile, tile, tile);
    }

    // Rooms
    const q = searchQuery.trim().toLowerCase();
    for (const room of floorData.rooms) {
      const [c1, r1, c2, r2] = room.rect;
      const x = c1 * tile + 2;
      const y = r1 * tile + 2;
      const w = (c2 - c1 + 1) * tile - 4;
      const h = (r2 - r1 + 1) * tile - 4;

      const isMatch = q && (room.name.toLowerCase().includes(q) || room.name_kn.toLowerCase().includes(q));
      const isDest = room.id === navigation.dest_id;
      const isStart = room.id === navigation.start_id;

      ctx.fillStyle = isDest
        ? "rgba(46, 213, 115, 0.22)"
        : isStart
        ? "rgba(0, 212, 255, 0.22)"
        : "rgba(30, 44, 74, 0.9)";
      ctx.strokeStyle = isMatch ? "#ffb830" : room.color;
      ctx.lineWidth = isDest || isStart || isMatch ? 2.5 : 1.5;

      ctx.beginPath();
      ctx.roundRect(x, y, w, h, 6);
      ctx.fill();
      ctx.stroke();

      // Door marker
      const [dc, dr] = room.door;
      ctx.fillStyle = room.color;
      ctx.beginPath();
      ctx.arc((dc + 0.5) * tile, (dr + 0.5) * tile, 4, 0, Math.PI * 2);
      ctx.fill();

      // Room label
      ctx.fillStyle = "#eaf3ff";
      ctx.font = "600 11px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(room.name, x + w / 2, y + h / 2 - 2, w - 8);
      ctx.fillStyle = room.color;
      ctx.font = "500 10px Inter, sans-serif";
      ctx.fillText(room.category.toUpperCase(), x + w / 2, y + h / 2 + 12, w - 8);
    }

    // Obstacles on active floor
    for (const obs of obstacles) {
      if (obs.floor !== navigation.active_floor) continue;
      const x = obs.col * tile + 3;
      const y = obs.row * tile + 3;
      const sz = tile - 6;
      ctx.fillStyle = obs.color + "55";
      ctx.strokeStyle = obs.color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(x, y, sz, sz, 4);
      ctx.fill();
      ctx.stroke();

      // X mark
      ctx.beginPath();
      ctx.moveTo(x + 4, y + 4);
      ctx.lineTo(x + sz - 4, y + sz - 4);
      ctx.moveTo(x + sz - 4, y + 4);
      ctx.lineTo(x + 4, y + sz - 4);
      ctx.stroke();
    }

    // A* Path on active floor
    const floorPath = navigation.path.filter((n) => n[0] === navigation.active_floor);
    if (floorPath.length >= 2) {
      ctx.strokeStyle = "#00e6c8";
      ctx.lineWidth = 4;
      ctx.beginPath();
      floorPath.forEach((n, idx) => {
        const px = (n[1] + 0.5) * tile;
        const py = (n[2] + 0.5) * tile;
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();

      ctx.fillStyle = "#2ed573";
      for (const n of floorPath) {
        ctx.beginPath();
        ctx.arc((n[1] + 0.5) * tile, (n[2] + 0.5) * tile, 3.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Animated User / Robot Marker (if on active floor)
    const mk = navigation.marker;
    if (mk.floor === navigation.active_floor) {
      const mx = mk.x * tile;
      const my = mk.y * tile;
      const rad = (mk.angle * Math.PI) / 180;
      const col = STATE_COLORS[navigation.state] || "#00d4ff";

      const pulseR = tile * 0.45 + 3 * Math.sin(animT * 4.5);
      ctx.strokeStyle = col + "88";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(mx, my, pulseR, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(mx, my, tile * 0.32, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(mx, my);
      ctx.lineTo(mx + Math.cos(rad) * (tile * 0.45), my + Math.sin(rad) * (tile * 0.45));
      ctx.stroke();
    }
  }

  function animLoop() {
    animT += 1 / 60;
    drawMap();
    requestAnimationFrame(animLoop);
  }

  function connectWS() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/indoor`);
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
      setTimeout(connectWS, 1500);
    };
  }

  // UI Listeners
  buildingSelect.addEventListener("change", () => sendAction({ action: "building", value: buildingSelect.value }));
  startSelect.addEventListener("change", () => sendAction({ action: "start", value: startSelect.value }));
  destSelect.addEventListener("change", () => sendAction({ action: "dest", value: destSelect.value }));
  searchInput.addEventListener("input", () => {
    searchQuery = searchInput.value;
    if (state) populateDropdowns(state);
  });

  document.getElementById("btnStart").addEventListener("click", () => sendAction({ action: "start_nav" }));
  document.getElementById("btnPause").addEventListener("click", () => sendAction({ action: "pause" }));
  document.getElementById("btnResume").addEventListener("click", () => sendAction({ action: "resume" }));
  document.getElementById("btnStop").addEventListener("click", () => sendAction({ action: "stop" }));
  document.getElementById("btnReset").addEventListener("click", () => sendAction({ action: "reset" }));

  speedSlider.addEventListener("input", () => {
    speedValue.textContent = `${Number(speedSlider.value).toFixed(2).replace(/\.00$/, ".0")}x`;
    sendAction({ action: "speed", value: speedSlider.value });
  });

  document.getElementById("btnSendVoice").addEventListener("click", () => {
    if (voiceTextInput.value.trim()) {
      sendAction({ action: "voice_text", value: voiceTextInput.value.trim() });
      voiceTextInput.value = "";
    }
  });
  voiceTextInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") document.getElementById("btnSendVoice").click();
  });
  document.getElementById("btnMic").addEventListener("click", () => sendAction({ action: "voice_once" }));

  document.querySelectorAll(".chip[data-cmd]").forEach((chip) => {
    chip.addEventListener("click", () => sendAction({ action: "voice_text", value: chip.dataset.cmd }));
  });

  canvas.addEventListener("click", (evt) => {
    if (!state) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const x = (evt.clientX - rect.left) * scaleX;
    const y = (evt.clientY - rect.top) * scaleY;
    const tile = canvas.width / state.building.cols;
    const col = Math.floor(x / tile);
    const row = Math.floor(y / tile);
    sendAction({
      action: "toggle_obstacle",
      floor: state.navigation.active_floor,
      col,
      row,
      obs_type: obsTypeSelect.value,
    });
  });

  fetch("/api/indoor/state")
    .then((r) => r.json())
    .then(applyState)
    .catch(() => {});
  connectWS();
  requestAnimationFrame(animLoop);
})();
