import { cn } from "@/lib/utils";
import { FiAlertCircle, FiInbox } from "react-icons/fi";

export function Spinner({ className, size = 24 }) {
  return (
    <div
      className={cn("animate-spin rounded-full border-2 border-muted border-t-primary", className)}
      style={{ width: size, height: size }}
    />
  );
}

export function PageLoader({ label = "Loading..." }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-24 text-muted-foreground">
      <Spinner size={32} />
      <p className="text-sm">{label}</p>
    </div>
  );
}

export function EmptyState({ title = "Nothing here yet", description, icon: Icon = FiInbox }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border py-16 text-center">
      <Icon size={32} className="mb-2 text-muted-foreground" />
      <p className="font-medium text-foreground">{title}</p>
      {description && <p className="max-w-sm text-sm text-muted-foreground">{description}</p>}
    </div>
  );
}

export function ErrorState({ message = "Something went wrong.", onRetry }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-lg border border-destructive/30 bg-destructive/5 py-16 text-center">
      <FiAlertCircle size={32} className="text-destructive" />
      <p className="max-w-sm text-sm text-destructive">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="text-sm font-medium text-primary hover:underline">
          Try again
        </button>
      )}
    </div>
  );
}
