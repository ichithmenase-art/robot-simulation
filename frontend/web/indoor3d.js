import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const STATE_COLORS = {
  IDLE: "#00d4ff",
  NAVIGATING: "#14dcb4",
  PAUSED: "#ffb830",
  STOPPED: "#ff526c",
  REACHED: "#2ed573",
  UNREACHABLE: "#ff526c",
};

const container = document.getElementById("threeContainer");
const miniCanvas = document.getElementById("miniMapCanvas");
const miniCtx = miniCanvas.getContext("2d");
const miniFloorLabel = document.getElementById("miniFloorLabel");

const buildingSelect = document.getElementById("buildingSelect");
const startSelect = document.getElementById("startSelect");
const destSelect = document.getElementById("destSelect");
const searchInput = document.getElementById("searchInput");
const langSelect = document.getElementById("langSelect");
const btnVoiceActivate = document.getElementById("btnVoiceActivate");
const voiceStatusLine = document.getElementById("voiceStatusLine");
const voiceTextInput = document.getElementById("voiceTextInput");
const floorTabs = document.getElementById("floorTabs");
const errorBanner = document.getElementById("errorBanner");

const buildingBadge = document.getElementById("buildingBadge");
const connBadge = document.getElementById("connBadge");
const statusPill = document.getElementById("statusPill");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");

const telePos = document.getElementById("telePos");
const teleDest = document.getElementById("teleDest");
const teleDist = document.getElementById("teleDist");
const teleTime = document.getElementById("teleTime");
const progressPct = document.getElementById("progressPct");
const progressFill = document.getElementById("progressFill");
const voiceHistoryList = document.getElementById("voiceHistoryList");
const stepsList = document.getElementById("stepsList");
const hudSpokenKn = document.getElementById("hudSpokenKn");
const hudSpokenEn = document.getElementById("hudSpokenEn");
const ttsAudio = document.getElementById("ttsAudio");

let appState = null;
let lastBuildingKey = "";
let lastFloorRendered = -1;
let lastSpeechId = 0;
let searchQuery = "";
let cameraMode = "orbit";
let animT = 0;

// --- THREE.JS STUDIO SCENE ---
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1b202c);
scene.fog = new THREE.FogExp2(0x1b202c, 0.0085);

const camera = new THREE.PerspectiveCamera(
  46,
  Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight),
  0.1,
  200
);
camera.position.set(25, 22, 27);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(container.clientWidth, container.clientHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
container.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.07;
controls.target.set(13, 0.5, 8);
controls.maxPolarAngle = Math.PI / 2 - 0.04;

// Studio Architectural Lighting
scene.add(new THREE.AmbientLight(0xdbe8ff, 0.75));
const keyLight = new THREE.DirectionalLight(0xfff4e6, 1.35);
keyLight.position.set(24, 34, 22);
keyLight.castShadow = true;
keyLight.shadow.mapSize.set(2048, 2048);
keyLight.shadow.camera.left = -26;
keyLight.shadow.camera.right = 26;
keyLight.shadow.camera.top = 26;
keyLight.shadow.camera.bottom = -26;
keyLight.shadow.bias = -0.0005;
scene.add(keyLight);

const fillLight = new THREE.DirectionalLight(0x80c8ff, 0.55);
fillLight.position.set(-18, 20, -14);
scene.add(fillLight);

function makeFloorTexture() {
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "#3a4152";
  g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "#485268";
  g.lineWidth = 2;
  g.strokeRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(26, 16);
  return tex;
}

const buildingGroup = new THREE.Group();
const routeGroup = new THREE.Group();
const obstacleGroup = new THREE.Group();
const floorClickableMeshes = [];
scene.add(buildingGroup, routeGroup, obstacleGroup);

// Sleek Wheeled 3D Virtual Robot
const robotGroup = new THREE.Group();
const chassis = new THREE.Mesh(
  new THREE.BoxGeometry(0.76, 0.42, 0.88),
  new THREE.MeshStandardMaterial({ color: 0xf1f5f9, metalness: 0.25, roughness: 0.35 })
);
chassis.position.y = 0.32;
chassis.castShadow = true;
robotGroup.add(chassis);

const turret = new THREE.Mesh(
  new THREE.CylinderGeometry(0.28, 0.32, 0.26, 20),
  new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.5, roughness: 0.3 })
);
turret.position.y = 0.64;
robotGroup.add(turret);

