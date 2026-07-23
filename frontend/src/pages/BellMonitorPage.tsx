import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellRing, Clock, Volume2, VolumeX, Wifi, WifiOff, Radio } from "lucide-react";
import { api } from "@/lib/api";
import type { BellMonitorData } from "@/lib/types";
import { useWebSocket } from "@/hooks/useWebSocket";
import { useToast } from "@/providers/toast";
import { ringBell, stopBell } from "@/lib/bellAudio";
import { PageContainer, PageHeader } from "@/components/layout/Page";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function BellMonitorPage() {
  const { push } = useToast();
  const [audioOn, setAudioOn] = useState(true);
  const [ringing, setRinging] = useState<string | null>(null);
  const audioOnRef = useRef(audioOn);
  audioOnRef.current = audioOn;
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  const { data, refetch } = useQuery({
    queryKey: ["bell-monitor"],
    queryFn: () => api.get<BellMonitorData>("/api/display/bell-status/live"),
    refetchInterval: 20000,
  });

  const { status } = useWebSocket("/ws/bell-monitor", {
    onMessage: (msg) => {
      switch (msg?.type) {
        case "ring":
          if (audioOnRef.current) ringBell(String(msg.pattern || "SINGLE"));
          setRinging(String(msg.pattern || "SINGLE"));
          push({ kind: "info", title: "Bell", message: `Ringing (${msg.pattern || "SINGLE"})` });
          setTimeout(() => setRinging(null), 4000);
          break;
        case "stop":
          stopBell();
          setRinging(null);
          break;
        case "update":
          refetch();
          break;
      }
    },
  });

  const current = (data?.current_period ?? null) as any;
  const nextRing = data?.next_ring ?? null;

  return (
    <PageContainer>
      <PageHeader
        icon={BellRing}
        title="Bell Monitor"
        description="Live bell queue and software bell for this device."
        actions={
          <Button variant={audioOn ? "secondary" : "outline"} onClick={() => setAudioOn((s) => !s)}>
            {audioOn ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
            {audioOn ? "Sound on" : "Sound off"}
          </Button>
        }
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className={cn(ringing && "ring-2 ring-primary")}>
          <CardContent className="flex items-center gap-3 p-5">
            <div
              className={cn(
                "flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary",
                ringing && "animate-pulse-ring",
              )}
            >
              <Bell className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Status</p>
              <p className="font-semibold">{ringing ? `Ringing · ${ringing}` : "Idle"}</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-3 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-muted text-foreground">
              <Clock className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Time</p>
              <p className="font-mono text-lg font-bold tabular-nums">
                {now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-3 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-muted text-foreground">
              <Radio className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs text-muted-foreground">Now</p>
              <p className="truncate font-semibold">
                {current ? current.subject || current.label || "—" : data?.is_school_day ? "Free" : "Off"}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-3 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-muted text-foreground">
              {status === "open" ? (
                <Wifi className="h-5 w-5 text-success" />
              ) : (
                <WifiOff className="h-5 w-5 text-muted-foreground" />
              )}
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Connection</p>
              <p className="font-semibold">{status === "open" ? "Live" : "Reconnecting"}</p>
            </div>
          </CardContent>
        </Card>
      </div>

      {nextRing && (
        <Card className="mb-6 border-primary/40 bg-primary/5">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-5">
            <div className="flex items-center gap-3">
              <BellRing className="h-5 w-5 text-primary" />
              <div>
                <p className="text-sm text-muted-foreground">Next ring</p>
                <p className="font-semibold">
                  {nextRing.label} · {nextRing.time}
                </p>
              </div>
            </div>
            <Badge variant="default">in {Math.max(0, Math.round(nextRing.seconds_until / 60))} min</Badge>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Today’s bell schedule</CardTitle>
        </CardHeader>
        <CardContent>
          {(data?.bell_schedule?.length ?? 0) === 0 ? (
            <p className="text-sm text-muted-foreground">No bells scheduled for today.</p>
          ) : (
            <div className="divide-y">
              {data!.bell_schedule.map((slot, i) => {
                const passed = slot.start < (data?.time_now ?? "");
                return (
                  <div key={i} className="flex items-center gap-4 py-2.5">
                    <div className="w-16 shrink-0 font-mono text-sm tabular-nums text-muted-foreground">
                      {slot.start}
                    </div>
                    <div className="flex-1 font-medium">{slot.label}</div>
                    {slot.pattern && <Badge variant="muted">{slot.pattern}</Badge>}
                    {passed && <Badge variant="muted">done</Badge>}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="mt-4 flex flex-wrap gap-2">
        <span className="text-sm text-muted-foreground">Test bell:</span>
        {["SINGLE", "DOUBLE", "LONG", "MELODY"].map((p) => (
          <Button key={p} size="sm" variant="outline" onClick={() => ringBell(p)}>
            {p}
          </Button>
        ))}
        <Button size="sm" variant="ghost" onClick={stopBell}>
          Stop
        </Button>
      </div>
    </PageContainer>
  );
}
