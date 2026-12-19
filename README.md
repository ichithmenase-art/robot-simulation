# ROBO-KANNADALLI
**AI-Powered Kannada Voice and Vision Guided Virtual Robot**  
Built for the **JNNCE ROBO-KANNADALLI** Competition.

---

## Features
- **2D Animated Virtual Robot & Environments**: Smooth top-down simulation with **Hospital** (`ಆಸ್ಪತ್ರೆ ಪರಿಸರ`) and **College Campus** (`ಕಾಲೇಜು ಆವರಣ`) maps, obstacles, destinations, and animated robot face.
- **Kannada Voice Control (`kn-IN`)**: Non-blocking background speech recognition supporting:
  - `ಮುಂದೆ ಹೋಗು` (Move Forward)
  - `ಹಿಂದೆ ಹೋಗು` (Move Backward)
  - `ಎಡಕ್ಕೆ ತಿರುಗು` (Turn Left)
  - `ಬಲಕ್ಕೆ ತಿರುಗು` (Turn Right)
  - `ನಿಲ್ಲು` (Stop)
  - `ಆಸ್ಪತ್ರೆ` (Navigate to Hospital Ward / Medical Room)
  - `ಸ್ವಾಗತ ಕೌಂಟರ್` (Navigate to Reception Counter)
- **Hand Gesture Recognition**: Real-time webcam tracking with **OpenCV + MediaPipe HandLandmarker**:
  - `1 Finger (Index)` -> **FORWARD**
  - `2 Fingers (Index + Middle)` -> **LEFT**
  - `3 Fingers (Index + Middle + Ring)` -> **RIGHT**
  - `4+ Fingers (Open Palm)` -> **STOP**
- **Intelligent A* Navigation**: Computes shortest obstacle-free routes, visualizes the live path, prevents obstacle collisions, and dynamically reroutes when obstacles are placed on the map.
- **Kannada Voice Output (`gTTS`)**: Speaks state responses in Kannada with local MP3 caching in `assets/audio_cache/` and non-blocking playback.
- **Futuristic Dashboard UI**: Expressive animated robot face, live map, webcam preview, voice/gesture panels, destination buttons, command history, and keyboard fallbacks.

---

## Project Structure
```text
robo kannadadalli/
├── main.py                # Application entry point & main loop
├── config.py              # Theme, maps, Kannada commands & responses
├── navigation.py          # GridMap & A* pathfinding + obstacle checks
├── robot.py               # VirtualRobot kinematics & state machine
├── voice_control.py       # Background Kannada (kn-IN) speech recognition
├── gesture_control.py     # OpenCV + MediaPipe hand gesture tracking
├── kannada_voice.py       # Non-blocking gTTS Kannada speech output
├── ui.py                  # Futuristic Pygame dashboard
├── requirements.txt       # Python 3.12 dependencies
├── assets/                # Hand landmarker model & cached Kannada audio
└── tests/                 # Module & integration tests
```

---

## Windows + Python 3.12 Setup Guide

1. **Create and activate a local virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
   *(If Windows Defender / OneDrive blocks `pip`'s `distlib/w32.exe`, you can install with `uv pip install -r requirements.txt`.)*
3. **Run the Web Dashboard (Recommended)** or Desktop App:
   - **Web Dashboard (HTML/CSS/JS + FastAPI Python AI Backend)**:
     ```powershell
     python web_server.py
     ```
     Then open **http://127.0.0.1:8000** in your browser.
   - **Desktop Pygame App**:
     ```powershell
     python main.py
     ```
4. **Run the test suite**:
   ```powershell
   pytest -v
   ```

---

## Controls & Shortcuts
- **Voice**: Click **Listen (V)** or press `V` for single command, or toggle **Auto: ON/OFF** for continuous listening.
- **Gestures**: Toggle camera with **Cam: ON/OFF** or press `G`.
- **Map Interaction**:
  - **Left-Click** any walkable cell on the map to navigate there using A*.
  - **Right-Click** any cell to place/remove a dynamic obstacle and test live A* rerouting.
- **Keyboard Fallback**:
  - `W` / `Up Arrow` — Forward
  - `S` / `Down Arrow` — Backward
  - `A` / `Left Arrow` — Turn Left
  - `D` / `Right Arrow` — Turn Right
  - `Space` — Stop
  - `E` — Switch Environment (Hospital / College)
  - `R` — Reset Robot & Map
  - `Esc` — Quit


---

## Indoor Navigation Module (`/indoor`)

An interactive multi-floor indoor navigation simulator integrated into the web server (`http://127.0.0.1:8000/indoor`).

### Building Maps (`assets/maps/`)
- `college.json` — **JNNCE College Campus** (2 floors: Main Entrance, Reception, Library, Computer Science Department, Physics Laboratory, Principal Office, Classrooms, AI & Robotics Lab, Electronics Dept, Seminar Hall, Staircase, Elevator)
- `hospital.json` — **City Multi-Specialty Hospital** (2 floors: Main Entrance, Reception, Emergency Ward, Pharmacy, General Room 101, Radiology Lab, Pathology Lab, ICU, Cardiology, Operation Theater, Staircase, Elevator)
- `mall.json` — **Central City Shopping Mall** (2 floors: Mall Entrance, Information Desk, Tech Hub Electronics, Fashion Avenue, Bookstore, Supermarket, Food Court, Cinema Multiplex, Gaming Zone, Escalator/Stairs, Elevator)

### Architecture & A* Algorithm
- `indoor_maps.py`: Loads JSON building layouts, separating structural walls from walkable corridor nodes, rooms, floor connectors, and interactive obstacles (`corridor_block`, `closed_room`, `restricted`, `maintenance`).
- `indoor_pathfinder.py`: Implements multi-floor **A\* search** over `(floor, col, row)` nodes using Manhattan + floor-transition heuristic. Generates distance (m), estimated walking time (s), and step-by-step instructions in **English and Kannada**.
- `indoor_navigator.py`: Simulates marker movement along the A* route with Start/Pause/Resume/Stop/Reset, speed control, strict wall/obstacle collision guards, automatic A* rerouting when corridors are blocked, and Kannada/English voice command parsing (`ಲೈಬ್ರರಿಗೆ ಹೋಗು`, `Go to library`, `ಮುಂದೆ ಹೋಗು`, `ಎಡಕ್ಕೆ ತಿರುಗು`, `ಬಲಕ್ಕೆ ತಿರುಗು`, `ನಿಲ್ಲು`).
- `web/indoor.html`, `web/indoor.css`, `web/indoor.js`: 3-panel futuristic web dashboard connected to `web_server.py` via REST (`/api/indoor/*`) and WebSocket (`/ws/indoor`).
