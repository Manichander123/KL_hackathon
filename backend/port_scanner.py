"""
Port Scanner — runs nmap scans asynchronously, compares results against
an allowlist, and stores scan history. Falls back to mock data if nmap
is not installed.
"""

import asyncio
import json
import logging
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"
ALLOWED_PORTS_FILE = DATA_DIR / "allowed_ports.json"
SCAN_HISTORY_FILE = DATA_DIR / "port_scan_history.json"

DEFAULT_ALLOWED_PORTS = [22, 80, 443, 8000, 5173]
DEFAULT_PORTS = "22,80,443,3306,5432,6379,8080,27017"
MAX_HISTORY = 50


class PortScanner:
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._allowed = self._load_allowed()
        self._nmap_available = shutil.which("nmap") is not None

    def _load_allowed(self) -> List[int]:
        if ALLOWED_PORTS_FILE.exists():
            try:
                return json.loads(ALLOWED_PORTS_FILE.read_text())
            except Exception:
                pass
        self._save_allowed(DEFAULT_ALLOWED_PORTS)
        return DEFAULT_ALLOWED_PORTS

    def _save_allowed(self, ports: List[int]):
        ALLOWED_PORTS_FILE.write_text(json.dumps(sorted(set(ports)), indent=2))

    def _load_history(self) -> List[dict]:
        if SCAN_HISTORY_FILE.exists():
            try:
                return json.loads(SCAN_HISTORY_FILE.read_text())
            except Exception:
                return []
        return []

    def _save_history(self, history: List[dict]):
        SCAN_HISTORY_FILE.write_text(json.dumps(history[-MAX_HISTORY:], indent=2))

    def update_allowed(self, ports: List[int]):
        self._allowed = sorted(set(ports))
        self._save_allowed(self._allowed)
        logger.info("Allowed ports updated: %s", self._allowed)

    def get_allowed(self) -> List[int]:
        return self._allowed

    def get_history(self, limit: int = 10) -> List[dict]:
        return self._load_history()[-limit:]

    async def scan(self, target: str = "localhost", ports: str = DEFAULT_PORTS) -> dict:
        """Run an nmap scan. Falls back to mock data if nmap unavailable."""
        start = datetime.utcnow()

        if not self._nmap_available:
            result = self._mock_scan(target, ports)
            self._store_result(result)
            return result

        try:
            proc = await asyncio.create_subprocess_exec(
                "nmap", "-sV", "--open", "-p", ports, target, "-oX", "-",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)

            if proc.returncode != 0:
                err = stderr.decode(errors="replace")
                logger.warning("nmap error: %s", err)
                result = self._mock_scan(target, ports, note=f"nmap error: {err[:200]}")
                self._store_result(result)
                return result

            open_ports = self._parse_xml(stdout.decode(errors="replace"))
        except asyncio.TimeoutError:
            result = self._mock_scan(target, ports, note="nmap timed out after 120s")
            self._store_result(result)
            return result
        except Exception as e:
            result = self._mock_scan(target, ports, note=str(e))
            self._store_result(result)
            return result

        unexpected = [p for p in open_ports if p["port"] not in self._allowed]
        elapsed = (datetime.utcnow() - start).total_seconds()

        result = {
            "target": target,
            "timestamp": start.isoformat(),
            "scan_time": f"{elapsed:.1f}s",
            "open_ports": open_ports,
            "unexpected_ports": unexpected,
            "allowed_ports": self._allowed,
            "mock_data": False,
        }
        self._store_result(result)
        return result

    def _parse_xml(self, xml_str: str) -> List[dict]:
        """Parse nmap XML output into a list of port dicts."""
        ports = []
        try:
            root = ET.fromstring(xml_str)
            for host in root.findall(".//host"):
                for port_el in host.findall(".//port"):
                    state_el = port_el.find("state")
                    service_el = port_el.find("service")
                    if state_el is not None and state_el.get("state") == "open":
                        ports.append({
                            "port": int(port_el.get("portid", 0)),
                            "protocol": port_el.get("protocol", "tcp"),
                            "state": "open",
                            "service": service_el.get("name", "unknown") if service_el is not None else "unknown",
                            "version": service_el.get("version", "") if service_el is not None else "",
                        })
        except ET.ParseError as e:
            logger.warning("nmap XML parse error: %s", e)
        return ports

    def _mock_scan(self, target: str, ports: str, note: str = "") -> dict:
        """Generate mock scan results when nmap is unavailable."""
        mock_ports = [
            {"port": 22, "protocol": "tcp", "state": "open", "service": "ssh", "version": "OpenSSH 8.9"},
            {"port": 80, "protocol": "tcp", "state": "open", "service": "http", "version": "nginx 1.18"},
            {"port": 8000, "protocol": "tcp", "state": "open", "service": "http-alt", "version": "uvicorn"},
        ]
        unexpected = [p for p in mock_ports if p["port"] not in self._allowed]
        return {
            "target": target,
            "timestamp": datetime.utcnow().isoformat(),
            "scan_time": "0.0s",
            "open_ports": mock_ports,
            "unexpected_ports": unexpected,
            "allowed_ports": self._allowed,
            "mock_data": True,
            "error": note or "nmap not found",
            "install": "sudo apt install nmap",
        }

    def _store_result(self, result: dict):
        history = self._load_history()
        history.append(result)
        self._save_history(history)


# Singleton
port_scanner = PortScanner()
