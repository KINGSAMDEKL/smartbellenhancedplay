import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bell, Clock, TriangleAlert, Wifi, WifiOff } from "lucide-react";
import { api } from "@/lib/api";
import type { DisplayData } from "@/lib/types";
import { useWebSocket } from "@/hooks/useWebSocket";
import { cn } from "@/lib/utils";

function useClock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  return now;
}

export default function DisplayPage() {
  const { className = "" } = useParams();
  const decoded = decodeURIComponent(className);
  const now = useClock();
  const [emergency, setEmergency] = useState<string | null>(null);

  const { data, refetch, isError } = useQuery({
    queryKey: ["display", decoded],
    queryFn: () => api.get<DisplayData>(`/api/display/${encodeURIComponent(decoded)}`),
    refetchInterval: 30000,
  });

  const { status } = useWebSocket(decoded ? `/ws/display/${encodeURIComponent(decoded)}` : null, {
    onMessage: (msg) => {
      if (msg?.type === "update") refetch();
      if (msg?.type === "notification") {
        if (msg.emergency) setEmergency(String(msg.message || "EMERGENCY"));
        else setEmergency(null);
      }
    },
  });

  const current = (data?.current_period ?? null) as any;
  const next = (data?.next_event ?? null) as any;

  const periods = useMemo(() => data?.periods ?? [], [data]);

  return (
    <div
      className={cn(
        "flex min-h-screen flex-col bg-background text-foreground",
        emergency && "bg-destructive text-destructive-foreground",
      )}
    >
      {/* Emergency banner */}
      {emergency && (
        <div className="flex items-center justify-center gap-3 bg-destructive px-6 py-4 text-destructive-foreground animate-pulse-ring">
          <TriangleAlert className="h-7 w-7" />
          <span className="text-2xl font-black uppercase tracking-wide">{emergency}</span>
        </div>
      )}

      {/* Header */}
      <header className="flex items-center justify-between border-b px-6 py-5 sm:px-10">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <Bell className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-black tracking-tight sm:text-3xl">{decoded}</h1>
            <p className="text-sm text-muted-foreground">
              {data?.day} · {data?.date}
            </p>
          </div>
        </div>
        <div className="text-right">
          <div className="font-mono text-4xl font-bold tabular-nums sm:text-6xl">
            {now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
          </div>
          <div className="mt-1 flex items-center justify-end gap-1.5 text-xs text-muted-foreground">
            {status === "open" ? (
              <>
                <Wifi className="h-3.5 w-3.5 text-success" /> live
              </>
            ) : (
              <>
                <WifiOff className="h-3.5 w-3.5" /> reconnecting
              </>
            )}
          </div>
        </div>
      </header>

      {/* Body */}
      <main className="grid flex-1 gap-6 p-6 sm:p-10 lg:grid-cols-3">
        {/* Now + Next */}
        <div className="flex flex-col gap-6 lg:col-span-1">
          <div className="rounded-2xl border bg-card p-6 text-card-foreground shadow-sm">
            <p className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Now</p>
            {current ? (
              <>
                <p className="mt-2 text-3xl font-black">{current.subject || current.label || "—"}</p>
                <p className="mt-1 text-lg text-muted-foreground">
                  {current.teacher ? `${current.teacher}` : ""} {current.room ? `· ${current.room}` : ""}
                </p>
                {typeof data?.minutes_remaining === "number" && (
                  <div className="mt-4 flex items-center gap-2 text-primary">
                    <Clock className="h-5 w-5" />
                    <span className="text-lg font-semibold">{data.minutes_remaining} min left</span>
                  </div>
                )}
              </>
            ) : (
              <p className="mt-2 text-2xl font-bold text-muted-foreground">
                {data?.is_school_day ? "No active period" : "Not a school day"}
              </p>
            )}
          </div>

          <div className="rounded-2xl border bg-card p-6 text-card-foreground shadow-sm">
            <p className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Next</p>
            {next ? (
              <>
                <p className="mt-2 text-2xl font-bold">{next.subject || next.label || "—"}</p>
                <p className="mt-1 text-muted-foreground">
                  {next.start ? `at ${next.start}` : ""} {next.teacher ? `· ${next.teacher}` : ""}
                </p>
              </>
            ) : (
              <p className="mt-2 text-xl font-medium text-muted-foreground">Nothing scheduled</p>
            )}
          </div>
        </div>

        {/* Today's periods */}
        <div className="rounded-2xl border bg-card p-6 text-card-foreground shadow-sm lg:col-span-2">
          <p className="mb-4 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Today’s schedule
          </p>
          {isError ? (
            <p className="text-destructive">Could not load the timetable. Retrying…</p>
          ) : periods.length === 0 ? (
            <p className="text-muted-foreground">No periods for today.</p>
          ) : (
            <div className="divide-y">
              {periods.map((p, i) => {
                const isCurrent =
                  current && (p.period_number === current.period_number || p.label === current.label);
                return (
                  <div
                    key={i}
                    className={cn(
                      "flex items-center gap-4 py-3",
                      isCurrent && "rounded-lg bg-primary/10 px-3",
                    )}
                  >
                    <div className="w-20 shrink-0 font-mono text-sm tabular-nums text-muted-foreground">
                      {p.start || "--:--"}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className={cn("truncate font-semibold", isCurrent && "text-primary")}>
                        {p.subject || p.label || "—"}
                      </p>
                      {(p.teacher || p.room) && (
                        <p className="truncate text-sm text-muted-foreground">
                          {p.teacher} {p.room ? `· ${p.room}` : ""}
                        </p>
                      )}
                    </div>
                    {p.period_number != null && (
                      <div className="shrink-0 rounded-md bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                        P{p.period_number}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </main>

      <footer className="border-t px-6 py-3 text-center text-xs text-muted-foreground">
        SmartBell live display · updates automatically
      </footer>
    </div>
  );
}