const lidar = new THREE.Mesh(
  new THREE.CylinderGeometry(0.14, 0.14, 0.12, 16),
  new THREE.MeshStandardMaterial({ color: 0x00d4ff, emissive: 0x006688 })
);
lidar.position.y = 0.82;
robotGroup.add(lidar);

for (const wx of [-0.42, 0.42]) {
  for (const wz of [-0.26, 0.26]) {
    const wheel = new THREE.Mesh(
      new THREE.CylinderGeometry(0.14, 0.14, 0.1, 14),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.8 })
    );
    wheel.rotation.z = Math.PI / 2;
    wheel.position.set(wx, 0.14, wz);
    robotGroup.add(wheel);
  }
}

const robotRing = new THREE.Mesh(
  new THREE.RingGeometry(0.58, 0.72, 32),
  new THREE.MeshBasicMaterial({ color: 0x00d4ff, side: THREE.DoubleSide })
);
robotRing.rotation.x = -Math.PI / 2;
robotRing.position.y = 0.03;
robotGroup.add(robotRing);
scene.add(robotGroup);

// --- 3D ARCHITECTURE & FURNITURE ---
function clearGroup(grp) {
  while (grp.children.length > 0) grp.remove(grp.children[0]);
}

function addRoomFurniture(room, cx, cz) {
  const cat = room.category;
  const deskTopMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.5 });
  const legMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.4 });
  const monitorMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, emissive: 0x082f49 });
  const woodMat = new THREE.MeshStandardMaterial({ color: 0x8b5e3c, roughness: 0.7 });
  const plantMat = new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.8 });

  if (cat === "lab" || cat === "classroom" || cat === "office") {
    for (const dx of [-0.85, 0.85]) {
      const top = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.08, 0.65), deskTopMat);
      top.position.set(cx + dx, 0.52, cz);
      top.castShadow = true;
      buildingGroup.add(top);

      const base = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.48, 0.5), legMat);
      base.position.set(cx + dx, 0.24, cz);
      buildingGroup.add(base);

      if (cat === "lab" || cat === "office") {
        const mon = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.3, 0.05), monitorMat);
        mon.position.set(cx + dx, 0.72, cz - 0.1);
        buildingGroup.add(mon);
      }
    }
  } else if (cat === "library") {
    for (const dz of [-0.55, 0.55]) {
      const shelf = new THREE.Mesh(new THREE.BoxGeometry(2.3, 1.35, 0.38), woodMat);
      shelf.position.set(cx, 0.68, cz + dz);
      shelf.castShadow = true;
      buildingGroup.add(shelf);
    }
  } else if (cat === "reception" || cat === "entrance") {
    const sofa = new THREE.Mesh(
      new THREE.BoxGeometry(1.7, 0.55, 0.7),
      new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.8 })
    );
    sofa.position.set(cx, 0.28, cz);
    sofa.castShadow = true;
    buildingGroup.add(sofa);

    const plant = new THREE.Mesh(new THREE.SphereGeometry(0.26, 12, 10), plantMat);
    plant.position.set(cx + 1.2, 0.45, cz - 0.4);
    buildingGroup.add(plant);
  } else if (cat === "stairs") {
    for (let s = 0; s < 5; s++) {
      const step = new THREE.Mesh(
        new THREE.BoxGeometry(1.8, 0.2 * (s + 1), 0.34),
        new THREE.MeshStandardMaterial({ color: 0xfeca57, roughness: 0.5 })
      );
      step.position.set(cx, 0.1 * (s + 1), cz - 0.7 + s * 0.34);
      buildingGroup.add(step);
    }
  } else if (cat === "elevator") {
    const shaft = new THREE.Mesh(
      new THREE.BoxGeometry(1.8, 2.2, 1.8),
      new THREE.MeshStandardMaterial({ color: 0x48dbfb, transparent: true, opacity: 0.32 })
    );
    shaft.position.set(cx, 1.1, cz);
    buildingGroup.add(shaft);
  }
}

