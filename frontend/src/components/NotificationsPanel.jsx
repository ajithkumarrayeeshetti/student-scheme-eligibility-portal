import { useEffect, useState } from "react";
import { FiBell, FiClock, FiPlusCircle, FiRefreshCw, FiX } from "react-icons/fi";
import { Link } from "react-router-dom";
import { notificationsApi } from "@/api/notifications";
import { Spinner } from "@/components/ui/Feedback";
import { cn } from "@/lib/utils";

const TYPE_ICON = {
  new_scheme: FiPlusCircle,
  scheme_update: FiRefreshCw,
  deadline_reminder: FiClock,
};

export function NotificationsPanel({ onClose }) {
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState([]);
  const [error, setError] = useState(null);

  async function load() {
    setLoading(true);
    try {
      const { data } = await notificationsApi.list({ limit: 30 });
      setItems(data);
    } catch (err) {
      setError("Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleMarkRead(id) {
    setItems((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    try {
      await notificationsApi.markRead(id);
    } catch {
      /* optimistic update; a failed mark-read isn't worth reverting for */
    }
  }

  async function handleMarkAllRead() {
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
    try {
      await notificationsApi.markAllRead();
    } catch {
      /* best-effort */
    }
  }

  return (
    <div className="absolute right-4 top-16 z-40 w-full max-w-sm rounded-lg border border-border bg-card shadow-lg">
      <div className="flex items-center justify-between border-b border-border p-4">
        <h3 className="flex items-center gap-2 font-semibold"><FiBell size={16} /> Notifications</h3>
        <div className="flex items-center gap-3">
          <button onClick={handleMarkAllRead} className="text-xs font-medium text-primary hover:underline">
            Mark all read
          </button>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <FiX size={16} />
          </button>
        </div>
      </div>
      <div className="max-h-96 overflow-y-auto p-2">
        {loading && (
          <div className="flex justify-center py-6">
            <Spinner size={20} />
          </div>
        )}
        {!loading && error && <p className="p-3 text-sm text-muted-foreground">{error}</p>}
        {!loading && !error && items.length === 0 && (
          <p className="p-3 text-sm text-muted-foreground">You're all caught up — no notifications yet.</p>
        )}
        {!loading &&
          items.map((n) => {
            const Icon = TYPE_ICON[n.type] || FiBell;
            const content = (
              <div
                className={cn(
                  "flex items-start gap-3 rounded-md p-3 hover:bg-accent",
                  !n.is_read && "bg-primary/5"
                )}
              >
                <Icon className={cn("mt-0.5 shrink-0", n.type === "deadline_reminder" ? "text-warning" : "text-primary")} size={18} />
                <div className="flex-1">
                  <p className={cn("text-sm", !n.is_read && "font-medium")}>{n.message}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">{new Date(n.created_at).toLocaleString()}</p>
                </div>
                {!n.is_read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />}
              </div>
            );
            return n.scheme_id ? (
              <Link key={n.id} to={`/schemes/${n.scheme_id}`} onClick={() => handleMarkRead(n.id)}>
                {content}
              </Link>
            ) : (
              <div key={n.id} onClick={() => handleMarkRead(n.id)} className="cursor-pointer">
                {content}
              </div>
            );
          })}
      </div>
    </div>
  );
}
