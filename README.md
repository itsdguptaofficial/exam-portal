# Coding Exam Portal

A self-hosted coding exam platform built with **FastAPI**, **Vanilla HTML/CSS/JavaScript (ES Modules) + CodeMirror 6**, **thread-safe atomic JSON file storage**, and **Docker-sandboxed code execution** for Python 3 and JavaScript (Node.js).

## Architecture Highlights

- **Single-process FastAPI server** (`--workers 1`) keeping the in-memory `queue.Queue`, sliding-window rate limiter, and per-file `threading.RLock` locks coherent.
- **Atomic JSON persistence** in `backend/data/*.json` via temp file write + `flush()` + `os.fsync()` + `os.replace()`.
- **Hardened Docker RCE sandbox** using in-memory tar injection, `network_mode="none"`, `read_only=True`, `tmpfs`, `mem_limit` + `memswap_limit`, `nano_cpus`, `pids_limit`, `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`, non-root user `65534:65534`, wall-clock timeouts, `OOMKilled` (`MLE`) detection, output truncation, and guaranteed container cleanup.
- **Single-active-session JWT auth** (`jti` checked on every request against `users.json`).
- **Cross-platform proctoring** with Android-safe false-positive filtering (`fullscreen_exit` and `window_blur` ignored on Android), weighted violation scoring, threshold auto-lock, and admin unlock/time extension.
- **Zero-build Vanilla frontend** with CodeMirror 6 via pinned ES module CDN imports, desktop split-pane layout, and Android 3-tab (`dvh`-safe) responsive layout.

## Setup (Local Development)

### Prerequisites

- **Python 3.11+**
- **Docker Desktop** (Windows/macOS) or **Docker Engine** (Linux)

### 1. Create virtualenv & install dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and set a strong `JWT_SECRET_KEY` and `SEED_ADMIN_PASSWORD`:

```powershell
Copy-Item .env.example .env
```

### 3. Build Docker sandbox runner images

```bash
python -m backend.scripts.build_sandboxes
```

Or manually:

```bash
docker build -t exam-runner-python:latest -f sandbox-images/python-runner.Dockerfile .
docker build -t exam-runner-js:latest -f sandbox-images/js-runner.Dockerfile .
```

### 4. Seed sample data

```bash
python -m backend.scripts.seed_data
```

Creates (idempotently):
- Admin account (from `.env`: `admin` / `ChangeMeAdmin123!` by default)
- Sample student account (`student` / `StudentPass123!`)
- 2 coding problems (*Sum of Two Numbers*, *Reverse a String*) with sample and hidden test cases
- 1 published sample exam

### 5. Run the server

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000` (or `http://<your-lan-ip>:8000` from an Android device on the same Wi-Fi).

## Running Tests

```bash
pytest -v
```

> Note: Live Docker sandbox tests in `tests/test_sandbox_security.py` automatically skip if the Docker daemon is not running or runner images have not been built yet. Mocked sandbox hardening tests always run.

## Production Deployment

1. Build `exam-runner-python:latest` and `exam-runner-js:latest` on the Linux host.
2. Generate a strong 64-character hex `JWT_SECRET_KEY` and set `APP_ENV=production` in `.env`.
3. Launch via Docker Compose:
   ```bash
   docker compose up -d --build
   ```
4. Place **Nginx** or **Caddy** in front for HTTPS/TLS (required for full browser security APIs on non-localhost origins).
5. Schedule daily backups of `backend/data/*.json`.
6. **Scale note:** If concurrent submissions exceed ~15–20 simultaneous students, swap `backend/storage/repositories.py` to Python's built-in `sqlite3` (WAL mode) while keeping models, routers, and frontend unchanged.