function makeLabelSprite(text, colorStr) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 60;
  const g = c.getContext("2d");
  g.fillStyle = "rgba(15, 23, 42, 0.86)";
  g.fillRect(4, 6, 248, 48);
  g.strokeStyle = colorStr;
  g.lineWidth = 3;
  g.strokeRect(4, 6, 248, 48);
  g.fillStyle = "#f8fafc";
  g.font = "600 20px Inter, sans-serif";
  g.textAlign = "center";
  g.fillText(text.slice(0, 22), 128, 37);
  const tex = new THREE.CanvasTexture(c);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true }));
  sprite.scale.set(3.2, 0.75, 1);
  return sprite;
}

function build3DFloor(s) {
  clearGroup(buildingGroup);
  floorClickableMeshes.length = 0;

  const { building, floors, navigation } = s;
  const floorData = floors[String(navigation.active_floor)];
  if (!floorData) return;

  const slab = new THREE.Mesh(
    new THREE.BoxGeometry(building.cols, 0.25, building.rows),
    new THREE.MeshStandardMaterial({ map: makeFloorTexture(), roughness: 0.85 })
  );
  slab.position.set(building.cols / 2, -0.125, building.rows / 2);
  slab.receiveShadow = true;
  buildingGroup.add(slab);
  floorClickableMeshes.push(slab);

  const wallMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.65 });
  const wallGeo = new THREE.BoxGeometry(1, 1.85, 1);
  for (const [c, r] of floorData.walls) {
    const wMesh = new THREE.Mesh(wallGeo, wallMat);
    wMesh.position.set(c + 0.5, 0.925, r + 0.5);
    wMesh.castShadow = true;
    wMesh.receiveShadow = true;
    buildingGroup.add(wMesh);
  }

  for (const room of floorData.rooms) {
    const [c1, r1, c2, r2] = room.rect;
    const rw = c2 - c1 + 1;
    const rd = r2 - r1 + 1;
    const cx = c1 + rw / 2;
    const cz = r1 + rd / 2;

    const floorPad = new THREE.Mesh(
      new THREE.BoxGeometry(rw - 0.1, 0.04, rd - 0.1),
      new THREE.MeshStandardMaterial({ color: room.color, transparent: true, opacity: 0.22 })
    );
    floorPad.position.set(cx, 0.02, cz);
    buildingGroup.add(floorPad);

    const glassWall = new THREE.Mesh(
      new THREE.BoxGeometry(rw, 1.3, rd),
      new THREE.MeshStandardMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.14 })
    );
    glassWall.position.set(cx, 0.65, cz);
    buildingGroup.add(glassWall);

    const [dc, dr] = room.door;
    const doorPad = new THREE.Mesh(
      new THREE.CylinderGeometry(0.24, 0.24, 0.06, 16),
      new THREE.MeshBasicMaterial({ color: room.color })
    );
    doorPad.position.set(dc + 0.5, 0.03, dr + 0.5);
    buildingGroup.add(doorPad);

    addRoomFurniture(room, cx, cz);

    const lbl = makeLabelSprite(room.name, room.color);
    lbl.position.set(cx, 2.25, cz);
    buildingGroup.add(lbl);
  }
}

let destPinMesh = null;

function update3DRouteAndObstacles(s) {
  clearGroup(routeGroup);
  clearGroup(obstacleGroup);
  destPinMesh = null;

  const activeFloor = s.navigation.active_floor;
  const floorPath = s.navigation.path.filter((n) => n[0] === activeFloor);

  if (floorPath.length >= 2) {
    const pts = floorPath.map((n) => new THREE.Vector3(n[1] + 0.5, 0.12, n[2] + 0.5));
    const curve = new THREE.CatmullRomCurve3(pts);
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(curve, floorPath.length * 4, 0.09, 8, false),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
    );
    routeGroup.add(tube);

    for (let i = 1; i < floorPath.length - 1; i += 2) {
      const a = floorPath[i];
      const b = floorPath[i + 1];
      const arrow = new THREE.Mesh(
        new THREE.ConeGeometry(0.16, 0.36, 8),
        new THREE.MeshBasicMaterial({ color: 0x2ed573 })
      );
      arrow.position.set(a[1] + 0.5, 0.24, a[2] + 0.5);
      arrow.lookAt(b[1] + 0.5, 0.24, b[2] + 0.5);
      arrow.rotateX(Math.PI / 2);
      routeGroup.add(arrow);
    }
  }

  const destRoom = Object.values(s.floors).flatMap((f) => f.rooms).find((r) => r.id === s.navigation.dest_id);
  if (destRoom && destRoom.floor === activeFloor) {
    destPinMesh = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.36),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7 })
    );
    destPinMesh.position.set(destRoom.door[0] + 0.5, 1.25, destRoom.door[1] + 0.5);
    routeGroup.add(destPinMesh);
  }

  for (const obs of s.obstacles) {
    if (obs.floor !== activeFloor) continue;
    const block = new THREE.Mesh(
      new THREE.CylinderGeometry(0.34, 0.38, 0.95, 16),
      new THREE.MeshStandardMaterial({ color: obs.color, roughness: 0.4 })
    );
    block.position.set(obs.col + 0.5, 0.475, obs.row + 0.5);
    block.castShadow = true;
    obstacleGroup.add(block);
  }
}

