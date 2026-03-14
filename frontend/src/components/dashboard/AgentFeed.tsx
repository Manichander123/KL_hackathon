import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

export interface AgentLog {
  id: string;
  agent: string;
  message: string;
  timestamp: Date;
  type: "info" | "warning" | "success" | "error";
}

interface AgentFeedProps {
  logs: AgentLog[];
}

const agentColors: Record<string, string> = {
  SENTRY: "text-primary",
  HUNTER: "text-high",
  DETECTIVE: "text-medium",
  JUDGE: "text-critical",
  MEDIC: "text-safe",
  SCRIBE: "text-accent",
};

const typeIndicator: Record<string, string> = {
  info: "bg-primary/50",
  warning: "bg-high/50",
  success: "bg-safe/50",
  error: "bg-critical/50",
};

export function AgentFeed({ logs }: AgentFeedProps) {
  const feedRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (feedRef.current) {
      feedRef.current.scrollTo({
        top: feedRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [logs]);


  return (
    <div className="bg-card border border-border rounded-lg overflow-hidden h-full flex flex-col">
      {/* Header */}
      <div className="px-4 py-3 border-b border-border bg-muted/30 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="flex gap-1.5">
            <div className="w-3 h-3 rounded-full bg-critical/70" />
            <div className="w-3 h-3 rounded-full bg-medium/70" />
            <div className="w-3 h-3 rounded-full bg-safe/70" />
          </div>
          <span className="text-sm font-medium text-muted-foreground ml-2">
            Live Agent Feed
          </span>
        </div>
        <span className="text-xs text-muted-foreground font-mono">
          {logs.length} entries
        </span>
      </div>

      {/* Terminal Content */}
      <div
        ref={feedRef}
        className="flex-1 p-4 overflow-y-auto terminal-scroll bg-background/50 relative scanlines"
      >
        {logs.length === 0 ? (
          <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
            <span className="animate-pulse">Waiting for agent activity...</span>
          </div>
        ) : (
          <div className="space-y-1 font-mono text-sm">
            {logs.map((log, index) => (
              <div
                key={log.id}
                className={cn(
                  "flex items-start gap-2 py-1 animate-fade-in",
                  index === logs.length - 1 && "bg-primary/5 -mx-2 px-2 rounded"
                )}
              >
                <div
                  className={cn(
                    "w-1.5 h-1.5 rounded-full mt-2 flex-shrink-0",
                    typeIndicator[log.type]
                  )}
                />
                <span className="text-muted-foreground text-xs flex-shrink-0">
                  {log.timestamp.toLocaleTimeString("en-US", {
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit",
                    hour12: false,
                  })}
                </span>
                <span
                  className={cn(
                    "font-semibold flex-shrink-0",
                    agentColors[log.agent] || "text-foreground"
                  )}
                >
                  [{log.agent}]
                </span>
                <span className="text-foreground/90 break-all">{log.message}</span>
              </div>
            ))}
            <div className="flex items-center gap-1 text-primary pt-2">

              <span className="animate-pulse">▌</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
