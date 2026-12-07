import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { FiHome, FiUser, FiBell, FiLogOut, FiBookmark } from "react-icons/fi";
import { useEffect, useState } from "react";
import { notificationsApi } from "@/api/notifications";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";
import { NotificationsPanel } from "@/components/NotificationsPanel";
import { ChatbotWidget } from "@/components/ChatbotWidget";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: FiHome },
  { to: "/saved", label: "Saved Schemes", icon: FiBookmark },
  { to: "/profile", label: "My Profile", icon: FiUser },
];

export function StudentLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    async function loadCount() {
      try {
        const { data } = await notificationsApi.getCount();
        setUnreadCount(data.unread);
      } catch {
        /* silently ignore — non-critical UI element */
      }
    }
    loadCount();
    const interval = setInterval(loadCount, 60000); // refresh every minute
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!notificationsOpen) return;
    // Optimistically clear the badge when the panel is opened; the panel
    // itself marks individual items read on click.
    setUnreadCount(0);
  }, [notificationsOpen]);

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    <div className="min-h-screen bg-secondary">
      <header className="sticky top-0 z-30 border-b border-border bg-card">
        <div className="container flex h-16 items-center justify-between">
          <div className="flex items-center gap-8">
            <span className="text-lg font-bold text-primary">SchemeConnect</span>
            <nav className="hidden gap-1 md:flex">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                      isActive ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent"
                    )
                  }
                >
                  <Icon size={16} />
                  {label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => setNotificationsOpen((v) => !v)}
              className="relative rounded-md p-2 text-muted-foreground hover:bg-accent"
              aria-label="Notifications"
            >
              <FiBell size={18} />
              {unreadCount > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-destructive text-[10px] font-bold text-destructive-foreground">
                  {unreadCount > 9 ? "9+" : unreadCount}
                </span>
              )}
            </button>
            <span className="hidden text-sm text-muted-foreground sm:inline">{user?.name}</span>
            <button
              onClick={handleLogout}
              className="flex items-center gap-1.5 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-accent"
            >
              <FiLogOut size={16} />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>

        <nav className="flex gap-1 overflow-x-auto border-t border-border px-2 py-1 md:hidden">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex shrink-0 items-center gap-1.5 rounded-md px-3 py-2 text-xs font-medium",
                  isActive ? "bg-primary/10 text-primary" : "text-muted-foreground"
                )
              }
            >
              <Icon size={14} />
              {label}
            </NavLink>
          ))}
        </nav>
      </header>

      {notificationsOpen && <NotificationsPanel onClose={() => setNotificationsOpen(false)} />}

      <main className="container py-6">
        <Outlet />
      </main>

      <ChatbotWidget />
    </div>
  );
}
