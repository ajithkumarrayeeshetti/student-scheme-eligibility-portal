import { useEffect, useState } from "react";
import { FiClock } from "react-icons/fi";
import { cn, formatDate } from "@/lib/utils";

function getRemaining(deadline) {
  const diff = new Date(deadline).getTime() - Date.now();
  if (diff <= 0) return null;
  const days = Math.floor(diff / 86400000);
  const hours = Math.floor((diff % 86400000) / 3600000);
  const minutes = Math.floor((diff % 3600000) / 60000);
  return { days, hours, minutes };
}

export function DeadlineCountdown({ deadline }) {
  const [remaining, setRemaining] = useState(() => (deadline ? getRemaining(deadline) : null));

  useEffect(() => {
    if (!deadline) return;
    const interval = setInterval(() => setRemaining(getRemaining(deadline)), 60000);
    return () => clearInterval(interval);
  }, [deadline]);

  if (!deadline) {
    return <p className="text-sm text-muted-foreground">No deadline specified — check the official link for details.</p>;
  }

  if (!remaining) {
    return <p className="text-sm font-medium text-destructive">This deadline has passed.</p>;
  }

  const urgent = remaining.days <= 7;

  return (
    <div className={cn("flex items-center gap-2 rounded-md border p-3", urgent ? "border-destructive/30 bg-destructive/5" : "border-border bg-muted/50")}>
      <FiClock className={cn("shrink-0", urgent ? "text-destructive" : "text-muted-foreground")} size={20} />
      <div>
        <p className={cn("text-sm font-semibold", urgent && "text-destructive")}>
          {remaining.days}d {remaining.hours}h {remaining.minutes}m remaining
        </p>
        <p className="text-xs text-muted-foreground">Deadline: {formatDate(deadline)}</p>
      </div>
    </div>
  );
}
