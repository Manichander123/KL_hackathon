import asyncio
import csv
import io
import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, BackgroundTasks, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sse_starlette.sse import EventSourceResponse
import re
from typing import Dict, Any, List
from pydantic import BaseModel

from database import connect_to_mongodb, close_mongodb_connection, get_db
import database as db_module
from auth import (
    get_current_user, create_user_in_db, authenticate_user_in_db,
    create_access_token, save_session, delete_session,
    oauth2_scheme,
)

# Ensure the src directory is on the path to import the package
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(CURRENT_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cyberguard.main import run as run_crew  # noqa: E402
from cyberguard.crew import ACTIVE_LLM_BACKEND, ACTIVE_LLM_MODEL  # noqa: E402
from log_watcher import (  # noqa: E402
    start_watcher, subscribe, unsubscribe,
    subscribe_alerts, unsubscribe_alerts,
    replay_buffer, set_on_new_row, broadcast_alert, set_session_active as set_log_session_active,
)

from tail_watcher import start_watcher as _legacy_start_watcher  # noqa: E402  # keep import for compat
from anomaly_detector import AnomalyDetector  # noqa: E402
from auto_responder import execute_response, get_audit_log  # noqa: E402
from redis_pipeline import publisher as redis_publisher  # noqa: E402
from threshold_engine import ThresholdEngine, ThresholdConfig, Alert  # noqa: E402
from alert_mailer import alert_mailer  # noqa: E402
from port_scanner import port_scanner  # noqa: E402
import pandas as pd  # noqa: E402

# Shared anomaly detector instance
anomaly_detector = AnomalyDetector()

# Threshold engine instance
threshold_engine = ThresholdEngine()

# Anomaly summary string injected into SENTRY agent context
anomaly_context: Optional[str] = None

# Default dry-run mode from env
AUTO_RESPOND_DRY_RUN = os.environ.get("AUTO_RESPOND_DRY_RUN", "true").strip().lower() != "false"

# Incident counter (loaded from DB on startup)
_incident_counter: int = 0

# Session state tracking
_session_active: bool = False
_current_incident_md: Optional[str] = None
_current_structured_report: Optional[Dict[str, Any]] = None
_current_logs_content: Optional[str] = None


def _threshold_callback(row: dict):
    """Called by log_watcher for every new row — evaluate thresholds and email."""
    alert = threshold_engine.evaluate(row, replay_buffer)
    if alert is not None:
        alert_dict = alert.model_dump()
        broadcast_alert(alert_dict)
        # Fire-and-forget email (runs in thread pool)
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(alert_mailer.send_alert(alert_dict), loop)
        except Exception:
            pass


async def _periodic_port_scan():
    """Run port scan every 30 minutes."""
    while True:
        await asyncio.sleep(1800)  # 30 min
        try:
            await port_scanner.scan()
        except Exception:
            pass


async def _init_incident_counter():
    """Set incident counter from last incident in DB."""
    global _incident_counter
    if db_module.incidents_collection is not None:
        try:
            last = await db_module.incidents_collection.find_one(
                sort=[("_id", -1)]
            )
            if last and last.get("incident_id"):
                parts = last["incident_id"].split("-")
                if len(parts) >= 3:
                    _incident_counter = int(parts[-1])
        except Exception:
            pass


def _next_incident_id() -> str:
    global _incident_counter
    _incident_counter += 1
    year = datetime.utcnow().year
    return f"INC-{year}-{_incident_counter:03d}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Connect to MongoDB (graceful — works without it)
    await connect_to_mongodb()
    await _init_incident_counter()

    # Cleanup legacy session files on startup to ensure a clean slate
    for filename in ["incident_report.md", "data/simulation_logs.csv"]:
        path = os.path.join(CURRENT_DIR, filename)
        if os.path.exists(path):
            try:
                os.remove(path)
                print(f"Cleaned up legacy file: {filename}")
            except Exception as e:
                print(f"Failed to cleanup {filename}: {e}")
    
    # Initialize log_watcher session state
    set_log_session_active(False)
    print(f"Server started — _session_active = {_session_active}")
    csv_check_path = os.path.join(CURRENT_DIR, "data", "simulation_logs.csv")
    print(f"simulation_logs.csv exists: {os.path.exists(csv_check_path)}")
    # Connect to Redis (graceful — works without it)
    await redis_publisher.connect()
    # Wire threshold engine into log watcher pipeline
    set_on_new_row(_threshold_callback)
    # Start the live log ingestor as a background task
    watcher_task = asyncio.create_task(start_watcher())
    scan_task = asyncio.create_task(_periodic_port_scan())
    yield
    scan_task.cancel()
    watcher_task.cancel()
    for t in (watcher_task, scan_task):
        try:
            await t
        except asyncio.CancelledError:
            pass
    await redis_publisher.close()
    await close_mongodb_connection()


app = FastAPI(title="Cyberguard API", version="1.0.0", lifespan=lifespan)

# CORS for local frontend (include 8080 for alternate dev server port)
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Simple in-memory status flag
_status: str = "idle"


# ──────────────────────────────────────────────────────────────────────────────
# Helper: serialize ObjectId
# ──────────────────────────────────────────────────────────────────────────────

def _serialize_doc(doc: dict) -> dict:
    """Convert MongoDB document to JSON-safe dict (ObjectId → str)."""
    if doc is None:
        return {}
    d = dict(doc)
    if "_id" in d:
        d["id"] = str(d.pop("_id"))
    # Recursively convert datetime fields
    for k, v in d.items():
        if isinstance(v, datetime):
            d[k] = v.isoformat()
    return d


@app.get("/session-status")
def get_session_status():
    global _session_active
    return {"session_active": _session_active}


# ──────────────────────────────────────────────────────────────────────────────
# Simulation & Report Logic
# ──────────────────────────────────────────────────────────────────────────────

async def _run_simulation_task():
    global _status, anomaly_context, _session_active, _current_incident_md, _current_structured_report
    try:
        _status = "running"
        _session_active = True
        set_log_session_active(True)
        _current_incident_md = None
        _current_structured_report = None
        print("Starting CrewAI pipeline...")

        # Run anomaly detection on current logs before passing to crew
        csv_path = os.path.join(CURRENT_DIR, "data", "simulation_logs.csv")
        if os.path.exists(csv_path):
            try:
                import anyio
                df = pd.read_csv(csv_path)
                df = await anyio.to_thread.run_sync(anomaly_detector.score_dataframe, df)
                summary = anomaly_detector.get_summary()
                if summary["anomalous_ips"]:
                    anomaly_context = (
                        "Pre-analysis anomaly detection flagged the following IPs as anomalous: "
                        + ", ".join(summary["anomalous_ips"])
                    )
                    os.environ["ANOMALY_CONTEXT"] = anomaly_context
                else:
                    anomaly_context = None
                    os.environ.pop("ANOMALY_CONTEXT", None)
            except Exception:
                pass

        # Call existing business logic (do not modify)
        import anyio
        await anyio.to_thread.run_sync(run_crew)
        
        print("CrewAI pipeline completed")

        # After crew completes, run auto-response engine
        report_path = os.path.join(CURRENT_DIR, "incident_report.md")
        if os.path.exists(report_path):
            try:
                with open(report_path, "r", encoding="utf-8") as f:
                    md = f.read()
                structured = _parse_report_md(md)
                await anyio.to_thread.run_sync(lambda: execute_response(structured, dry_run=AUTO_RESPOND_DRY_RUN))

                # --- Save to MongoDB ---
                print("Attempting to save incident to MongoDB...")
                await _save_incident_and_report(md, structured)
                
                # Update current session data
                _current_incident_md = md
                _current_structured_report = structured
            except Exception as e:
                print("Error saving to MongoDB:", str(e))
    finally:
        _status = "idle"


async def _save_incident_and_report(md_content: str, structured: dict):
    """Persist incident and report to MongoDB after simulation."""
    if db_module.incidents_collection is None:
        print("Error saving to MongoDB: Database connection is None")
        return
    try:
        inc_id = _next_incident_id()
        risk_raw = structured.get("risk_score")
        risk_score = int(risk_raw) if risk_raw and str(risk_raw).isdigit() else 0

        agent_notes_list = []
        for note in structured.get("agent_notes", []):
            if isinstance(note, dict):
                agent_notes_list.append(f"[{note.get('agent', '')}] {note.get('note', '')}")
            else:
                agent_notes_list.append(str(note))
                
        severity_val = structured.get("severity", "")
        if severity_val:
            severity_val = str(severity_val).upper()

        incident_doc = {
            "incident_id": inc_id,
            "attack_type": structured.get("attack_type", ""),
            "risk_score": risk_score,
            "severity": severity_val,
            "source_ip": structured.get("source_ip", ""),
            "timestamp": datetime.utcnow(),
            "status": "open",
            "agent_notes": agent_notes_list,
        }
        result = await db_module.incidents_collection.insert_one(incident_doc)
        print(f"Incident saved with ID: {result.inserted_id}")

        report_doc = {
            "incident_id": inc_id,
            "markdown_content": md_content,
            "structured_json": structured,
            "created_at": datetime.utcnow(),
            "created_by": "system",
        }
        await db_module.reports_collection.insert_one(report_doc)
    except Exception as e:
        print("Error saving to MongoDB:", str(e))


# ──────────────────────────────────────────────────────────────────────────────
# Existing Endpoints (Protected / Public as specified)
# ──────────────────────────────────────────────────────────────────────────────

@app.post("/run-simulation")
async def run_simulation(background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    global _status, _session_active
    if _status == "running":
        raise HTTPException(status_code=409, detail="Simulation already running")
    _session_active = True
    set_log_session_active(True)
    background_tasks.add_task(_run_simulation_task)
    return {"accepted": True}


@app.get("/logs", response_class=PlainTextResponse)
def get_logs(path: Optional[str] = None):
    global _session_active
    if not _session_active:
        return PlainTextResponse("timestamp,ip_address,user,status,endpoint\n", media_type="text/csv")
        
    # Default path inferred from tools usage
    logs_path = path or os.path.join(CURRENT_DIR, "data", "simulation_logs.csv")
    if not os.path.isabs(logs_path):
        logs_path = os.path.abspath(logs_path)
    if not os.path.exists(logs_path):
        return PlainTextResponse("timestamp,ip_address,user,status,endpoint\n", media_type="text/csv")
    try:
        print(f"GET /logs called — _session_active = {_session_active}")
        with open(logs_path, "r", encoding="utf-8") as f:
            content = f.read()
            line_count = len(content.strip().split("\n")) - 1 if content.strip() else 0
            print(f"Returning {line_count} log entries")
        return PlainTextResponse(content, media_type="text/csv; charset=utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/report", response_class=PlainTextResponse)
def get_report(path: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    global _session_active, _current_incident_md
    if not _session_active or not _current_incident_md:
        return PlainTextResponse("", media_type="text/markdown")
        
    report_path = path or os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.isabs(report_path):
        report_path = os.path.abspath(report_path)
    if not os.path.exists(report_path):
        return PlainTextResponse(_current_incident_md, media_type="text/markdown")
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            content = f.read()
        return PlainTextResponse(content, media_type="text/markdown; charset=utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/status")
def get_status():
    global _status, _session_active
    return {"status": _status, "session_active": _session_active}


@app.get("/test-db")
async def test_db():
    if db_module.incidents_collection is None:
        return {"status": "error", "message": "MongoDB is not connected"}
    try:
        test_doc = {
            "incident_id": "INC-TEST-001",
            "attack_type": "Test Attack",
            "risk_score": 50,
            "severity": "MEDIUM",
            "source_ip": "127.0.0.1",
            "timestamp": datetime.utcnow(),
            "status": "open",
            "agent_notes": ["This is a test note"]
        }
        result = await db_module.incidents_collection.insert_one(test_doc)
        return {
            "status": "success",
            "message": "Test document inserted successfully",
            "inserted_id": str(result.inserted_id),
            "collection": "incidents",
            "database": "cyberguard_db"
        }
    except Exception as e:
        return {"status": "error", "message": f"Insert failed: {str(e)}"}

@app.get("/db-status")
async def db_status():
    if db_module.db is None:
        return {
            "mongodb_connected": False,
            "database": None,
            "collections": [],
            "incidents_count": 0
        }
    try:
        collections = await db_module.db.list_collection_names()
        count = await db_module.incidents_collection.count_documents({})
        return {
            "mongodb_connected": True,
            "database": "cyberguard_db",
            "collections": collections,
            "incidents_count": count
        }
    except Exception as e:
        return {
            "mongodb_connected": False,
            "error": str(e)
        }


@app.get("/llm-status")
async def get_llm_status():
    """Return current LLM backend info and Ollama availability."""
    import httpx
    ollama_available = False
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get("http://localhost:11434/api/tags")
            ollama_available = resp.status_code == 200
    except Exception:
        pass
    return {
        "backend": ACTIVE_LLM_BACKEND,
        "model": ACTIVE_LLM_MODEL,
        "ollama_available": ollama_available,
    }


@app.get("/anomaly-report")
def get_anomaly_report():
    """Return the anomaly detection summary from the last scoring run in current session."""
    global _session_active
    if not _session_active:
        return {"anomalous_count": 0, "anomalous_ips": [], "total_logs": 0}
    return anomaly_detector.get_summary()


@app.post("/upload-logs")
async def upload_logs(background_tasks: BackgroundTasks, file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    """Accept a CSV upload, persist rows to MongoDB logs collection, then trigger the pipeline."""
    global _session_active
    _session_active = True
    set_log_session_active(True)
    try:
        data_dir = os.path.join(CURRENT_DIR, "data")
        os.makedirs(data_dir, exist_ok=True)
        dest_path = os.path.join(data_dir, "simulation_logs.csv")
        raw = file.file.read()
        with open(dest_path, "wb") as out:
            out.write(raw)

        # Parse CSV and save each row to MongoDB logs collection
        if db_module.logs_collection is not None:
            try:
                text = raw.decode("utf-8", errors="replace")
                reader = csv.DictReader(io.StringIO(text))
                docs = []
                for row in reader:
                    doc = {
                        "timestamp": row.get("timestamp") or row.get("Timestamp"),
                        "ip_address": row.get("ip_address") or row.get("source_ip") or row.get("IP"),
                        "user": row.get("user") or row.get("username") or row.get("User"),
                        "status": row.get("status") or row.get("Status") or row.get("action"),
                        "endpoint": row.get("endpoint") or row.get("url") or row.get("path"),
                        "uploaded_at": datetime.utcnow(),
                        "session_id": str(current_user.get("id", "")),
                    }
                    docs.append(doc)
                if docs:
                    await db_module.logs_collection.insert_many(docs)
            except Exception as e:
                print(f"⚠️  Failed to parse CSV rows into MongoDB: {e}")

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")

    # Trigger the pipeline without blocking
    background_tasks.add_task(_run_simulation_task)
    return {"accepted": True}


@app.get("/report/raw", response_class=PlainTextResponse)
def get_report_raw(path: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    return get_report(path, current_user)


def _parse_report_md(md_text: str) -> Dict[str, Any]:
    """Parse key fields from the incident_report.md without modifying it."""
    def find(pattern: str, flags=0) -> Optional[str]:
        m = re.search(pattern, md_text, flags)
        return m.group(1).strip() if m else None

    risk_score = (
        find(r"(?i)risk\s*score\s*[:\*\-]+\s*(\d+)")
        or find(r"(?i)total\s*risk\s*score\s*[:\*]+\s*(\d+)")
        or find(r"(?i)(\d{1,3})\s*/\s*100")
    )
    severity = (
        find(r"(?i)severity\s*[:\-]\s*(.+)")
        or find(r"(?i)\*\*(low|medium|high|critical)\s*severity\*\*", re.IGNORECASE)
    )
    if severity:
        severity = severity.strip().upper() if isinstance(severity, str) else severity

    structured: Dict[str, Any] = {
        "incident_id": find(r"(?i)incident\s*id\s*[:\-]\s*(.+)"),
        "timestamps": {
            "created": find(r"(?i)created\s*[:\-]\s*(.+)"),
            "updated": find(r"(?i)updated\s*[:\-]\s*(.+)"),
        },
        "attack_type": find(r"(?i)attack\s*type\s*[:\-]\s*(.+)") or find(r"(?i)(brute\s*force|sql\s*injection|port\s*scan|web\s*scanning|reconnaissance[^\n]*)", re.IGNORECASE),
        "risk_score": risk_score,
        "severity": severity or find(r"(?i)severity\s*label\s*[:\-]\s*(.+)"),
        "source_ip": find(r"(?i)(?:source\s*ip|ip\s*address|indicators\s*of\s*compromise|iocs)\s*[:\-]\s*([\d\.\s,]+)", re.MULTILINE) or find(r"(?:\*\*)?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?:\*\*)?\s*[:\-]"),
        "targeted_service": find(r"(?i)(?:target(?:ed)?\s*service|service|weaponization\s*&\s*delivery)\s*[:\-]\s*(.+)"),
        "evidence": None,
        "recommended_actions": [],
        "agent_notes": [],
        "timeline": [],
    }

    evidence_match = re.search(r"(?is)^(?:#+\s*)?evidence.*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
    if evidence_match:
        structured["evidence"] = evidence_match.group(1).strip()
    else:
        tech_match = re.search(r"(?is)^(?:#+\s*)?technical\s*details.*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
        if tech_match:
            structured["evidence"] = tech_match.group(1).strip()

    actions_match = re.search(r"(?is)^(?:#+\s*)?(recommended\s*actions|remediation).*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
    if actions_match:
        actions_block = actions_match.group(2)
        actions = [
            re.sub(r"^[\-\*\d\.)\s]+", "", line).strip()
            for line in actions_block.splitlines()
            if line.strip().startswith(("-", "*", "1.", "2.", "3."))
        ]
        structured["recommended_actions"] = [a for a in actions if a]

    notes = re.findall(r"^\s*\[(\w+)\]\s*[:\-]?\s*(.+)$", md_text, re.MULTILINE)
    if notes:
        structured["agent_notes"] = [{"agent": a, "note": t.strip()} for a, t in notes]

    timeline = re.findall(r"^\s*(\d{2}:\d{2}:\d{2})\s*[-–]\s*(.+)$", md_text, re.MULTILINE)
    if timeline:
        structured["timeline"] = [{"time": t, "event": e.strip()} for t, e in timeline]

    return structured


@app.get("/report/structured")
def get_report_structured(path: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    global _session_active, _current_structured_report
    if not _session_active or not _current_structured_report:
        return {}
        
    report_path = path or os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.isabs(report_path):
        report_path = os.path.abspath(report_path)
    if not os.path.exists(report_path):
        return _current_structured_report or {}
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            md = f.read()
        return _parse_report_md(md)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/reset-session")
async def reset_session(current_user: dict = Depends(get_current_user)):
    """Reset the current session state and cleanup local files."""
    global _session_active, _current_incident_md, _current_structured_report, anomaly_context
    _session_active = False
    set_log_session_active(False)
    _current_incident_md = None
    _current_structured_report = None
    anomaly_context = None
    os.environ.pop("ANOMALY_CONTEXT", None)
    
    # Cleanup local files
    for filename in ["incident_report.md", "data/simulation_logs.csv"]:
        path = os.path.join(CURRENT_DIR, filename)
        if os.path.exists(path):
            try:
                os.remove(path)
            except:
                pass
                
    return {"message": "Session reset successfully"}


# ──────────────────────────────────────────────────────────────────────────────
# Auth Endpoints (MongoDB-backed)
# ──────────────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str


@app.post("/auth/register")
async def register(req: RegisterRequest):
    try:
        await create_user_in_db(name=req.name, email=req.email, password=req.password)
        return {"message": "Account created successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.post("/auth/login")
async def login(req: LoginRequest):
    user = await authenticate_user_in_db(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    user_id_str = str(user["_id"])
    access_token = create_access_token(data={"sub": user["email"], "user_id": user_id_str})
    await save_session(user_id=user_id_str, token=access_token)
    return {
        "token": access_token,
        "name": user["name"],
        "email": user["email"],
        "role": user.get("role", "analyst"),
    }


# Keep legacy endpoints for backward compatibility
@app.post("/auth/signup")
async def signup(req: RegisterRequest):
    return await register(req)

@app.post("/auth/signin")
async def signin(req: LoginRequest):
    return await login(req)


@app.post("/auth/logout")
async def logout(current_user: dict = Depends(get_current_user), token: str = Depends(oauth2_scheme)):
    await delete_session(token)
    return {"message": "Logged out successfully"}


@app.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user


# ──────────────────────────────────────────────────────────────────────────────
# Incidents & Logs Endpoints (MongoDB)
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/incidents")
async def get_incidents(current_user: dict = Depends(get_current_user)):
    """Fetch all past incidents sorted by timestamp descending."""
    if db_module.incidents_collection is None:
        return []
    cursor = db_module.incidents_collection.find().sort("timestamp", -1)
    results = []
    async for doc in cursor:
        results.append(_serialize_doc(doc))
    return results


@app.get("/incidents/{incident_id}")
async def get_incident(incident_id: str, current_user: dict = Depends(get_current_user)):
    """Fetch one incident by incident_id field."""
    if db_module.incidents_collection is None:
        raise HTTPException(status_code=503, detail="Database unavailable")
    doc = await db_module.incidents_collection.find_one({"incident_id": incident_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return _serialize_doc(doc)


@app.delete("/incidents/{incident_id}")
async def delete_incident(incident_id: str, current_user: dict = Depends(get_current_user)):
    """Delete one incident (admin only)."""
    if db_module.incidents_collection is None:
        raise HTTPException(status_code=503, detail="Database unavailable")
    result = await db_module.incidents_collection.delete_one({"incident_id": incident_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {"message": f"Incident {incident_id} deleted"}


@app.get("/db-logs")
async def get_db_logs(limit: int = 100, current_user: dict = Depends(get_current_user)):
    """Fetch last N log entries from MongoDB logs collection."""
    if db_module.logs_collection is None:
        return []
    cursor = db_module.logs_collection.find().sort("_id", -1).limit(limit)
    results = []
    async for doc in cursor:
        results.append(_serialize_doc(doc))
    return results


# ──────────────────────────────────────────────────────────────────────────────
# SSE stream — live log rows from tail_watcher
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/stream")
async def stream_logs():
    """Server-Sent Events endpoint streaming new log rows in real time."""
    q = subscribe()
    event_id = 0

    async def event_generator():
        nonlocal event_id
        try:
            while True:
                if not _session_active:
                    await asyncio.sleep(1.0)
                    continue
                    
                try:
                    row = await asyncio.wait_for(q.get(), timeout=30.0)
                    event_id += 1
                    yield {
                        "event": "message",
                        "id": str(row.get("id", event_id)),
                        "retry": 3000,
                        "data": json.dumps({"type": "log", "data": row, "id": row.get("id", event_id)}),
                    }
                except asyncio.TimeoutError:
                    yield {"comment": "keepalive"}
        except asyncio.CancelledError:
            pass
        finally:
            unsubscribe(q)

    return EventSourceResponse(event_generator())


@app.get("/stream/replay")
async def stream_replay(limit: int = 100):
    """Return last N events from the replay buffer as an SSE burst for reconnection catch-up."""
    limit = min(limit, 10000)
    items = list(replay_buffer)[-limit:]

    async def replay_generator():
        for row in items:
            yield {
                "event": "message",
                "id": str(row.get("id", 0)),
                "data": json.dumps({"type": "log", "data": row, "id": row.get("id", 0)}),
            }

    return EventSourceResponse(replay_generator())


# ──────────────────────────────────────────────────────────────────────────────
# Auto-Response Engine endpoints
# ──────────────────────────────────────────────────────────────────────────────

class AutoRespondRequest(BaseModel):
    dry_run: bool = True


@app.post("/auto-respond")
def trigger_auto_respond(body: AutoRespondRequest):
    """Manually trigger auto-response with configurable dry_run flag."""
    report_path = os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail="No incident report found")
    with open(report_path, "r", encoding="utf-8") as f:
        md = f.read()
    structured = _parse_report_md(md)
    actions = execute_response(structured, dry_run=body.dry_run)
    return {"actions": actions}


@app.get("/response-audit")
def get_response_audit():
    """Return the full auto-response audit log."""
    return get_audit_log()


# ──────────────────────────────────────────────────────────────────────────────
# Threshold Engine & Alerts endpoints
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/thresholds")
def get_thresholds():
    """Return current threshold configuration."""
    return threshold_engine.get_thresholds().model_dump()


@app.put("/thresholds")
def update_thresholds(config: ThresholdConfig):
    """Update and hot-reload threshold configuration."""
    threshold_engine.update_thresholds(config)
    return {"status": "updated", "thresholds": config.model_dump()}


@app.get("/alerts")
def get_alerts(limit: int = 500):
    """Return last N alerts."""
    return threshold_engine.get_alerts(limit=limit)


@app.get("/alerts/live")
async def alerts_live():
    """Server-Sent Events stream of new alerts as they fire."""
    q = subscribe_alerts()

    async def alert_generator():
        try:
            while True:
                try:
                    alert_dict = await asyncio.wait_for(q.get(), timeout=30.0)
                    yield {
                        "event": "alert",
                        "id": alert_dict.get("id", ""),
                        "retry": 3000,
                        "data": json.dumps(alert_dict, default=str),
                    }
                except asyncio.TimeoutError:
                    yield {"comment": "keepalive"}
        except asyncio.CancelledError:
            pass
        finally:
            unsubscribe_alerts(q)

    return EventSourceResponse(alert_generator())


# ──────────────────────────────────────────────────────────────────────────────
# SMTP Email Alerting endpoints
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/smtp-status")
def smtp_status():
    """Return SMTP configuration status."""
    return alert_mailer.status()


@app.post("/test-email")
async def test_email():
    """Send a test alert email."""
    result = await alert_mailer.test_connection()
    return result


# ──────────────────────────────────────────────────────────────────────────────
# Port Scanner endpoints
# ──────────────────────────────────────────────────────────────────────────────

class ScanPortsRequest(BaseModel):
    target: str = "localhost"
    ports: str = "22,80,443,3306,5432,6379,8080,27017"


@app.post("/scan-ports")
async def scan_ports(body: ScanPortsRequest = ScanPortsRequest()):
    """Trigger an immediate nmap port scan."""
    return await port_scanner.scan(target=body.target, ports=body.ports)


@app.get("/port-scan-history")
def port_scan_history(limit: int = 10):
    """Return last N port scan results."""
    return port_scanner.get_history(limit=limit)


class AllowedPortsRequest(BaseModel):
    ports: List[int]


@app.put("/allowed-ports")
def update_allowed_ports(body: AllowedPortsRequest):
    """Update the allowed ports allowlist."""
    port_scanner.update_allowed(body.ports)
    return {"status": "updated", "allowed_ports": port_scanner.get_allowed()}
