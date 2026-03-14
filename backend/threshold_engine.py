"""
Threshold Engine — evaluates each incoming log row against configurable
thresholds using sliding-window counts. Fires Alert objects when breached.
Alerts are persisted to backend/data/alerts.json.
"""

import json
import logging
import uuid
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"
THRESHOLDS_FILE = DATA_DIR / "thresholds.json"
ALERTS_FILE = DATA_DIR / "alerts.json"
MAX_ALERTS = 10000

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class ThresholdConfig(BaseModel):
    # SSH / Auth
    failed_login_per_ip_per_minute: int = 5
    sudo_escalation_per_hour: int = 3
    new_ssh_key_per_day: int = 1

    # Firewall
    blocked_connections_per_ip_per_minute: int = 10
    unique_ports_scanned_per_ip: int = 5

    # Web
    sqli_attempts_per_ip: int = 1
    http_4xx_per_ip_per_minute: int = 20
    http_5xx_per_minute: int = 10

    # Network
    rogue_device_count: int = 1
    dns_anomaly_per_hour: int = 5

    # General
    same_ip_requests_per_minute: int = 100

    severity_map: Dict[str, str] = Field(default_factory=lambda: {
        "sqli_attempts_per_ip": "CRITICAL",
        "rogue_device_count": "HIGH",
        "failed_login_per_ip_per_minute": "HIGH",
        "blocked_connections_per_ip_per_minute": "HIGH",
        "unique_ports_scanned_per_ip": "HIGH",
        "sudo_escalation_per_hour": "MEDIUM",
        "http_4xx_per_ip_per_minute": "MEDIUM",
        "http_5xx_per_minute": "MEDIUM",
        "dns_anomaly_per_hour": "MEDIUM",
        "new_ssh_key_per_day": "LOW",
        "same_ip_requests_per_minute": "MEDIUM",
    })