function drawMiniMap(s) {
  const { building, floors, obstacles, navigation } = s;
  const fData = floors[String(navigation.active_floor)];
  if (!fData) return;

  miniFloorLabel.textContent = `Floor ${navigation.active_floor}`;
  const tile = miniCanvas.width / building.cols;
  miniCtx.fillStyle = "#0d1322";
  miniCtx.fillRect(0, 0, miniCanvas.width, miniCanvas.height);

  miniCtx.fillStyle = "#263248";
  for (const [c, r] of fData.walls) {
    miniCtx.fillRect(c * tile, r * tile, tile, tile);
  }
  for (const room of fData.rooms) {
    const [c1, r1, c2, r2] = room.rect;
    miniCtx.fillStyle = "rgba(56, 189, 248, 0.16)";
    miniCtx.fillRect(c1 * tile, r1 * tile, (c2 - c1 + 1) * tile, (r2 - r1 + 1) * tile);
  }
  for (const obs of obstacles) {
    if (obs.floor !== navigation.active_floor) continue;
    miniCtx.fillStyle = obs.color;
    miniCtx.fillRect(obs.col * tile + 1, obs.row * tile + 1, tile - 2, tile - 2);
  }

  const fPath = navigation.path.filter((n) => n[0] === navigation.active_floor);
  if (fPath.length >= 2) {
    miniCtx.strokeStyle = "#38bdf8";
    miniCtx.lineWidth = 2.2;
    miniCtx.beginPath();
    fPath.forEach((n, i) => {
      const px = (n[1] + 0.5) * tile;
      const py = (n[2] + 0.5) * tile;
      if (i === 0) miniCtx.moveTo(px, py);
      else miniCtx.lineTo(px, py);
    });
    miniCtx.stroke();
  }

  const mk = navigation.marker;
  if (mk.floor === navigation.active_floor) {
    miniCtx.fillStyle = STATE_COLORS[navigation.state] || "#00d4ff";
    miniCtx.beginPath();
    miniCtx.arc(mk.x * tile, mk.y * tile, 4.2, 0, Math.PI * 2);
    miniCtx.fill();
  }
}

// --- API & STATE ---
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
    console.error("Action error:", err);
  }
}

function populateDropdowns(s) {
  buildingSelect.innerHTML = "";
  for (const b of s.building.available) {
    const opt = document.createElement("option");
    opt.value = b.id;
    opt.textContent = b.name;
    if (b.id === s.building.id) opt.selected = true;
    buildingSelect.appendChild(opt);
  }

  const allRooms = Object.values(s.floors).flatMap((f) => f.rooms);
  const q = searchQuery.trim().toLowerCase();
  const filtered = q
    ? allRooms.filter((r) => r.name.toLowerCase().includes(q) || r.name_kn.toLowerCase().includes(q))
    : allRooms;

  const fill = (sel, selId) => {
    sel.innerHTML = "";
    for (const r of filtered) {
      const opt = document.createElement("option");
      opt.value = r.id;
      opt.textContent = `F${r.floor} — ${r.name} (${r.name_kn})`;
      if (r.id === selId) opt.selected = true;
      sel.appendChild(opt);
    }
  };
  fill(startSelect, s.navigation.start_id);
  fill(destSelect, s.navigation.dest_id);

  floorTabs.innerHTML = "";
  for (const fKey of Object.keys(s.floors)) {
    const btn = document.createElement("button");
    btn.className = "btn btn-xs";
    btn.dataset.floor = fKey;
    btn.textContent = `F${fKey}`;
    btn.addEventListener("click", () => sendAction({ action: "floor", value: fKey }));
    floorTabs.appendChild(btn);
  }
}

