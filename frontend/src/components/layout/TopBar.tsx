import { Shield, Activity } from "lucide-react";
import { useEffect, useState } from "react";

export function TopBar() {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <header className="h-16 border-b border-border bg-card/50 backdrop-blur-sm sticky top-0 z-50">
      <div className="h-full px-6 flex items-center justify-between">
        {/* Left - Logo */}
        <div className="flex items-center gap-3">
          <div className="relative">
            <Shield className="w-8 h-8 text-primary" />
            <div className="absolute inset-0 blur-md bg-primary/30 -z-10" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-gradient-cyber">
              CyberGuard
            </h1>
            <p className="text-xs text-muted-foreground -mt-0.5">
              Autonomous SOC Dashboard
            </p>
          </div>
        </div>

        {/* Right - Status & Time */}
        <div className="flex items-center gap-6">
          {/* System Status */}
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-safe/10 border border-safe/30">
            <span className="status-dot bg-safe" />
            <Activity className="w-3.5 h-3.5 text-safe" />
            <span className="text-sm font-medium text-safe">Online</span>
          </div>

          {/* Date & Time */}
          <div className="text-right">
            <p className="text-sm font-medium text-foreground">
              {time.toLocaleTimeString("en-US", {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
                hour12: false,
              })}
            </p>
            <p className="text-xs text-muted-foreground">
              {time.toLocaleDateString("en-US", {
                weekday: "short",
                month: "short",
                day: "numeric",
                year: "numeric",
              })}
            </p>
          </div>
        </div>
      </div>
    </header>
  );
}
