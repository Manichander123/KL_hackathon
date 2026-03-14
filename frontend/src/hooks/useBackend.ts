import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AgentLog } from "@/components/dashboard/AgentFeed";
import { fetchLogs, fetchStatus, runSimulation, getStreamUrl } from "@/lib/api";

export function useBackend() {
  const [status, setStatus] = useState<"running" | "idle">("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [sseConnected, setSseConnected] = useState(false);
  const logIdCounter = useRef(0);
  const usingSSE = useRef(false);

  // SSE connection
  useEffect(() => {
    let es: EventSource | null = null;
    let fallbackId: ReturnType<typeof setInterval> | null = null;

    function connectSSE() {
      try {
        es = new EventSource(getStreamUrl());

        es.onopen = () => {
          setSseConnected(true);
          usingSSE.current = true;
          // Stop polling fallback if running
          if (fallbackId) {
            clearInterval(fallbackId);
            fallbackId = null;
          }
        };

        es.onmessage = (event) => {
          try {
            const parsed = JSON.parse(event.data);
            if (parsed.type === "log" && parsed.data) {
              const row = parsed.data;
              const id = `sse-log-${logIdCounter.current++}`;
              const newLog: AgentLog = {
                id,
                agent: "SYSTEM",
                message: `${row.timestamp} | ${row.ip_address} | ${row.user} | ${row.status} | ${row.endpoint}`,
                timestamp: new Date(),
                type: row.status?.includes("Failed") ? "warning" : "info",
              };
              setLogs((prev) => [...prev, newLog]);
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
          // Fall back to polling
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

  // Poll status every 3 seconds (unchanged)
  useEffect(() => {
    const poll = async () => {
      try {
        const s = await fetchStatus();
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

  const statusBadge = useMemo(() => status, [status]);

  return { status: statusBadge, logs, start, sseConnected };
}
