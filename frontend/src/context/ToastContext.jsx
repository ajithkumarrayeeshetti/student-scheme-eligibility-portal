import { createContext, useCallback, useContext, useState } from "react";
import { createPortal } from "react-dom";
import { FiCheckCircle, FiXCircle, FiInfo, FiX } from "react-icons/fi";
import { cn } from "@/lib/utils";

const ToastContext = createContext(null);

const VARIANT_STYLES = {
  success: { icon: FiCheckCircle, className: "border-success/30 bg-success/10 text-success" },
  error: { icon: FiXCircle, className: "border-destructive/30 bg-destructive/10 text-destructive" },
  info: { icon: FiInfo, className: "border-primary/30 bg-primary/10 text-primary" },
};

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    ({ title, description, variant = "info", duration = 4000 }) => {
      const id = Date.now() + Math.random();
      setToasts((prev) => [...prev, { id, title, description, variant }]);
      if (duration) {
        setTimeout(() => dismiss(id), duration);
      }
      return id;
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ toast, dismiss }}>
      {children}
      {createPortal(
        <div className="fixed bottom-4 right-4 z-[100] flex w-full max-w-sm flex-col gap-2">
          {toasts.map(({ id, title, description, variant }) => {
            const { icon: Icon, className } = VARIANT_STYLES[variant] || VARIANT_STYLES.info;
            return (
              <div
                key={id}
                className={cn(
                  "flex items-start gap-3 rounded-lg border bg-card p-4 shadow-lg",
                  className
                )}
                role="status"
              >
                <Icon size={20} className="mt-0.5 shrink-0" />
                <div className="flex-1">
                  {title && <p className="text-sm font-semibold text-foreground">{title}</p>}
                  {description && <p className="text-sm text-muted-foreground">{description}</p>}
                </div>
                <button onClick={() => dismiss(id)} className="text-muted-foreground hover:text-foreground">
                  <FiX size={16} />
                </button>
              </div>
            );
          })}
        </div>,
        document.body
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within a ToastProvider");
  return ctx;
}