class Alert(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    threshold_name: str
    current_value: float
    threshold_value: float
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    ip_address: str = "0.0.0.0"
    description: str = ""
    auto_blocked: bool = False


# ---------------------------------------------------------------------------
# ThresholdEngine
# ---------------------------------------------------------------------------


class ThresholdEngine:
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._config = self._load_config()
        self._alerts: List[dict] = self._load_alerts()

    # ---- Persistence -------------------------------------------------------

    def _load_config(self) -> ThresholdConfig:
        if THRESHOLDS_FILE.exists():
            try:
                raw = json.loads(THRESHOLDS_FILE.read_text())
                return ThresholdConfig(**raw)
            except Exception:
                logger.warning("Corrupt thresholds.json — using defaults")
        cfg = ThresholdConfig()
        self._save_config(cfg)
        return cfg

    def _save_config(self, cfg: ThresholdConfig):
        THRESHOLDS_FILE.write_text(cfg.model_dump_json(indent=2))

    def _load_alerts(self) -> List[dict]:
        if ALERTS_FILE.exists():
            try:
                return json.loads(ALERTS_FILE.read_text())
            except Exception:
                return []
        return []

    def _persist_alert(self, alert: Alert):
        self._alerts.append(alert.model_dump())
        # Rotate: keep only last MAX_ALERTS
        if len(self._alerts) > MAX_ALERTS:
            self._alerts = self._alerts[-MAX_ALERTS:]
        try:
            ALERTS_FILE.write_text(json.dumps(self._alerts, indent=2))
        except Exception as e:
            logger.debug("Alert persistence error: %s", e)

    # ---- Public API --------------------------------------------------------

    def get_thresholds(self) -> ThresholdConfig:
        return self._config

    def update_thresholds(self, new_config: ThresholdConfig):
        self._config = new_config
        self._save_config(new_config)
        logger.info("Thresholds updated and persisted")

    def get_alerts(self, limit: int = 500) -> List[dict]:
        return self._alerts[-limit:]

    def evaluate(self, row: dict, recent_logs: deque) -> Optional[Alert]:
        """Check all thresholds against the new row + recent history."""
        cfg = self._config
        ip = row.get("ip_address", "0.0.0.0")
        status = row.get("status", "")
        now = datetime.utcnow()

        # Helper: count matching rows in window
        def count_in_window(minutes: int = 1, **match) -> int:
            cutoff = now - timedelta(minutes=minutes)
            total = 0
            for r in recent_logs:
                try:
                    ts = datetime.fromisoformat(r.get("timestamp", ""))
                except (ValueError, TypeError):
                    continue
                if ts < cutoff:
                    continue
                if all(r.get(k) == v for k, v in match.items()):
                    total += 1
            return total

        def make_alert(name: str, current: float, threshold: float, desc: str) -> Alert:
            sev = cfg.severity_map.get(name, "MEDIUM")
            a = Alert(
                threshold_name=name,
                current_value=current,
                threshold_value=threshold,
                severity=sev,
                ip_address=ip,
                description=desc,
            )
            self._persist_alert(a)
            return a

        # ---- Failed login per IP per minute --------------------------------
        if status == "Failed_Login":
            cnt = count_in_window(1, ip_address=ip, status="Failed_Login")
            if cnt >= cfg.failed_login_per_ip_per_minute:
                return make_alert(
                    "failed_login_per_ip_per_minute", cnt,
                    cfg.failed_login_per_ip_per_minute,
                    f"{cnt} failed logins from {ip} in last minute"
                )

        # ---- Sudo escalation per hour --------------------------------------
        if status == "Sudo_Escalation":
            cnt = count_in_window(60, ip_address=ip, status="Sudo_Escalation")
            if cnt >= cfg.sudo_escalation_per_hour:
                return make_alert(
                    "sudo_escalation_per_hour", cnt,
                    cfg.sudo_escalation_per_hour,
                    f"{cnt} sudo escalations from {ip} in last hour"
                )

        # ---- Blocked connections per IP per minute -------------------------
        if status == "Blocked_Connection":
            cnt = count_in_window(1, ip_address=ip, status="Blocked_Connection")
            if cnt >= cfg.blocked_connections_per_ip_per_minute:
                return make_alert(
                    "blocked_connections_per_ip_per_minute", cnt,
                    cfg.blocked_connections_per_ip_per_minute,
                    f"{cnt} blocked connections from {ip} in last minute"
                )

        # ---- Port scanning (unique ports per IP) ---------------------------
        if status == "Port_Scan":
            ports = set()
            cutoff = now - timedelta(minutes=5)
            for r in recent_logs:
                try:
                    ts = datetime.fromisoformat(r.get("timestamp", ""))
                except (ValueError, TypeError):
                    continue
                if ts < cutoff:
                    continue
                if r.get("ip_address") == ip and r.get("status") == "Port_Scan":
                    ports.add(r.get("endpoint"))
            if len(ports) >= cfg.unique_ports_scanned_per_ip:
                return make_alert(
                    "unique_ports_scanned_per_ip", len(ports),
                    cfg.unique_ports_scanned_per_ip,
                    f"{ip} scanned {len(ports)} unique ports in 5 minutes"
                )

        # ---- SQL Injection (any = immediate alert) -------------------------
        if status == "SQL_Injection":
            cnt = count_in_window(5, ip_address=ip, status="SQL_Injection")
            if cnt >= cfg.sqli_attempts_per_ip:
                return make_alert(
                    "sqli_attempts_per_ip", cnt,
                    cfg.sqli_attempts_per_ip,
                    f"SQL injection attempt from {ip}"
                )

        # ---- HTTP 4xx per IP per minute ------------------------------------
        if status == "404_Not_Found":
            cnt = count_in_window(1, ip_address=ip, status="404_Not_Found")
            if cnt >= cfg.http_4xx_per_ip_per_minute:
                return make_alert(
                    "http_4xx_per_ip_per_minute", cnt,
                    cfg.http_4xx_per_ip_per_minute,
                    f"{cnt} 4xx errors from {ip} in last minute"
                )

        # ---- HTTP 5xx per minute (global) ----------------------------------
        if status == "500_Server_Error":
            cnt = count_in_window(1, status="500_Server_Error")
            if cnt >= cfg.http_5xx_per_minute:
                return make_alert(
                    "http_5xx_per_minute", cnt,
                    cfg.http_5xx_per_minute,
                    f"{cnt} server errors in last minute"
                )

        # ---- Rogue device --------------------------------------------------
        if status == "Rogue_Device":
            cnt = count_in_window(60, status="Rogue_Device")
            if cnt >= cfg.rogue_device_count:
                return make_alert(
                    "rogue_device_count", cnt,
                    cfg.rogue_device_count,
                    f"Rogue device detected: {ip}"
                )

        # ---- DNS anomaly per hour ------------------------------------------
        if status == "DNS_Anomaly":
            cnt = count_in_window(60, status="DNS_Anomaly")
            if cnt >= cfg.dns_anomaly_per_hour:
                return make_alert(
                    "dns_anomaly_per_hour", cnt,
                    cfg.dns_anomaly_per_hour,
                    f"{cnt} DNS anomalies in last hour"
                )

        # ---- General rate limit per IP per minute --------------------------
        cnt = count_in_window(1, ip_address=ip)
        if cnt >= cfg.same_ip_requests_per_minute:
            return make_alert(
                "same_ip_requests_per_minute", cnt,
                cfg.same_ip_requests_per_minute,
                f"{ip} sent {cnt} requests in last minute"
            )

        return None