function applyState(s) {
  appState = s;
  const nav = s.navigation;
  const col = STATE_COLORS[nav.state] || "#00d4ff";

  buildingBadge.textContent = s.building.name;
  statusPill.style.borderColor = col;
  statusDot.style.background = col;
  statusDot.style.boxShadow = `0 0 10px ${col}`;
  statusText.textContent = nav.state;
  langSelect.value = nav.language || "kn";

  if (s.building.id !== lastBuildingKey || nav.active_floor !== lastFloorRendered) {
    lastBuildingKey = s.building.id;
    lastFloorRendered = nav.active_floor;
    populateDropdowns(s);
    build3DFloor(s);
  }

  update3DRouteAndObstacles(s);
  drawMiniMap(s);

  for (const btn of floorTabs.querySelectorAll("button")) {
    btn.classList.toggle("active", Number(btn.dataset.floor) === nav.active_floor);
  }

  if (nav.error_message) {
    errorBanner.hidden = false;
    errorBanner.textContent = `${nav.error_message} (${nav.spoken_kn})`;
  } else {
    errorBanner.hidden = true;
  }

  const mk = nav.marker;
  robotGroup.visible = mk.floor === nav.active_floor;
  robotGroup.position.set(mk.x, 0, mk.y);
  robotGroup.rotation.y = (-mk.angle * Math.PI) / 180 + Math.PI / 2;
  robotRing.material.color.set(col);

  telePos.textContent = `F${mk.floor} (${Math.floor(mk.x)},${Math.floor(mk.y)})`;
  const destRoom = Object.values(s.floors).flatMap((f) => f.rooms).find((r) => r.id === nav.dest_id);
  teleDest.textContent = destRoom ? destRoom.name : nav.dest_id;
  teleDist.textContent = `${nav.distance_remaining_m} m`;
  teleTime.textContent = `${nav.time_remaining_sec} s`;
  progressPct.textContent = `${nav.progress}%`;
  progressFill.style.width = `${nav.progress}%`;

  hudSpokenKn.textContent = nav.spoken_kn;
  hudSpokenEn.textContent = nav.spoken_en;

  voiceHistoryList.innerHTML = "";
  for (const item of nav.voice_history || []) {
    const li = document.createElement("li");
    li.textContent = item;
    voiceHistoryList.appendChild(li);
  }

  stepsList.innerHTML = "";
  nav.steps.forEach((step, idx) => {
    const li = document.createElement("li");
    if (idx === nav.current_step_index) li.className = "active-step";
    li.innerHTML = `<span>${step.text_en}</span><span class="step-kn">${step.text_kn}</span>`;
    stepsList.appendChild(li);
  });

  if (s.speech && s.speech.id !== lastSpeechId) {
    lastSpeechId = s.speech.id;
    if (s.speech.audio_url) {
      ttsAudio.src = s.speech.audio_url;
      ttsAudio.play().catch(() => {});
    }
  }
}

// --- VOICE RECOGNITION ---
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

function activateBrowserVoice() {
  if (!SpeechRec) {
    voiceStatusLine.textContent = "Server Mic triggered (or type command)";
    sendAction({ action: "voice_once" });
    return;
  }
  if (recognition) {
    try { recognition.stop(); } catch {}
  }
  recognition = new SpeechRec();
  recognition.lang = langSelect.value === "en" ? "en-US" : "kn-IN";
  recognition.interimResults = false;

  btnVoiceActivate.classList.add("active");
  voiceStatusLine.textContent = `Listening (${recognition.lang})...`;

  recognition.onresult = (evt) => {
    const transcript = evt.results[0][0].transcript;
    voiceStatusLine.textContent = `"${transcript}"`;
    sendAction({ action: "voice_text", value: transcript });
  };
  recognition.onerror = (evt) => {
    voiceStatusLine.textContent = `Fallback (${evt.error}) — use text`;
  };
  recognition.onend = () => btnVoiceActivate.classList.remove("active");
  recognition.start();
}

// --- CLICK FLOOR TO TOGGLE 3D OBSTACLE ---
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downPos = { x: 0, y: 0 };

