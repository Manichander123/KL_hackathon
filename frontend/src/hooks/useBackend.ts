import { useCallback, useEffect, useMemo, useState } from "react";
import type { AgentLog } from "@/components/dashboard/AgentFeed";
import { fetchLogs, fetchStatus, runSimulation } from "@/lib/api";

export function useBackend() {
  const [status, setStatus] = useState<"running" | "idle">("idle");
  const [logs, setLogs] = useState<AgentLog[]>([]);

  const poll = useCallback(async () => {
    const [s, l] = await Promise.all([fetchStatus(), fetchLogs().catch(() => "")]);
    setStatus(s.status);
    const lines = l.split(/\r?\n/).filter((x) => x.trim().length > 0);
    const content = lines.slice(1); // drop header if present
    const mapped: AgentLog[] = content.map((line, i) => ({
      id: `backend-log-${i}`,
      agent: "SYSTEM",
      message: line,
      timestamp: new Date(),
      type: "info",
    }));
    setLogs(mapped);
  }, []);

  useEffect(() => {
    poll();
    const id = setInterval(poll, 3000);
    return () => clearInterval(id);
  }, [poll]);

  const start = useCallback(async () => {
    await runSimulation();
    setStatus("running");
  }, []);

  const statusBadge = useMemo(() => status, [status]);

  return { status: statusBadge, logs, start };
}
