# Coding Exam Portal

A simple website for running **timed Python and JavaScript coding exams** — similar to LeetCode, designed for classrooms, colleges, and practice tests.

Students can read a problem, write code right in the browser (on a laptop or Android phone), test their code against examples, and submit their final answer. Teachers (Admins) can create problems, schedule exams, and watch live student progress.

---

## What It Does

- **For Students**
  - Sign up and log in (only one device can be logged in at a time).
  - See upcoming, open, and completed exams in one dashboard.
  - Write and run **Python 3** or **JavaScript** code inside the browser.
  - Work on a **desktop/laptop** (split-screen view) or an **Android phone** (easy 3-tab view).
  - Code is saved automatically so you don't lose progress if you refresh.
  - Built-in timer controlled by the server (can't be cheated by changing your clock).
- **For Teachers / Admins**
  - Create and edit coding problems with example tests and hidden grading tests.
  - Create exams with a start/end time, duration, and point weights.
  - Monitor students live: see scores, submission history, and rule warnings.
  - Unlock a student's exam or give extra time if they had a genuine issue.
- **Safety & Fair Play**
  - Student code runs inside isolated **Docker containers** (no internet access, strict time and memory limits) so bad or infinite code can never harm the server.
  - Detects tab switching, copy/paste attempts, and right-clicking.
  - On **Android phones**, keyboard pop-ups and notifications do **not** count as rule violations.

---

## Before You Start

You need two free programs installed on the computer running the portal:

1. **Python 3.11 or newer** — runs the portal website.
2. **Docker Desktop** (Windows/Mac) or **Docker Engine** (Linux) — safely runs student code.

> **Tip:** Make sure Docker Desktop is open and says **Engine running** before students try to run code.

---

## How to Start the Portal (Step by Step)

Open **PowerShell** (Windows) or **Terminal** (Mac/Linux) inside the project folder and run these steps one by one.

### Step 1: Set up Python packages (first time only)

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Mac / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 2: Create your settings file (first time only)

Copy `.env.example` and rename the copy to `.env`.

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**Mac / Linux:**
```bash
cp .env.example .env
```

Open `.env` in any text editor (like Notepad) and change:
- `JWT_SECRET_KEY` — replace with any long random text.
- `SEED_ADMIN_PASSWORD` — set your own admin password.

### Step 3: Prepare the safe code runners (first time only)

Make sure **Docker** is running, then run:
```bash
python -m backend.scripts.build_sandboxes
```

### Step 4: Add starter accounts and practice problems (first time only)

```bash
python -m backend.scripts.seed_data
```

This creates:
- **Admin login:** `admin` / `ChangeMeAdmin123!` *(or whatever you set in `.env`)*
- **Sample student login:** `student` / `StudentPass123!`
- **2 starter problems:** *Sum of Two Numbers* and *Reverse a String*
- **1 practice exam** so you can try everything right away

### Step 5: Start the website

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Now open your browser and go to:
- **On the same computer:** `http://localhost:8000`
- **From a phone or another laptop on the same Wi-Fi:** `http://<your-computer-ip>:8000`

---

## Main Pages

| Who | Page | URL |
|---|---|---|
| Everyone | Login / Sign Up | `/` |
| Student | My Exams | `/dashboard` |
| Admin | Exam Manager | `/admin` |
| Admin | Problem Builder | `/admin/problems` |

---

## Running Tests (Optional)

If you want to verify everything is working properly:
```bash
pytest -v
```
*(Live Docker tests are automatically skipped if Docker isn't running.)*

---

## Common Questions

**Can I put this on Vercel?**
No. Vercel is built for simple websites and cannot run Docker containers or save exam data files directly. For a public link, host it on a **Linux VPS** (like Ubuntu on DigitalOcean, AWS, or Hetzner) using `docker compose up -d --build`, with a domain and HTTPS (Caddy or Nginx).

**Where is the exam data saved?**
Everything is stored as simple JSON files inside the `backend/data/` folder. To back up your exams and grades, just copy that folder somewhere safe.

**Do I need to rebuild anything when I edit the website?**
No. The frontend uses plain HTML, CSS, and JavaScript — refresh the page and your changes show up right away.