renderer.domElement.addEventListener("pointerdown", (e) => {
  downPos = { x: e.clientX, y: e.clientY };
});
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!appState) return;
  if (Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y) > 6) return;

  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(floorClickableMeshes);
  if (hits.length > 0) {
    const pt = hits[0].point;
    sendAction({
      action: "toggle_obstacle",
      floor: appState.navigation.active_floor,
      col: Math.floor(pt.x),
      row: Math.floor(pt.z),
      obs_type: "corridor_block",
    });
  }
});

// --- CAMERA MODES ---
function setCameraMode(mode) {
  cameraMode = mode;
  document.getElementById("camOrbit").classList.toggle("active", mode === "orbit");
  document.getElementById("camTop").classList.toggle("active", mode === "top");
  document.getElementById("camFpv").classList.toggle("active", mode === "fpv");

  if (mode === "orbit") {
    controls.enabled = true;
    camera.position.set(25, 22, 27);
    controls.target.set(13, 0.5, 8);
  } else if (mode === "top") {
    controls.enabled = true;
    camera.position.set(13, 30, 8.01);
    controls.target.set(13, 0, 8);
  } else if (mode === "fpv") {
    controls.enabled = false;
  }
}

// --- LISTENERS ---
buildingSelect.addEventListener("change", () => sendAction({ action: "building", value: buildingSelect.value }));
startSelect.addEventListener("change", () => sendAction({ action: "start", value: startSelect.value }));
destSelect.addEventListener("change", () => sendAction({ action: "dest", value: destSelect.value }));
langSelect.addEventListener("change", () => sendAction({ action: "language", value: langSelect.value }));
searchInput.addEventListener("input", () => {
  searchQuery = searchInput.value;
  if (appState) populateDropdowns(appState);
});

btnVoiceActivate.addEventListener("click", activateBrowserVoice);
document.getElementById("btnSendVoice").addEventListener("click", () => {
  if (voiceTextInput.value.trim()) {
    sendAction({ action: "voice_text", value: voiceTextInput.value.trim() });
    voiceTextInput.value = "";
  }
});
voiceTextInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("btnSendVoice").click();
});
document.querySelectorAll(".chip[data-cmd]").forEach((chip) => {
  chip.addEventListener("click", () => sendAction({ action: "voice_text", value: chip.dataset.cmd }));
});

document.getElementById("btnStart").addEventListener("click", () => sendAction({ action: "start_nav" }));
document.getElementById("btnPause").addEventListener("click", () => sendAction({ action: "pause" }));
document.getElementById("btnResume").addEventListener("click", () => sendAction({ action: "resume" }));
document.getElementById("btnEmergencyStop").addEventListener("click", () => sendAction({ action: "voice_text", value: "STOP" }));
document.getElementById("btnReset").addEventListener("click", () => sendAction({ action: "reset" }));

document.getElementById("camOrbit").addEventListener("click", () => setCameraMode("orbit"));
document.getElementById("camTop").addEventListener("click", () => setCameraMode("top"));
document.getElementById("camFpv").addEventListener("click", () => setCameraMode("fpv"));

window.addEventListener("resize", () => {
  camera.aspect = Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight);
  camera.updateProjectionMatrix();
  renderer.setSize(container.clientWidth, container.clientHeight);
});

function connectWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/indoor`);
  ws.onopen = () => {
    connBadge.textContent = "LIVE WS";
    connBadge.style.color = "#14dcb4";
  };
  ws.onmessage = (evt) => {
    try { applyState(JSON.parse(evt.data)); } catch {}
  };
  ws.onclose = () => {
    connBadge.textContent = "RECONNECTING";
    connBadge.style.color = "#ffb830";
    setTimeout(connectWS, 1500);
  };
}

function animate() {
  requestAnimationFrame(animate);
  animT += 0.03;
  if (destPinMesh) {
    destPinMesh.rotation.y += 0.03;
    destPinMesh.position.y = 1.25 + 0.14 * Math.sin(animT * 2);
  }
  if (cameraMode === "fpv" && appState) {
    const mk = appState.navigation.marker;
    const rad = (mk.angle * Math.PI) / 180;
    camera.position.set(mk.x, 1.35, mk.y);
    camera.lookAt(mk.x + Math.cos(rad) * 4, 1.0, mk.y + Math.sin(rad) * 4);
  } else {
    controls.update();
  }
  renderer.render(scene, camera);
}

fetch("/api/indoor/state").then((r) => r.json()).then(applyState).catch(() => {});
connectWS();
animate();
