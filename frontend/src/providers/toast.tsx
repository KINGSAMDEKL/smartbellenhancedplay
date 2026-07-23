import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { CheckCircle2, Info, TriangleAlert, X, Siren } from "lucide-react";

type ToastKind = "info" | "success" | "error" | "warning" | "emergency";

interface Toast {
  id: string;
  title?: string;
  message: string;
  kind: ToastKind;
}

interface ToastCtx {
  push: (t: Omit<Toast, "id">) => void;
}

const Ctx = createContext<ToastCtx>({ push: () => {} });

const ICONS: Record<ToastKind, typeof Info> = {
  info: Info,
  success: CheckCircle2,
  error: TriangleAlert,
  warning: TriangleAlert,
  emergency: Siren,
};

const STYLES: Record<ToastKind, string> = {
  info: "border-border",
  success: "border-success/50",
  error: "border-destructive/60",
  warning: "border-warning/60",
  emergency: "border-destructive bg-destructive/10",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const push = useCallback((t: Omit<Toast, "id">) => {
    const id = Math.random().toString(36).slice(2);
    setToasts((prev) => [...prev, { ...t, id }]);
    const ttl = t.kind === "emergency" ? 12000 : 5000;
    setTimeout(() => setToasts((prev) => prev.filter((x) => x.id !== id)), ttl);
  }, []);

  const dismiss = (id: string) => setToasts((prev) => prev.filter((x) => x.id !== id));

  return (
    <Ctx.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2">
        {toasts.map((t) => {
          const Icon = ICONS[t.kind];
          return (
            <div
              key={t.id}
              className={cn(
                "pointer-events-auto flex items-start gap-3 rounded-lg border bg-card p-3.5 shadow-lg animate-slide-in",
                STYLES[t.kind],
              )}
            >
              <Icon
                className={cn(
                  "mt-0.5 h-5 w-5 shrink-0",
                  t.kind === "success" && "text-success",
                  t.kind === "error" && "text-destructive",
                  t.kind === "warning" && "text-warning",
                  t.kind === "emergency" && "text-destructive",
                  t.kind === "info" && "text-primary",
                )}
              />
              <div className="min-w-0 flex-1">
                {t.title && <p className="text-sm font-semibold">{t.title}</p>}
                <p className="text-sm text-muted-foreground">{t.message}</p>
              </div>
              <button
                onClick={() => dismiss(t.id)}
                className="text-muted-foreground transition-colors hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}

export function useToast() {
  return useContext(Ctx);
}
