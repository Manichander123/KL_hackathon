# 🛡️ Cyberguard — AI-Powered Cybersecurity Incident Response System

> An autonomous multi-agent AI system that detects, investigates, and responds to cybersecurity threats in real time, powered by **CrewAI + Groq LLaMA 3.3** on the backend and a **React + Vite** dashboard on the frontend.

---

## 📋 Table of Contents

1. [Project Overview](#project-overview)
2. [Architecture](#architecture)
3. [Tech Stack](#tech-stack)
4. [Prerequisites](#prerequisites)
5. [Project Structure](#project-structure)
6. [Backend Deep Dive](#backend-deep-dive)
   - [AI Agents](#ai-agents)
   - [Agent Tasks](#agent-tasks)
   - [Custom Tools](#custom-tools)
   - [API Endpoints](#api-endpoints)
   - [Log Generation Script](#log-generation-script)
7. [Frontend Deep Dive](#frontend-deep-dive)
   - [Pages](#pages)
   - [Components](#components)
   - [Hooks](#hooks)
8. [Environment Variables](#environment-variables)
9. [Setup & Installation](#setup--installation)
10. [Running the Application](#running-the-application)
11. [End-to-End Usage Guide](#end-to-end-usage-guide)
12. [Attack Simulations](#attack-simulations)
13. [API Reference](#api-reference)
14. [Troubleshooting](#troubleshooting)

---

## Project Overview

**Cyberguard** is a full-stack, AI-driven Security Operations Center (SOC) platform. It simulates and analyzes real-world cyber attacks using a pipeline of 6 autonomous AI agents that each have a specialized role — from log scanning to writing an executive incident report.

### What it does:
- **Ingests** CSV security logs (uploaded by user or auto-generated)
- **Analyzes** them using a chain of AI agents (CrewAI)
- **Detects** Brute Force, SQL Injection, and Port Scanning attacks
- **Cross-references** attacker IPs with live threat intelligence (AbuseIPDB, VirusTotal, Shodan)
- **Scores** the risk (0–100) and assigns a severity label (LOW / MEDIUM / HIGH / CRITICAL)
- **Generates** containment commands (`iptables` firewall rules)
- **Writes** a full CISO-level Markdown incident report
- **Displays** everything in a real-time React dashboard

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      FRONTEND (React + Vite)                │
│  Dashboard  │  Investigation  │  Report  │  About           │
│  localhost:5173                                             │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP REST (fetch/axios)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                   BACKEND (FastAPI + Python)                 │
│  server.py → uvicorn → localhost:8000                       │
│                                                             │
│  POST /run-simulation   GET /status                        │
│  POST /upload-logs      GET /logs                          │
│  GET /report            GET /report/structured             │
└─────────────────┬───────────────────────────────────────────┘
                  │ CrewAI
                  ▼
┌─────────────────────────────────────────────────────────────┐
│               CREWAI AGENT PIPELINE (Sequential)            │
│                                                             │
│  SENTRY → HUNTER → DETECTIVE → JUDGE → MEDIC → SCRIBE      │
│                                                             │
│  LLM: groq/llama-3.3-70b-versatile (max_rpm=3)             │
└─────────────────┬───────────────────────────────────────────┘
                  │ reads/writes
                  ▼
┌─────────────────────────────────────────────────────────────┐
│                   DATA LAYER                                │
│  backend/data/simulation_logs.csv  (input logs)            │
│  backend/incident_report.md        (output report)         │
│  backend/data/threat_db.json       (local threat DB)       │
└─────────────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer     | Technology                                      |
|-----------|-------------------------------------------------|
| Frontend  | React 18, TypeScript, Vite, TailwindCSS         |
| UI Kit    | Shadcn/UI (Radix UI primitives)                 |
| Routing   | React Router DOM v6                             |
| State     | TanStack React Query, useState/useEffect hooks  |
| Backend   | FastAPI, Uvicorn, Python 3.10–3.13              |
| AI Engine | CrewAI, Groq API (LLaMA 3.3 70B)               |
| LLM       | `groq/llama-3.3-70b-versatile`                  |
| Dep Mgmt  | UV (Python), npm (Node)                         |
| Threat Intel | AbuseIPDB, VirusTotal, Shodan/InternetDB     |

---

## Prerequisites

| Dependency | Version     | Install |
|------------|-------------|---------|
| Python     | ≥ 3.10, < 3.14 | [python.org](https://python.org) |
| Node.js    | ≥ 18.x      | [nodejs.org](https://nodejs.org) |
| UV         | latest      | `pip install uv` |
| Groq API Key | required  | [console.groq.com](https://console.groq.com) |

---

## Project Structure

```
mini-project/
├── README.md                    ← This file
├── RUN.md                       ← Quick-start reference
│
├── backend/                     ← Python FastAPI + CrewAI backend
│   ├── server.py                ← FastAPI app — all REST API endpoints
│   ├── pyproject.toml           ← Python project dependencies (UV/Hatchling)
│   ├── .env                     ← API keys (GROQ, AbuseIPDB, VirusTotal)
│   ├── .python-version          ← Pin Python version for UV
│   ├── generate_chaos_logs.py   ← Script to generate realistic attack logs
│   ├── incident_report.md       ← Output: generated by SCRIBE agent
│   ├── data/
│   │   ├── simulation_logs.csv  ← Input: security log data for agents
│   │   └── threat_db.json       ← Local threat intelligence database
│   ├── knowledge/               ← CrewAI knowledge base directory
│   ├── reports/                 ← Additional reports directory
│   └── src/cyberguard/
│       ├── __init__.py
│       ├── crew.py              ← Agent + Crew definitions
│       ├── main.py              ← Entry point: run/train/test/replay
│       ├── config/
│       │   ├── agents.yaml      ← Agent personas, roles, goals, backstories
│       │   └── tasks.yaml       ← Task instructions and expected outputs
│       └── tools/
│           ├── __init__.py      ← Exports all tools
│           ├── custom_tools.py  ← 5 core tools used by agents
│           └── security_tools.py← Legacy security tools (pandas-based)
│
└── frontend/                    ← React + Vite frontend
    ├── index.html               ← HTML entry point
    ├── package.json             ← Node dependencies
    ├── vite.config.ts           ← Vite bundler config
    ├── tailwind.config.ts       ← TailwindCSS config
    ├── tsconfig.json            ← TypeScript config
    └── src/
        ├── main.tsx             ← React app mount point
        ├── App.tsx              ← Router + layout wrapper
        ├── index.css            ← Global styles + CSS variables
        ├── lib/
        │   ├── api.ts           ← All backend API calls (fetch)
        │   └── utils.ts         ← Utility functions (cn, etc.)
        ├── hooks/
        │   ├── useBackend.ts    ← Polls backend status + logs every 3s
        │   ├── useSimulation.ts ← Frontend-only attack simulations
        │   ├── use-toast.ts     ← Toast notification hook
        │   └── use-mobile.tsx   ← Mobile breakpoint detection
        ├── pages/
        │   ├── Index.tsx        ← Root page (renders Dashboard)
        │   ├── Dashboard.tsx    ← Main SOC dashboard
        │   ├── Investigation.tsx← Agent pipeline visualization
        │   ├── Report.tsx       ← Incident report viewer
        │   ├── About.tsx        ← Project info page
        │   └── NotFound.tsx     ← 404 page
        └── components/
            ├── dashboard/
            │   ├── StatCard.tsx      ← Metric card (incidents, risk, logs, status)
            │   ├── ControlPanel.tsx  ← Upload CSV / Simulate / Investigate buttons
            │   ├── AgentFeed.tsx     ← Live scrolling agent log feed
            │   └── IncidentCard.tsx  ← Incident summary card
            ├── layout/
            │   ├── Layout.tsx        ← Page shell with sidebar + header
            │   ├── Sidebar.tsx       ← Navigation sidebar
            │   ├── Header.tsx        ← Top navigation bar
            │   └── Footer.tsx
            └── ui/                   ← Shadcn/UI component library (49 components)
```

---

## Backend Deep Dive

### AI Agents

The backend uses **CrewAI** to orchestrate 6 specialized AI agents that run **sequentially** like an assembly line. Each agent has a unique "persona" defined in `config/agents.yaml`.

| Agent | Code Name | Role | Tool Used |
|-------|-----------|------|-----------|
| 🔵 Sentry | `sentry_agent` | Log Analyst — First line of defense | `analyze_log_anomalies` |
| 🟠 Hunter | `hunter_agent` | Threat Intelligence — Verifies malicious IPs | `check_threat_intelligence` |
| 🟡 Detective | `detective_agent` | Forensic Correlator — Connects attack dots | `build_attack_timeline` |
| 🔴 Judge | `judge_agent` | Risk Scorer — Assigns 0–100 risk score | *(LLM reasoning only)* |
| 🟢 Medic | `medic_agent` | Incident Responder — Generates firewall rules | `execute_containment_playbook` |
| ⚪ Scribe | `scribe_agent` | Report Generator — Writes CISO-level report | *(LLM reasoning only)* |

#### Agent Details

**SENTRY (Log Analyst)**
- Scans all log entries using `analyze_log_anomalies`
- Detects 3 attack types: Brute Force (>5 failed logins from same IP), SQL Injection (regex on endpoint), Port Scanning (>3 unique 404 hits)
- Output: List of suspicious IPs and their attack types

**HUNTER (Threat Intelligence)**
- Takes SENTRY's suspicious IP list
- For every IP, calls `check_threat_intelligence` which queries AbuseIPDB, Shodan/InternetDB, and VirusTotal
- Output: Threat fusion report per IP (Malicious / Safe / Unknown)

**DETECTIVE (Forensic Correlator)**
- Calls `build_attack_timeline` on `data/simulation_logs.csv`
- Reconstructs chronological order of attack events
- Correlates: Did the scan (203.x) happen before the SQL injection (45.x)?
- Output: Forensic narrative with timestamps

**JUDGE (Risk Scorer)**
- Reads Detective's output and computes a numeric Risk Score (0–100)
- Scoring rules:
  - SQL Injection: +50 points
  - Brute Force: +30 points
  - Web Scanning: +10 points
  - Coordinated (multi-vector): +20 points
  - Confirmed malicious IP: +10 points
  - Score >80 → CRITICAL; Score >50 → HIGH
- Output: Final Risk Score + Severity Label + calculation explanation

**MEDIC (Incident Responder)**
- Generates actual Linux `iptables` commands to block malicious IPs
- Example: `iptables -A INPUT -s 192.168.1.55 -j DROP`
- Can also lock compromised user accounts: `usermod -L admin`
- Output: JSON audit log with NETWORK and IDENTITY containment actions

**SCRIBE (Report Generator)**
- Writes a full **Board-Level Cybersecurity Incident Report** in Markdown
- Required sections: Executive Summary, Cyber Kill Chain (3 phases), IOCs, Risk Quantification, Containment & Remediation
- Writes output to `backend/incident_report.md`
- Keywords must include: `Risk Score:`, `Severity:`, `Attack Type:` (for automated parsing)

---

### Agent Tasks

Defined in `config/tasks.yaml`. Each task maps to one agent and specifies:
- Precise step-by-step description
- Expected output format
- Which agent executes it

The tasks run in this order:
```
sentry_task → hunter_task → detective_task → judge_task → medic_task → scribe_task
```

---

### Custom Tools

Defined in `src/cyberguard/tools/custom_tools.py`. These are **@tool-decorated functions** that agents can call.

#### 1. `read_security_logs(file_path)`
- Reads CSV log file and returns formatted string
- Columns: `timestamp`, `ip_address`, `user`, `status`, `endpoint`

#### 2. `analyze_log_anomalies(file_path)` ⭐ (Used by SENTRY)
- **Brute Force Detection**: Counts `Failed_Login` statuses per IP. Flags IPs with >5 failures.
- **SQL Injection Detection**: Regex scans `endpoint` field for patterns: `UNION SELECT`, `OR 1=1`, `DROP TABLE`, `--`, `%27`
- **Port Scan Detection**: Finds IPs that hit >3 different `404_Not_Found` endpoints
- Returns: Categorized threat report string

#### 3. `check_threat_intelligence(ip_address)` ⭐ (Used by HUNTER)
- **AbuseIPDB**: Queries reputation API — returns confidence score (0–100), report count, ISP, country
- **Shodan/InternetDB**: Free, no-key API — returns open ports and vulnerability tags
- **VirusTotal**: Queries malware database — returns vendor detection count and community reputation
- **Fusion Verdict**: Logic-based verdict: HIGH/CRITICAL THREAT → SUSPICIOUS → LOW RISK
- Requires: `ABUSEIPDB_API_KEY`, `VIRUSTOTAL_API_KEY` in `.env`

#### 4. `get_all_threat_intelligence(db_path)` 
- Reads and returns the entire local `data/threat_db.json` threat intelligence database

#### 5. `build_attack_timeline(file_path)` ⭐ (Used by DETECTIVE)
- Filters logs to suspicious events only: `Failed_Login`, `404_Not_Found`, `500_Server_Error`, SQL payloads
- Sorts chronologically by timestamp
- Returns: Forensic timeline string with `[timestamp] IP : status -> endpoint`

#### 6. `execute_containment_playbook(ip_address, compromised_user, attack_type)` ⭐ (Used by MEDIC)
- Generates `iptables -A INPUT -s <ip> -j DROP` command
- Optionally generates `usermod -L <user> && pkill -u <user>` for account lockout
- Logs action to audit trail with playbook ID `PB-99-CRITICAL`
- Returns: JSON audit log with timestamp, status=CONTAINED, actions taken

---

### API Endpoints

All served by `backend/server.py` via FastAPI on **port 8000**.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/run-simulation` | Triggers the full 6-agent CrewAI pipeline in the background |
| `GET`  | `/status` | Returns `{"status": "running"}` or `{"status": "idle"}` |
| `GET`  | `/logs` | Returns raw contents of `data/simulation_logs.csv` (CSV text) |
| `POST` | `/upload-logs` | Accepts a CSV file upload → saves to `data/simulation_logs.csv` → triggers analysis |
| `GET`  | `/report` | Returns raw Markdown text of `incident_report.md` |
| `GET`  | `/report/raw` | Alias for `/report` |
| `GET`  | `/report/structured` | Parses the report and returns JSON with extracted fields |

#### `/report/structured` Response Schema
```json
{
  "incident_id": "string or null",
  "timestamps": { "created": "...", "updated": "..." },
  "attack_type": "string or null",
  "risk_score": "string (0-100) or null",
  "severity": "LOW | MEDIUM | HIGH | CRITICAL or null",
  "source_ip": "string or null",
  "targeted_service": "string or null",
  "evidence": "string or null",
  "recommended_actions": ["action1", "action2"],
  "agent_notes": [{ "agent": "SENTRY", "note": "..." }],
  "timeline": [{ "time": "HH:MM:SS", "event": "..." }]
}
```

---

### Log Generation Script

**`backend/generate_chaos_logs.py`** — Creates a realistic `data/simulation_logs.csv` with mixed normal and attack traffic.

Simulated attackers:
- `192.168.1.55` — Brute Force Bot (30 failed logins in 30 seconds)
- `45.33.22.11` — SQL Injection Specialist (4 sophisticated payloads)
- `203.0.113.8` — Recon Scanner (8 unique path/file probes)

Plus 200 lines of innocent background traffic from normal internal IPs.

```powershell
# Run from the backend directory
cd backend
uv run python generate_chaos_logs.py
```

---

## Frontend Deep Dive

### Pages

#### `/` — Dashboard (`Dashboard.tsx`)
The main SOC command center. Displays:
- **4 Stat Cards**: Active Incidents, Risk Level (%), Logs Analyzed, Backend Status
- **Control Panel**: Upload CSV / Select Attack Type / Run Simulation / Start Investigation
- **Agent Feed**: Live scrolling log of agent activity
- **Incident Card**: Summary of detected incident with risk score and confidence
- **Incident Details Panel**: Timeline, Evidence, Recommended Actions, AI Agent Notes (when report is available)

Polls `/report/structured` every 5 seconds while backend is idle to refresh data automatically.

#### `/investigation` — Investigation (`Investigation.tsx`)
Visual representation of the 6-agent pipeline:
- **Agent Flow Diagram**: Shows SENTRY → HUNTER → DETECTIVE → JUDGE → MEDIC → SCRIBE with arrows
- **Agent Detail Cards**: Each agent with role, description, and color coding
- **How It Works**: Step-by-step explanation of the 4 phases (Ingest → Detect → Assess → Respond)

#### `/report` — Report (`Report.tsx`)
Full incident report viewer:
- **Structured Header**: Incident ID, Risk Score, Severity, Attack Type, Source IP, Service, Created time
- **Recommended Actions list**
- **Agent Notes section**
- **Raw Markdown report**: Full content from `incident_report.md` displayed as pre-formatted text

#### `/about` — About (`About.tsx`)
Project information, tech stack overview, and team details.

---

### Components

#### `ControlPanel.tsx`
- File input (hidden) triggered by "Upload CSV" button → calls `uploadLogs(file)` API
- Attack type dropdown (SSH Brute Force, SQL Injection, Suspicious Login, Malware, Data Exfiltration)
- "Run Simulation" button → triggers frontend demo simulation (no backend needed)
- "Start Investigation" button → calls `POST /run-simulation` on backend
- "Reset System" button → clears state

#### `AgentFeed.tsx`
- Scrolling log feed showing agent activity messages
- Color-coded by type: `info` (blue), `warning` (yellow), `error` (red), `success` (green)
- Shows agent name badge + message + timestamp

#### `IncidentCard.tsx`
- Shows incident type, source IP, location, risk score (visual progress bar), confidence level, status badge
- Action buttons: "View Report", "Download", "View Reasoning"

#### `StatCard.tsx`
- Reusable metric card with icon, title, value, severity color, and subtitle

---

### Hooks

#### `useBackend.ts` (Real-time backend integration)
- Polls `GET /status` and `GET /logs` every **3 seconds**
- Maps CSV log lines into `AgentLog` objects for the Agent Feed
- Provides `start()` function that calls `POST /run-simulation`

#### `useSimulation.ts` (Frontend-only demos)
- Defines 5 pre-scripted attack simulations that run entirely in the browser:
  - SSH Brute Force, SQL Injection, Suspicious Login, Malware Detected, Data Exfiltration
- Replays agent messages one-by-one (800ms delay) for a live feel
- Does NOT require backend — useful for demos

---

## Environment Variables

Create `backend/.env` with the following:

```env
# REQUIRED — Powers the AI agents (LLaMA 3.3 70B)
GROQ_API_KEY=gsk_your_groq_key_here

# OPTIONAL — Enables AbuseIPDB threat intelligence
ABUSEIPDB_API_KEY=your_abuseipdb_key_here

# OPTIONAL — Enables VirusTotal malware lookups
VIRUSTOTAL_API_KEY=your_virustotal_key_here
```

> **Note:** Without `ABUSEIPDB_API_KEY` and `VIRUSTOTAL_API_KEY`, the HUNTER agent will still work — it will use Shodan/InternetDB (free, no key) and skip the keyed services.

---

## Setup & Installation

### Backend Setup

```powershell
cd backend

# Install UV if not already installed
pip install uv

# Install all Python dependencies
uv sync

# Verify setup (optional)
uv run python -c "import fastapi, crewai; print('OK')"
```

### Generate Sample Logs (First Time)

```powershell
# Creates backend/data/simulation_logs.csv
uv run python generate_chaos_logs.py
```

### Frontend Setup

```powershell
cd frontend

# Install Node dependencies
npm install
```

---

## Running the Application

Open **two separate terminal windows**:

### Terminal 1 — Backend

```powershell
cd C:\Users\Manichander\mini-project\backend
uv run uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

✅ Backend ready at: http://localhost:8000  
📖 Swagger docs at: http://localhost:8000/docs

### Terminal 2 — Frontend

```powershell
cd C:\Users\Manichander\mini-project\frontend
npm run dev
```

✅ Frontend ready at: http://localhost:5173

---

## End-to-End Usage Guide

### Option A: Upload Your Own Logs

1. Open **http://localhost:5173**
2. Click **"Upload CSV"** in the Control Panel
3. Select a CSV file with columns: `timestamp, ip_address, user, status, endpoint`
4. The file is saved to `backend/data/simulation_logs.csv` and analysis starts automatically
5. Watch the **Agent Feed** for live progress
6. When **Backend Status** shows "Idle", check the **Incident Card** and navigate to **Report**

### Option B: Use Pre-Generated Logs

1. Generate logs first:
   ```powershell
   cd backend && uv run python generate_chaos_logs.py
   ```
2. Open **http://localhost:5173**
3. Click **"Start Investigation"** — this triggers `POST /run-simulation`
4. Wait ~3–10 minutes (LLM processing with rate limiting at 3 req/min)
5. Check the **Report** page when status returns to Idle

### Option C: Frontend Demo (No Backend Needed)

1. Open **http://localhost:5173** (backend can be offline)
2. Select an attack type from the dropdown (e.g., "SSH Brute Force")
3. Click **"Run Simulation"**
4. Watch the agent feed play out a scripted simulation instantly

---

## Attack Simulations

### Pre-scripted Frontend Simulations (instant, no backend)

| Attack Type | Source IP | Risk Score | Severity |
|-------------|-----------|------------|----------|
| SSH Brute Force | 192.168.1.55 | 92 | CRITICAL |
| SQL Injection | 10.0.0.42 | 78 | HIGH |
| Suspicious Login | 203.45.67.89 | 65 | HIGH |
| Malware (LockBit 3.0) | WORKSTATION-042 | 98 | CRITICAL |
| Data Exfiltration | 45.77.123.45 | 88 | HIGH |

### Real CSV-Based Analysis (backend required)

The `generate_chaos_logs.py` script simulates a **coordinated multi-vector attack**:

```
T+05min  203.0.113.8   → Reconnaissance (port scanning 8 paths)
T+10min  192.168.1.55  → Brute Force (30 failed logins in 30s)
T+25min  45.33.22.11   → SQL Injection (4 sophisticated payloads)
```

Expected Judge output:
- SQL Injection: +50, Brute Force: +30, Scanning: +10, Coordinated: +20 = **110 → CRITICAL**

---

## API Reference

```http
# Health check
GET http://localhost:8000/docs

# Start analysis
POST http://localhost:8000/run-simulation

# Poll status
GET http://localhost:8000/status
# Response: {"status": "running"} or {"status": "idle"}

# Get raw logs (CSV)
GET http://localhost:8000/logs

# Upload custom logs
POST http://localhost:8000/upload-logs
Content-Type: multipart/form-data
Body: file=<your.csv>

# Get raw incident report (Markdown)
GET http://localhost:8000/report

# Get parsed incident report (JSON)
GET http://localhost:8000/report/structured
```

---

## Troubleshooting

### Backend won't start

```powershell
# Check if port 8000 is in use
netstat -ano | findstr :8000

# Kill the process using the PID shown
taskkill /PID <PID> /F
```

### "Groq rate limit" errors

The crew is configured at `max_rpm=3` (3 requests per minute) intentionally. This is because the free Groq tier has a 6,000 token-per-minute limit. Wait for the analysis to complete — it takes longer but will succeed.

### "Log file not found" from agents

Make sure `data/simulation_logs.csv` exists **before** starting the investigation:
```powershell
cd backend
uv run python generate_chaos_logs.py
```

### Frontend can't connect to backend

- Confirm backend is running on port 8000
- Check `frontend/src/lib/api.ts` for the `BASE_URL` constant
- If using a different port, create `frontend/.env`:
  ```env
  VITE_API_BASE_URL=http://localhost:8000
  ```

### CORS errors in browser console

The backend allows origins: `localhost:5173`, `localhost:3000`, `localhost:8080`. If your frontend runs on a different port, add it to the `origins` list in `backend/server.py`.

---

## License

This project is a student/mini-project for educational purposes in AI-powered cybersecurity.

---

*Built with ❤️ using CrewAI, FastAPI, React, and Groq LLaMA 3.3*
