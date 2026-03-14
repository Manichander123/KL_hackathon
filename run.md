# 🚀 Cyberguard — How to Run

Quick-start guide to get the full platform running.

---

## Prerequisites

| Tool | Install |
|------|---------|
| **Python ≥ 3.10** | [python.org](https://python.org) |
| **Node.js ≥ 18** | [nodejs.org](https://nodejs.org) |
| **UV** | `curl -LsSf https://astral.sh/uv/install.sh \| sh` then `source ~/.local/bin/env` |

---

## First-Time Setup (one-time only)

```bash
# 1. Install UV (Python package manager)
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env

# 2. Install backend dependencies
cd backend
uv sync

# 3. Generate sample attack logs
uv run python generate_chaos_logs.py

# 4. Configure API keys
#    Edit backend/.env — at minimum set GROQ_API_KEY
#    See about.md for all environment variables

# 5. Install frontend dependencies
cd ../frontend
npm install
```

---

## Start the Application

### Step 0 — Start Redis (docker-compose)

```bash
# From the project root (KLH_hackathon/)
docker compose up -d
```

This starts Redis for real-time log persistence. The backend works without it, but Redis enables faster retrievals and cross-process event distribution.

### Terminal 1 — Backend (FastAPI on port 8000)

```bash
cd backend
uv run uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

### Terminal 2 — Frontend (React on port 5173)

```bash
cd frontend
npm run dev
```

---

## Quick Verify

```bash
# Backend health check
curl http://localhost:8000/status
# → {"status":"idle"}

# Frontend
# Open http://localhost:5173 in browser
```

---

## URLs

| Service | URL |
|---------|-----|
| **Dashboard** | http://localhost:5173/dashboard |
| **Live Monitor** | http://localhost:5173/monitor |
| **Investigation** | http://localhost:5173/investigation |
| **Report** | http://localhost:5173/report |
| **API Docs (Swagger)** | http://localhost:8000/docs |
| **SSE Log Stream** | http://localhost:8000/stream |
    
---

## What Starts Automatically

When the backend starts, these services launch in the background:

- ✅ **Log Watcher** — monitors system logs (or generates synthetic data)
- ✅ **Threshold Engine** — evaluates every event against alert rules
- ✅ **Port Scanner** — scans localhost every 30 minutes
- ✅ **Redis Pipeline** — connects if Redis is available, otherwise uses in-memory queues
- ✅ **SSE Streams** — `/stream` (logs) and `/alerts/live` (alerts) are immediately available

---

## Run the AI Agent Pipeline

After both services are running:

1. Open http://localhost:5173/dashboard
2. Click **"Start Investigation"**
3. Wait 3–10 minutes (LLM processing)
4. View results on the **Report** page

Or via API:
```bash
curl -X POST http://localhost:8000/run-simulation
# Poll status:
curl http://localhost:8000/status
# Get report when idle:
curl http://localhost:8000/report/structured
```

---

## Regenerate Logs Anytime

```bash
cd backend
uv run python generate_chaos_logs.py
```

---

## Stop Everything

- **Backend:** `Ctrl+C` in Terminal 1
- **Frontend:** `Ctrl+C` in Terminal 2
- **Redis:** `docker compose down` (from project root)

Or find and kill by port:
```bash
lsof -ti :8000 | xargs kill    # stop backend
lsof -ti :5173 | xargs kill    # stop frontend
```

---

## Optional Add-ons

| Feature | Setup |
|---------|-------|
| **Gmail Alerts** | Set `SMTP_ENABLED=true` + App Password in `backend/.env` (see about.md) |
| **Local LLM (Ollama)** | Install Ollama, `ollama pull deepseek-r1:7b`, set `LLM_BACKEND=ollama` |
| **Redis persistence** | `docker compose up -d` (uses docker-compose.yml at project root) |
| **Real nmap scans** | `sudo apt install nmap` |

---

*For detailed documentation on all 22 endpoints, configuration, and troubleshooting, see [about.md](about.md).*
