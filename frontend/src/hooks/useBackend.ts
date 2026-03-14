import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AgentLog } from "@/components/dashboard/AgentFeed";
import { fetchLogs, fetchStatus, runSimulation, resetSession, getStreamUrl, getAlertsLiveUrl } from "@/lib/api";

export interface LiveAlert {
  id: string;
  timestamp: string;
  threshold_name: string;
  current_value: number;
  threshold_value: number;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  ip_address: string;
  description: string;
  auto_blocked: boolean;
}

export interface LiveLogRow {
  timestamp: string;
  ip_address: string;
  user: string;
  status: string;
  endpoint: string;
  source_log?: string;
  raw_line?: string;
  country?: string;
  city?: string;
  id?: number;
}

export function useBackend() {
  const [status, setStatus] = useState<"running" | "idle">("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [liveRows, setLiveRows] = useState<LiveLogRow[]>([]);
  const [liveAlerts, setLiveAlerts] = useState<LiveAlert[]>([]);
  const [sseConnected, setSseConnected] = useState(false);
  const logIdCounter = useRef(0);
  const usingSSE = useRef(false);

  // SSE connection for logs
  useEffect(() => {
    let es: EventSource | null = null;
    let fallbackId: ReturnType<typeof setInterval> | null = null;

    function connectSSE() {
      try {
        es = new EventSource(getStreamUrl());

        es.onopen = () => {
          setSseConnected(true);
          usingSSE.current = true;
          if (fallbackId) {
            clearInterval(fallbackId);
            fallbackId = null;
          }
        };

        es.onmessage = (event) => {
          try {
            const parsed = JSON.parse(event.data);
            if (parsed.type === "log" && parsed.data) {
              const row = parsed.data as LiveLogRow;
              const id = `sse-log-${logIdCounter.current++}`;
              const newLog: AgentLog = {
                id,
                agent: "SYSTEM",
                message: `${row.timestamp} | ${row.ip_address} | ${row.user} | ${row.status} | ${row.endpoint}`,
                timestamp: new Date(),
                type: row.status?.includes("Failed") || row.status?.includes("SQL") ? "warning" : "info",
              };
              setLogs((prev) => [...prev.slice(-500), newLog]);
              setLiveRows((prev) => [...prev.slice(-500), row]);
            }
          } catch {
            // ignore parse errors
          }
        };

        es.onerror = () => {
          setSseConnected(false);
          usingSSE.current = false;
          es?.close();
          es = null;
          startPolling();
        };
      } catch {
        startPolling();
      }
    }

    function startPolling() {
      if (fallbackId) return;
      fallbackId = setInterval(async () => {
        try {
          const l = await fetchLogs();
          const lines = l.split(/\r?\n/).filter((x) => x.trim().length > 0);
          const content = lines.slice(1);
          const mapped: AgentLog[] = content.map((line, i) => ({
            id: `backend-log-${i}`,
            agent: "SYSTEM",
            message: line,
            timestamp: new Date(),
            type: "info",
          }));
          setLogs(mapped);
        } catch {
          // ignore
        }
      }, 3000);
    }

    connectSSE();

    return () => {
      es?.close();
      if (fallbackId) clearInterval(fallbackId);
    };
  }, []);

  // SSE connection for alerts
  useEffect(() => {
    let alertEs: EventSource | null = null;

    function connectAlerts() {
      try {
        alertEs = new EventSource(getAlertsLiveUrl());

        alertEs.addEventListener("alert", (event) => {
          try {
            const alert = JSON.parse((event as MessageEvent).data) as LiveAlert;
            setLiveAlerts((prev) => [...prev.slice(-500), alert]);
          } catch {
            // ignore
          }
        });

        alertEs.onerror = () => {
          alertEs?.close();
          alertEs = null;
          // Retry after 5 seconds
          setTimeout(connectAlerts, 5000);
        };
      } catch {
        setTimeout(connectAlerts, 5000);
      }
    }

    connectAlerts();

    return () => {
      alertEs?.close();
    };
  }, []);

  // Poll status every 3 seconds (unchanged)
  useEffect(() => {
    const poll = async () => {
      try {
        const s = await fetchStatus();
        console.log('session_active from backend:', s.session_active);
        setStatus(s.status);
      } catch {
        // ignore
      }
    };
    poll();
    const id = setInterval(poll, 3000);
    return () => clearInterval(id);
  }, []);


  // If not using SSE, also fetch initial logs
  useEffect(() => {
    if (usingSSE.current) return;
    fetchLogs()
      .then((l) => {
        const lines = l.split(/\r?\n/).filter((x) => x.trim().length > 0);
        console.log('fetchLogs called — logs returned:', lines.length - 1);
        const content = lines.slice(1);
        const mapped: AgentLog[] = content.map((line, i) => ({
          id: `backend-log-${i}`,
          agent: "SYSTEM",
          message: line,
          timestamp: new Date(),
          type: "info",
        }));
        setLogs(mapped);
      })
      .catch(() => {});
  }, []);


  const start = useCallback(async () => {
    await runSimulation();
    setStatus("running");
  }, []);

  const reset = useCallback(async () => {
    try {
      await resetSession();
    } catch (err) {
      console.error("Failed to reset session on backend:", err);
    }
    setLogs([]);
    setLiveRows([]);
    setLiveAlerts([]);
    setStatus("idle");
  }, []);

  const statusBadge = useMemo(() => status, [status]);

  return { status: statusBadge, logs, liveRows, liveAlerts, start, reset, sseConnected };
}
