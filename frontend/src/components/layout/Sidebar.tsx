import { NavLink, useNavigate } from "react-router-dom";

import {
  LayoutDashboard,
  Search,
  FileText,
  Info,
  Bot,
  ChevronLeft,
  ChevronRight,
  Home,
  Radio,
  LogOut,
  History,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useState } from "react";
import { useAuth } from "@/context/AuthContext";

const navItems = [
  { to: "/home", icon: Home, label: "Home" },
  { to: "/dashboard", icon: LayoutDashboard, label: "Dashboard" },

  { to: "/monitor", icon: Radio, label: "Live Monitor" },
  { to: "/investigation", icon: Search, label: "Investigation" },
  { to: "/report", icon: FileText, label: "Reports" },
  { to: "/history", icon: History, label: "History" },
  { to: "/about", icon: Info, label: "Architecture" },
];

export function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const { logout } = useAuth();
  const navigate = useNavigate();

  return (
    <aside
      className={cn(
        "bg-sidebar border-r border-sidebar-border flex flex-col transition-all duration-300",
        collapsed ? "w-16" : "w-56"
      )}
    >
      {/* Toggle Button */}
      <button
        onClick={() => setCollapsed(!collapsed)}
        className="absolute -right-3 top-20 z-50 w-6 h-6 rounded-full bg-card border border-border flex items-center justify-center text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
      >
        {collapsed ? (
          <ChevronRight className="w-3.5 h-3.5" />
        ) : (
          <ChevronLeft className="w-3.5 h-3.5" />
        )}
      </button>

      {/* Navigation */}
      <nav className="flex-1 py-4 px-3 space-y-1">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end
            onClick={(e) => {
              if (item.label === "Home") {
                e.preventDefault();
                navigate("/home");
              }
            }}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all duration-200 group cursor-pointer",
                isActive
                  ? "bg-sidebar-accent text-sidebar-primary"
                  : "text-sidebar-foreground hover:bg-sidebar-accent/50 hover:text-sidebar-accent-foreground"
              )
            }
          >
            <item.icon
              className={cn(
                "w-5 h-5 flex-shrink-0 transition-transform duration-200",
                "group-hover:scale-110"
              )}
            />
            {!collapsed && (
              <span className="text-sm font-medium">{item.label}</span>
            )}
          </NavLink>
        ))}
      </nav>


      {/* Agent Status */}
      <div
        className={cn(
          "p-4 border-t border-sidebar-border",
          collapsed && "px-2"
        )}
      >
        <div
          className={cn(
            "flex items-center gap-3 p-3 rounded-lg bg-sidebar-accent/50 mb-3",
            collapsed && "justify-center p-2 mb-2"
          )}
        >
          <div className="relative">
            <Bot className="w-5 h-5 text-sidebar-primary" />
            <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-safe border-2 border-sidebar" />
          </div>
          {!collapsed && (
            <div className="flex-1 min-w-0">
              <p className="text-xs font-medium text-sidebar-foreground">
                6 Agents Active
              </p>
              <p className="text-[10px] text-muted-foreground">
                All systems operational
              </p>
            </div>
          )}
        </div>
        
        <button
          onClick={logout}
          className={cn(
            "w-full flex items-center gap-3 p-3 rounded-lg text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground transition-colors",
            collapsed && "justify-center p-2"
          )}
          title="Logout"
        >
          <LogOut className="w-5 h-5 flex-shrink-0" />
          {!collapsed && <span className="text-sm font-medium">Logout</span>}
        </button>
      </div>
    </aside>
  );
}
