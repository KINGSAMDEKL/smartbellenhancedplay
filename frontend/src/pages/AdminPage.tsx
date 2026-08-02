import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Shield,
  Users,
  Bell,
  ScrollText,
  MessageCircle,
  Cpu,
  HardDrive,
  MemoryStick,
  Server,
  Plus,
  Trash2,
  KeyRound,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Save,
  CalendarDays,
  Brain,
  MonitorSmartphone,
  CalendarClock,
  Check,
  Ban,
  Clock,
  Zap,
  SlidersHorizontal,
  GraduationCap,
  Lock,
  History,
  MessageCirclePlus,
  CircleAlert,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { AdminUser, BellSlot, LogEntry } from "@/lib/types";
import { useAuth } from "@/providers/auth";
import { useToast } from "@/providers/toast";
import { PageContainer, PageHeader } from "@/components/layout/Page";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoadingScreen, EmptyState, Spinner } from "@/components/ui/misc";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { cn, formatTime } from "@/lib/utils";

const ROLES = ["SYSTEM_ADMIN", "HEAD_MASTER", "ACADEMIC_MASTER", "CLASS_TEACHER", "TEACHER"];

function roleLabel(r: string) {
  return r.replace(/_/g, " ").toLowerCase();
}

/* ── Password-confirmed destructive action ────────────────────
 * Irreversible operations (deactivating the base timetable, force-overwriting
 * a generated week) re-verify the admin's password through
 * /api/admin/confirm-action before the real request is sent. The dialog only
 * calls `onConfirm` once the server has validated the password, so a stolen
 * unlocked session cannot trigger these with a single click.
 */
function DangerConfirm({
  open,
  onOpenChange,
  title,
  description,
  actionLabel,
  actionName,
  confirmText,
  onConfirm,
  pending,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  title: string;
  description: string;
  actionLabel: string;
  actionName: string;
  /** When set, the admin must type this exact phrase as a second guard. */
  confirmText?: string;
  onConfirm: () => void;
  pending?: boolean;
}) {
  const { push } = useToast();
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");

  const reset = () => {
    setPassword("");
    setTyped("");
  };

  const verify = useMutation({
    mutationFn: () => api.post("/api/admin/confirm-action", { password, action: actionName }),
    onSuccess: () => {
      reset();
      onOpenChange(false);
      onConfirm();
    },
    onError: (e) =>
      push({ kind: "error", message: e instanceof ApiError ? e.detail : "Password verification failed." }),
  });

  const phraseOk = !confirmText || typed.trim() === confirmText;

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) reset();
        onOpenChange(o);
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <CircleAlert className="h-4 w-4 text-destructive" /> {title}
          </DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          {confirmText && (
            <div className="space-y-1.5">
              <Label>
                Type <span className="font-mono font-semibold text-foreground">{confirmText}</span> to continue
              </Label>
              <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={confirmText} />
            </div>
          )}
          <div className="space-y-1.5">
            <Label>Confirm your password</Label>
            <Input
              type="password"
              value={password}
              autoComplete="current-password"
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && password && phraseOk && !verify.isPending) verify.mutate();
              }}
            />
          </div>
        </div>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            variant="destructive"
            onClick={() => verify.mutate()}
            disabled={!password || !phraseOk || verify.isPending || pending}
          >
            {verify.isPending || pending ? <Spinner /> : <Lock className="h-4 w-4" />} {actionLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ── Overview tab ─────────────────────────────────────────── */
function StatCard({
  icon: Icon,
  label,
  value,
  sub,
}: {
  icon: typeof Cpu;
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 p-5">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Icon className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="truncate text-lg font-bold">{value}</p>
          {sub && <p className="text-xs text-muted-foreground">{sub}</p>}
        </div>
      </CardContent>
    </Card>
  );
}

function OverviewTab() {
  const { data: health, isLoading } = useQuery({
    queryKey: ["admin-health"],
    queryFn: () => api.get<any>("/api/admin/health"),
    refetchInterval: 15000,
  });
  const { data: services } = useQuery({
    queryKey: ["admin-services"],
    queryFn: () => api.get<any>("/api/admin/services"),
  });

  if (isLoading) return <LoadingScreen label="Loading system health…" />;
  const sys = health?.system ?? {};
  const stats = health?.stats ?? {};
  const device = health?.device ?? {};
  const svc = health?.services ?? {};

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={Cpu} label="CPU" value={`${sys.cpu_percent ?? 0}%`} sub={`${sys.cpu_cores ?? "?"} cores`} />
        <StatCard
          icon={MemoryStick}
          label="Memory"
          value={`${sys.ram_percent ?? 0}%`}
          sub={`${sys.ram_used_gb ?? 0} / ${sys.ram_total_gb ?? 0} GB`}
        />
        <StatCard icon={HardDrive} label="Disk" value={`${sys.disk_used_percent ?? 0}%`} sub={`${sys.disk_total_gb ?? 0} GB total`} />
        <StatCard icon={Server} label="Device" value={device.is_pi ? "Raspberry Pi" : "Server"} sub={device.env} />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={Users} label="Users" value={String(stats.users ?? 0)} />
        <StatCard icon={Bell} label="Classes" value={String(stats.classes ?? 0)} />
        <StatCard icon={MessageCircle} label="Conversations" value={String(stats.conversations ?? 0)} />
        <StatCard
          icon={Server}
          label="Devices online"
          value={`${stats.devices_online ?? 0}/${stats.devices_total ?? 0}`}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Services</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(svc).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between text-sm">
                <span className="capitalize text-muted-foreground">{k.replace(/_/g, " ")}</span>
                <span className="font-medium">{String(v)}</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Edge units</CardTitle>
          </CardHeader>
          <CardContent>
            {!services?.systemd_available ? (
              <p className="text-sm text-muted-foreground">
                systemd not available on this host (development mode).
              </p>
            ) : (
              <div className="space-y-2">
                {(services?.units ?? []).map((u: any) => (
                  <div key={u.unit} className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">{u.desc || u.unit}</span>
                    <Badge variant={u.running ? "success" : "muted"}>{u.active}</Badge>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* ── Users tab ────────────────────────────────────────────── */
function UsersTab() {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const { push } = useToast();
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    username: "",
    email: "",
    full_name: "",
    title: "",
    role: "TEACHER",
    phone: "",
    password: "smartbell123",
  });

  const { data: users = [], isLoading } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => api.get<AdminUser[]>("/api/admin/users"),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-users"] });

  const createUser = useMutation({
    mutationFn: () => api.post("/api/admin/users", form),
    onSuccess: () => {
      invalidate();
      setCreateOpen(false);
      setForm({ username: "", email: "", full_name: "", title: "", role: "TEACHER", phone: "", password: "smartbell123" });
      push({ kind: "success", message: "User created." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Create failed." }),
  });

  const updateRole = useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => api.put(`/api/admin/users/${id}`, { role }),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "Role updated." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Update failed." }),
  });

  const toggleActive = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      api.put(`/api/admin/users/${id}`, { is_active }),
    onSuccess: invalidate,
  });

  const resetPw = useMutation({
    mutationFn: (id: number) => api.post(`/api/admin/users/${id}/reset-password`),
    onSuccess: () => push({ kind: "success", message: "Password reset to default." }),
  });

  const delUser = useMutation({
    mutationFn: (id: number) => api.del(`/api/admin/users/${id}`),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "User deleted." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Delete failed." }),
  });

  if (isLoading) return <LoadingScreen label="Loading users…" />;

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Dialog open={createOpen} onOpenChange={setCreateOpen}>
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" /> Add user
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Create user</DialogTitle>
              <DialogDescription>Add a staff account. Teachers can be auto-assigned later.</DialogDescription>
            </DialogHeader>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Username</Label>
                <Input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
              </div>
              <div className="space-y-1.5">
                <Label>Full name</Label>
                <Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
              </div>
              <div className="space-y-1.5">
                <Label>Email</Label>
                <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </div>
              <div className="space-y-1.5">
                <Label>Title</Label>
                <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Mr / Mrs" />
              </div>
              <div className="space-y-1.5">
                <Label>Role</Label>
                <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                  {ROLES.map((r) => (
                    <option key={r} value={r}>
                      {roleLabel(r)}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Phone</Label>
                <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="+255…" />
              </div>
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button onClick={() => createUser.mutate()} disabled={createUser.isPending}>
                {createUser.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Create
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs uppercase text-muted-foreground">
                <th className="p-3 font-medium">Name</th>
                <th className="p-3 font-medium">Role</th>
                <th className="hidden p-3 font-medium sm:table-cell">Periods</th>
                <th className="hidden p-3 font-medium md:table-cell">Last login</th>
                <th className="p-3 font-medium">Active</th>
                <th className="p-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b last:border-0 hover:bg-accent/40">
                  <td className="p-3">
                    <div className="font-medium">{u.display_name || u.full_name}</div>
                    <div className="text-xs text-muted-foreground">{u.email}</div>
                  </td>
                  <td className="p-3">
                    <Select
                      className="h-8 w-40 text-xs"
                      value={u.role}
                      disabled={u.id === me?.id}
                      onChange={(e) => updateRole.mutate({ id: u.id, role: e.target.value })}
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {roleLabel(r)}
                        </option>
                      ))}
                    </Select>
                  </td>
                  <td className="hidden p-3 text-muted-foreground sm:table-cell">{u.periods_per_week ?? 0}</td>
                  <td className="hidden p-3 text-muted-foreground md:table-cell">
                    {u.last_login ? formatTime(u.last_login) : "—"}
                  </td>
                  <td className="p-3">
                    <Switch
                      checked={u.is_active !== false}
                      disabled={u.id === me?.id}
                      onCheckedChange={(v) => toggleActive.mutate({ id: u.id, is_active: v })}
                    />
                  </td>
                  <td className="p-3">
                    <div className="flex items-center justify-end gap-1">
                      <Button variant="ghost" size="icon-sm" title="Reset password" onClick={() => resetPw.mutate(u.id)}>
                        <KeyRound className="h-4 w-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        title="Delete"
                        disabled={u.id === me?.id}
                        onClick={() => {
                          if (confirm(`Delete ${u.display_name || u.full_name}?`)) delUser.mutate(u.id);
                        }}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

/* ── Bell schedule tab ────────────────────────────────────── */
function BellTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const [open, setOpen] = useState(false);
  const [cfg, setCfg] = useState({
    school_start: "08:00",
    school_end: "15:20",
    period_minutes: 40,
    short_break_minutes: 20,
    lunch_minutes: 60,
    assembly_minutes: 30,
    periods_before_break: 4,
    periods_before_lunch: 7,
  });

  const { data: slots = [], isLoading } = useQuery({
    queryKey: ["admin-bell-slots"],
    queryFn: () => api.get<any[]>("/api/admin/bell-slots"),
  });
  const recalc = useMutation({
    mutationFn: () => api.post("/api/admin/recalculate-bell-schedule", cfg),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-bell-slots"] });
      setOpen(false);
      push({ kind: "success", message: "Bell schedule recalculated." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  if (isLoading) return <LoadingScreen label="Loading bell slots…" />;

  const num = (k: keyof typeof cfg) => (
    <Input
      type="number"
      value={cfg[k] as number}
      onChange={(e) => setCfg({ ...cfg, [k]: Number(e.target.value) })}
    />
  );

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <Button variant="outline" onClick={() => setOpen(true)}>
            <RefreshCw className="h-4 w-4" /> Recalculate
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Recalculate bell schedule</DialogTitle>
              <DialogDescription>
                Regenerate all bell slots from these timing parameters. This replaces the current schedule.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>School start</Label>
                <Input
                  value={cfg.school_start}
                  onChange={(e) => setCfg({ ...cfg, school_start: e.target.value })}
                  placeholder="08:00"
                />
              </div>
              <div className="space-y-1.5">
                <Label>School end</Label>
                <Input
                  value={cfg.school_end}
                  onChange={(e) => setCfg({ ...cfg, school_end: e.target.value })}
                  placeholder="15:20"
                />
              </div>
              <div className="space-y-1.5">
                <Label>Period minutes</Label>
                {num("period_minutes")}
              </div>
              <div className="space-y-1.5">
                <Label>Assembly minutes</Label>
                {num("assembly_minutes")}
              </div>
              <div className="space-y-1.5">
                <Label>Short break minutes</Label>
                {num("short_break_minutes")}
              </div>
              <div className="space-y-1.5">
                <Label>Lunch minutes</Label>
                {num("lunch_minutes")}
              </div>
              <div className="space-y-1.5">
                <Label>Periods before break</Label>
                {num("periods_before_break")}
              </div>
              <div className="space-y-1.5">
                <Label>Periods before lunch</Label>
                {num("periods_before_lunch")}
              </div>
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button onClick={() => recalc.mutate()} disabled={recalc.isPending}>
                {recalc.isPending ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Recalculate
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs uppercase text-muted-foreground">
                <th className="p-3 font-medium">#</th>
                <th className="p-3 font-medium">Label</th>
                <th className="p-3 font-medium">Start</th>
                <th className="p-3 font-medium">End</th>
                <th className="p-3 font-medium">Kind</th>
                <th className="p-3 font-medium">Pattern</th>
              </tr>
            </thead>
            <tbody>
              {slots.map((s) => (
                <tr key={s.id} className="border-b last:border-0 hover:bg-accent/40">
                  <td className="p-3 text-muted-foreground">{s.sequence}</td>
                  <td className="p-3 font-medium">{s.label}</td>
                  <td className="p-3 font-mono tabular-nums">{s.start_time}</td>
                  <td className="p-3 font-mono tabular-nums">{s.end_time}</td>
                  <td className="p-3">
                    <Badge variant="muted">{s.kind}</Badge>
                  </td>
                  <td className="p-3">
                    <Badge>{s.ring_pattern}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

/* ── Logs tab ─────────────────────────────────────────────── */

/**
 * The audit trail records four outcomes, not two. A denied command (REJECTED)
 * and one still awaiting approval (PENDING_APPROVAL) are very different from a
 * crash (ERROR), and PENDING_APPROVAL in particular is an action item — so each
 * gets its own icon, colour and visible label.
 */
const LOG_RESULTS = {
  SUCCESS: { icon: CheckCircle2, tone: "text-success", variant: "success", label: "success" },
  REJECTED: { icon: Ban, tone: "text-warning", variant: "warning", label: "rejected" },
  PENDING_APPROVAL: { icon: Clock, tone: "text-primary", variant: "default", label: "pending approval" },
  ERROR: { icon: XCircle, tone: "text-destructive", variant: "destructive", label: "error" },
} as const;

const UNKNOWN_RESULT = {
  icon: XCircle,
  tone: "text-muted-foreground",
  variant: "muted",
  label: "unknown",
} as const;

function logResult(result: unknown) {
  const key = String(result ?? "").toUpperCase();
  return LOG_RESULTS[key as keyof typeof LOG_RESULTS] ?? UNKNOWN_RESULT;
}

function LogsTab() {
  const { data: logs = [], isLoading, refetch, isFetching } = useQuery({
    queryKey: ["admin-logs"],
    queryFn: () => api.get<LogEntry[]>("/api/admin/logs"),
  });
  if (isLoading) return <LoadingScreen label="Loading logs…" />;

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          {isFetching ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Refresh
        </Button>
      </div>
      {logs.length === 0 ? (
        <EmptyState icon={ScrollText} title="No activity yet" description="Command and audit logs will appear here." />
      ) : (
        <Card>
          <div className="divide-y">
            {logs.map((l: any, i) => {
              const r = logResult(l.result);
              const Icon = r.icon;
              return (
                <div key={l.id ?? i} className="flex items-start gap-3 p-3 text-sm">
                  <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", r.tone)} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate">
                      <span className="font-medium">{l.user || "system"}</span>{" "}
                      <span className="text-muted-foreground">{l.raw_text || l.tool || l.command || ""}</span>
                    </p>
                    {l.reason && <p className="text-xs text-muted-foreground">{l.reason}</p>}
                  </div>
                  <Badge variant={r.variant} className="shrink-0">
                    {r.label}
                  </Badge>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {l.created_at ? formatTime(l.created_at) : ""}
                  </span>
                </div>
              );
            })}
          </div>
        </Card>
      )}
    </div>
  );
}

/* ── Messaging tab ────────────────────────────────────────── */
function MessagingTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-messaging"],
    queryFn: () => api.get<any>("/api/admin/messaging-settings"),
  });

  const [form, setForm] = useState<Record<string, any>>({});
  const [newProxy, setNewProxy] = useState("");
  const value = (k: string, def: any = "") => (form[k] !== undefined ? form[k] : data?.[k] ?? def);
  const set = (k: string, v: any) => setForm((p) => ({ ...p, [k]: v }));

  const save = useMutation({
    mutationFn: () => api.put("/api/admin/messaging-settings", form),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["admin-messaging"] });
      setForm({});
      push({ kind: "success", message: res?.message || "Messaging settings saved and applied." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Save failed." }),
  });

  // Live Bot API connection test (honours the relay/proxy currently saved).
  const testConn = useMutation({
    mutationFn: () => api.post<any>("/api/admin/telegram-proxy/test", { proxy: value("TELEGRAM_PROXY") }),
    onSuccess: (res: any) => {
      if (res?.ok) push({ kind: "success", message: `Reached Telegram as @${res.bot} (${res.latency_ms}ms).` });
      else push({ kind: "error", message: res?.error || "Could not reach the Telegram Bot API." });
    },
    onError: () => push({ kind: "error", message: "Connection test failed." }),
  });

  const addProxy = useMutation({
    mutationFn: (p: string) => api.post<any>("/api/admin/telegram-proxy/add", { proxy: p }),
    onSuccess: (res: any) => {
      if (res?.added) {
        push({ kind: "success", message: `Proxy added (${res.latency_ms}ms).` });
        setNewProxy("");
        qc.invalidateQueries({ queryKey: ["admin-messaging"] });
      } else {
        push({ kind: "error", message: res?.error || "Proxy did not reach Telegram." });
      }
    },
    onError: () => push({ kind: "error", message: "Could not test that proxy." }),
  });

  const deleteProxy = useMutation({
    mutationFn: (p: string) => api.post<any>("/api/admin/telegram-proxy/delete", { proxy: p }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-messaging"] }),
  });

  const pruneProxies = useMutation({
    mutationFn: () => api.post<any>("/api/admin/telegram-proxy/prune", {}),
    onSuccess: (res: any) => {
      push({ kind: "success", message: `Kept ${res?.kept?.length ?? 0}, removed ${res?.removed?.length ?? 0}.` });
      qc.invalidateQueries({ queryKey: ["admin-messaging"] });
    },
    onError: () => push({ kind: "error", message: "Prune failed." }),
  });

  const proxyPool: string[] = String(data?.TELEGRAM_PROXIES || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  // ── Linked Telegram accounts ────────────────────────────────
  const { data: links = [] } = useQuery({
    queryKey: ["admin-telegram-links"],
    queryFn: () => api.get<any[]>("/api/admin/telegram-links"),
  });
  const [link, setLink] = useState({ username: "", chat_id: "" });
  const invalidateLinks = () => qc.invalidateQueries({ queryKey: ["admin-telegram-links"] });

  const addLink = useMutation({
    mutationFn: () => api.post("/api/admin/telegram-links", link),
    onSuccess: () => {
      invalidateLinks();
      setLink({ username: "", chat_id: "" });
      push({ kind: "success", message: "Telegram account linked." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Link failed." }),
  });

  const removeLink = useMutation({
    mutationFn: (uid: number) => api.del(`/api/admin/telegram-links/${uid}`),
    onSuccess: () => {
      invalidateLinks();
      push({ kind: "success", message: "Telegram account unlinked." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Unlink failed." }),
  });

  if (isLoading) return <LoadingScreen label="Loading messaging settings…" />;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Telegram</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <Label>Enabled</Label>
            <Switch checked={!!value("TELEGRAM_ENABLED", true)} onCheckedChange={(v) => set("TELEGRAM_ENABLED", v)} />
          </div>
          <div className="space-y-1.5">
            <Label>Bot token {data?.has_TELEGRAM_BOT_TOKEN && <span className="text-xs text-success">(set)</span>}</Label>
            <Input
              type="password"
              placeholder={data?.has_TELEGRAM_BOT_TOKEN ? "•••••• (leave blank to keep)" : "from @BotFather"}
              value={form.TELEGRAM_BOT_TOKEN ?? ""}
              onChange={(e) => set("TELEGRAM_BOT_TOKEN", e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>Admin chat IDs</Label>
            <Input
              placeholder="comma-separated"
              value={value("TELEGRAM_ADMIN_CHAT_IDS")}
              onChange={(e) => set("TELEGRAM_ADMIN_CHAT_IDS", e.target.value)}
            />
          </div>
          <div className="flex items-center justify-between">
            <Label>Require approval for broadcasts</Label>
            <Switch
              checked={!!value("TELEGRAM_REQUIRE_APPROVAL", true)}
              onCheckedChange={(v) => set("TELEGRAM_REQUIRE_APPROVAL", v)}
            />
          </div>
          <p className="pt-1 text-xs text-muted-foreground">
            After saving a token, message your bot <code>/link username password</code> to bind your
            staff account, then chat with it directly.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>SMS &amp; proactivity</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label>SMS backend</Label>
            <Select value={value("SMS_BACKEND", "sim")} onChange={(e) => set("SMS_BACKEND", e.target.value)}>
              <option value="sim">Simulated</option>
              <option value="http">HTTP gateway</option>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>SMS gateway URL</Label>
            <Input value={value("SMS_GATEWAY_URL")} onChange={(e) => set("SMS_GATEWAY_URL", e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label>Sender ID</Label>
            <Input value={value("SMS_SENDER_ID", "SmartBell")} onChange={(e) => set("SMS_SENDER_ID", e.target.value)} />
          </div>
          <div className="flex items-center justify-between">
            <Label>Proactive assistant</Label>
            <Switch checked={!!value("PROACTIVE_ENABLED", true)} onCheckedChange={(v) => set("PROACTIVE_ENABLED", v)} />
          </div>
          <div className="space-y-1.5">
            <Label>Escalation lead (minutes)</Label>
            <Input
              type="number"
              value={value("ESCALATION_LEAD_MINUTES", 30)}
              onChange={(e) => set("ESCALATION_LEAD_MINUTES", Number(e.target.value))}
            />
            <p className="text-xs text-muted-foreground">
              How long before a period an unresolved request escalates to admins.
            </p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Linked Telegram accounts</CardTitle>
          <CardDescription>
            Staff whose Telegram is bound to their SmartBell account. Unlink here, or manually bind
            with <code className="text-xs">/link username password</code> to the bot.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {links.length === 0 ? (
            <p className="text-sm text-muted-foreground">No staff have linked their Telegram yet.</p>
          ) : (
            <div className="divide-y">
              {links.map((l) => (
                <div key={l.id} className="flex items-center justify-between py-2 text-sm">
                  <div>
                    <p className="font-medium">{l.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {l.role?.toLowerCase?.()} · chat {l.chat_id}
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => removeLink.mutate(l.id)}>
                    <Trash2 className="h-3.5 w-3.5" /> Unlink
                  </Button>
                </div>
              ))}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
            <Input
              placeholder="Username"
              value={link.username}
              onChange={(e) => setLink({ ...link, username: e.target.value })}
            />
            <Input
              placeholder="Telegram chat id"
              value={link.chat_id}
              onChange={(e) => setLink({ ...link, chat_id: e.target.value })}
            />
            <Button
              variant="outline"
              onClick={() => addLink.mutate()}
              disabled={!link.username.trim() || !link.chat_id.trim() || addLink.isPending}
            >
              {addLink.isPending ? <Spinner /> : <MessageCirclePlus className="h-4 w-4" />} Link
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>Telegram connectivity (proxy &amp; relay)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label>
              Bot API base (Cloudflare Worker relay){" "}
              <span className="text-xs text-muted-foreground">optional</span>
            </Label>
            <Input
              placeholder="https://<worker>.workers.dev  (empty = api.telegram.org directly)"
              value={value("TELEGRAM_API_BASE")}
              onChange={(e) => set("TELEGRAM_API_BASE", e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              For networks that DPI-block api.telegram.org. When set, proxies are bypassed. Deploy the
              relay from <code>scripts/tg_worker.js</code>.
            </p>
          </div>

          <div className="space-y-1.5">
            <Label>
              Active proxy URL <span className="text-xs text-muted-foreground">optional</span>
            </Label>
            <Input
              placeholder="socks5://host:1080 or http://user:pass@host:port"
              value={value("TELEGRAM_PROXY")}
              onChange={(e) => set("TELEGRAM_PROXY", e.target.value)}
            />
            <div>
              <Button variant="outline" size="sm" onClick={() => testConn.mutate()} disabled={testConn.isPending}>
                {testConn.isPending ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Test bot connection
              </Button>
            </div>
          </div>

          <div className="space-y-2 border-t pt-3">
            <Label>Proxy fallback pool</Label>
            <div className="flex gap-2">
              <Input
                placeholder="socks5://host:port — added only if it reaches Telegram"
                value={newProxy}
                onChange={(e) => setNewProxy(e.target.value)}
              />
              <Button
                variant="outline"
                onClick={() => newProxy.trim() && addProxy.mutate(newProxy.trim())}
                disabled={addProxy.isPending || !newProxy.trim()}
              >
                {addProxy.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Test &amp; add
              </Button>
            </div>
            {proxyPool.length > 0 ? (
              <div className="space-y-1">
                {proxyPool.map((p) => (
                  <div
                    key={p}
                    className="flex items-center justify-between rounded-lg border bg-muted/40 px-3 py-1.5 text-xs"
                  >
                    <span className="min-w-0 flex-1 truncate font-mono">{p}</span>
                    <button
                      className="ml-2 rounded p-1 text-muted-foreground hover:bg-destructive/15 hover:text-destructive"
                      onClick={() => deleteProxy.mutate(p)}
                      title="Remove proxy"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => pruneProxies.mutate()}
                  disabled={pruneProxies.isPending}
                >
                  {pruneProxies.isPending ? <Spinner /> : null} Remove non-working
                </Button>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">No fallback proxies saved.</p>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="lg:col-span-2 flex justify-end">
        <Button onClick={() => save.mutate()} disabled={save.isPending || Object.keys(form).length === 0}>
          {save.isPending ? <Spinner /> : <Save className="h-4 w-4" />} Save messaging settings
        </Button>
      </div>
    </div>
  );
}

/* ── Timetable tab ────────────────────────────────────────── */
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

function TimetableTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const [classId, setClassId] = useState<number | null>(null);
  const [edit, setEdit] = useState<{ weekday: number; period: number; entry?: any } | null>(null);
  const [form, setForm] = useState<{ subject_id: string; teacher_id: string }>({ subject_id: "", teacher_id: "" });

  const { data: classes = [] } = useQuery({
    queryKey: ["admin-classes"],
    queryFn: () => api.get<any[]>("/api/admin/classes"),
  });
  const { data: subjects = [] } = useQuery({
    queryKey: ["admin-subjects"],
    queryFn: () => api.get<any[]>("/api/admin/subjects"),
  });
  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => api.get<AdminUser[]>("/api/admin/users"),
  });

  const activeClass = classId ?? classes[0]?.id ?? null;

  const { data: entries = [], isLoading } = useQuery({
    queryKey: ["admin-timetable", activeClass],
    queryFn: () => api.get<any[]>(`/api/admin/timetable?class_id=${activeClass}`),
    enabled: !!activeClass,
  });

  const cell = (weekday: number, period: number) =>
    entries.find((e) => e.weekday === weekday && e.period_number === period);

  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-timetable", activeClass] });

  const saveEntry = useMutation({
    mutationFn: () => {
      const payload = {
        class_id: activeClass,
        weekday: edit!.weekday,
        period_number: edit!.period,
        subject_id: Number(form.subject_id),
        teacher_id: form.teacher_id ? Number(form.teacher_id) : null,
      };
      return edit!.entry
        ? api.put(`/api/admin/timetable/${edit!.entry.id}`, payload)
        : api.post("/api/admin/timetable", payload);
    },
    onSuccess: () => {
      invalidate();
      setEdit(null);
      push({ kind: "success", message: "Timetable updated." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  const delEntry = useMutation({
    mutationFn: (id: number) => api.del(`/api/admin/timetable/${id}`),
    onSuccess: () => {
      invalidate();
      setEdit(null);
      push({ kind: "success", message: "Entry removed." });
    },
  });

  const openCell = (weekday: number, period: number) => {
    const entry = cell(weekday, period);
    setForm({
      subject_id: entry ? String(entry.subject_id) : "",
      teacher_id: entry?.teacher_id ? String(entry.teacher_id) : "",
    });
    setEdit({ weekday, period, entry });
  };

  // ── Base-timetable maintenance ──────────────────────────────
  const { data: versions = [] } = useQuery({
    queryKey: ["admin-timetable-versions"],
    queryFn: () => api.get<any[]>("/api/admin/timetable/versions"),
  });
  const [regenOpen, setRegenOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);

  const afterStructuralChange = () => {
    qc.invalidateQueries({ queryKey: ["admin-timetable"] });
    qc.invalidateQueries({ queryKey: ["admin-timetable-versions"] });
  };

  const regenWeek = useMutation({
    mutationFn: () => api.post("/api/admin/generate-week?force=true"),
    onSuccess: () => {
      afterStructuralChange();
      push({ kind: "success", message: "Active and next week regenerated from the base timetable." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Regeneration failed." }),
  });

  const resetBase = useMutation({
    mutationFn: () => api.post("/api/admin/timetable/reset-base"),
    onSuccess: () => {
      afterStructuralChange();
      push({ kind: "warning", message: "Base timetable deactivated. Add entries to build a new base." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Reset failed." }),
  });

  const activeVersion = versions.find((v) => v.is_active);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Label className="text-muted-foreground">Class</Label>
        <Select
          className="w-56"
          value={String(activeClass ?? "")}
          onChange={(e) => setClassId(Number(e.target.value))}
        >
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          {activeVersion && (
            <Badge variant="muted" title={activeVersion.notes || undefined}>
              <History className="h-3 w-3" /> v{activeVersion.version}
              {activeVersion.label ? ` · ${activeVersion.label}` : ""}
            </Badge>
          )}
          <Button variant="outline" size="sm" onClick={() => setRegenOpen(true)}>
            <RefreshCw className="h-4 w-4" /> Regenerate weeks
          </Button>
          <Button variant="outline" size="sm" onClick={() => setResetOpen(true)}>
            <Ban className="h-4 w-4" /> Reset base
          </Button>
        </div>
      </div>

      {isLoading ? (
        <LoadingScreen label="Loading timetable…" />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b text-xs uppercase text-muted-foreground">
                <th className="p-2 text-left font-medium">Period</th>
                {WEEKDAYS.map((d) => (
                  <th key={d} className="p-2 text-left font-medium">
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: 9 }, (_, i) => i + 1).map((period) => (
                <tr key={period} className="border-b last:border-0">
                  <td className="p-2 font-medium text-muted-foreground">P{period}</td>
                  {WEEKDAYS.map((_, weekday) => {
                    const e = cell(weekday, period);
                    return (
                      <td key={weekday} className="p-1.5">
                        <button
                          onClick={() => openCell(weekday, period)}
                          className={cn(
                            "flex h-14 w-full flex-col justify-center rounded-lg border px-2 text-left text-xs transition-colors",
                            e ? "bg-primary/5 hover:bg-primary/10" : "border-dashed text-muted-foreground hover:bg-accent",
                          )}
                        >
                          {e ? (
                            <>
                              <span className="font-semibold text-foreground">{e.subject}</span>
                              <span className="truncate text-muted-foreground">{e.teacher}</span>
                            </>
                          ) : (
                            <span className="flex items-center gap-1">
                              <Plus className="h-3 w-3" /> add
                            </span>
                          )}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {edit?.entry ? "Edit" : "Add"} · {edit ? WEEKDAYS[edit.weekday] : ""} P{edit?.period}
            </DialogTitle>
            <DialogDescription>Assign a subject and teacher to this slot.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label>Subject</Label>
              <Select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
                <option value="">— select —</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.code})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Teacher (optional)</Label>
              <Select value={form.teacher_id} onChange={(e) => setForm({ ...form, teacher_id: e.target.value })}>
                <option value="">— none —</option>
                {users
                  .filter((u) => ["TEACHER", "CLASS_TEACHER", "ACADEMIC_MASTER"].includes(u.role))
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.display_name || u.full_name}
                    </option>
                  ))}
              </Select>
            </div>
          </div>
          <DialogFooter>
            {edit?.entry && (
              <Button variant="destructive" className="mr-auto" onClick={() => delEntry.mutate(edit.entry.id)}>
                <Trash2 className="h-4 w-4" /> Remove
              </Button>
            )}
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button onClick={() => saveEntry.mutate()} disabled={!form.subject_id || saveEntry.isPending}>
              {saveEntry.isPending ? <Spinner /> : <Save className="h-4 w-4" />} Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <DangerConfirm
        open={regenOpen}
        onOpenChange={setRegenOpen}
        title="Regenerate this week and next"
        description="Rebuilds the active and next week from the base timetable, overwriting the generated entries for those weeks. Approved overrides already applied to those days may be discarded."
        actionLabel="Regenerate"
        actionName="regenerate week timetable"
        onConfirm={() => regenWeek.mutate()}
        pending={regenWeek.isPending}
      />

      <DangerConfirm
        open={resetOpen}
        onOpenChange={setResetOpen}
        title="Deactivate the base timetable"
        description="Deactivates every active base entry for ALL classes, leaving the school with no timetable until a new base is entered. Generated weeks will rebuild empty."
        actionLabel="Deactivate base"
        actionName="reset base timetable"
        confirmText="RESET BASE"
        onConfirm={() => resetBase.mutate()}
        pending={resetBase.isPending}
      />
    </div>
  );
}

/* ── LLM / providers tab ──────────────────────────────────── */
/** AGENT_MODE presets. Selecting one previews the runtime behaviour it implies
 *  (see agent.py: history cap, turn-1 proactive scan, streaming default). */
const AGENT_MODES: Record<string, { label: string; blurb: string; effects: string[] }> = {
  compact: {
    label: "Compact",
    blurb: "Tuned for a small local model (Qwen 3B) or a rate-limited online provider.",
    effects: [
      "History trimmed to 4,000 chars per message",
      "No proactive scan on the first turn",
      "Non-streaming by default (simulated word-by-word)",
    ],
  },
  frontier: {
    label: "Frontier",
    blurb: "Tuned for a GPT-5.x / 70B-class model that can hold a long agentic loop.",
    effects: [
      "History kept to 32,000 chars per message",
      "Turn-1 proactive scan: volunteers conflicts and unassigned periods",
      "Real SSE token streaming by default",
    ],
  },
};

function LlmTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const [sel, setSel] = useState<{ provider: string; model: string }>({ provider: "", model: "" });
  const [addOpen, setAddOpen] = useState(false);
  const [np, setNp] = useState({ id: "", label: "", base_url: "", api_key: "", model: "auto" });

  // Agent/generation settings live in the same /system-settings document the
  // System tab uses; the queryKey is shared so both tabs stay in sync.
  const { data: sys } = useQuery({
    queryKey: ["admin-system-settings"],
    queryFn: () => api.get<any>("/api/admin/system-settings"),
  });
  const [cfg, setCfg] = useState<Record<string, any>>({});
  const cfgVal = (group: string, key: string, def: any = "") =>
    cfg[key] !== undefined ? cfg[key] : sys?.[group]?.[key] ?? def;
  const setCfgKey = (key: string, v: any) => setCfg((p) => ({ ...p, [key]: v }));
  const dirty = Object.keys(cfg).length;

  const saveCfg = useMutation({
    mutationFn: () => api.put("/api/admin/system-settings", cfg),
    onSuccess: (r: any) => {
      qc.invalidateQueries({ queryKey: ["admin-system-settings"] });
      setCfg({});
      push({ kind: "success", message: r?.message || "Applied to the running agent." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Save failed." }),
  });

  const verifyModel = useMutation({
    mutationFn: () => api.post<any>("/api/admin/apply-model"),
    onSuccess: (r: any) =>
      r?.ok
        ? push({ kind: "success", message: r.message || "Model confirmed." })
        : push({ kind: "error", message: r?.message || "Router unreachable." }),
    onError: () => push({ kind: "error", message: "Could not reach the LLM router." }),
  });

  const { data: status } = useQuery({
    queryKey: ["admin-llm-status"],
    queryFn: () => api.get<any>("/api/admin/llm-status"),
    refetchInterval: 20000,
  });
  const { data: providers } = useQuery({
    queryKey: ["admin-providers"],
    queryFn: () => api.get<any>("/api/admin/providers"),
  });
  // Models for the SELECTED provider (not just the active one). When the admin
  // picks a provider, this re-fetches that provider's live model list via the
  // per-provider endpoint (router fetches /v1/models with that provider's key).
  const modelProvider = sel.provider || providers?.active || "";
  const { data: models, isFetching: modelsFetching } = useQuery({
    queryKey: ["admin-models", modelProvider],
    queryFn: () => modelProvider
      ? api.get<any>(`/api/admin/providers/${modelProvider}/models`)
      : api.get<any>("/api/admin/models"),
    enabled: !!modelProvider,
  });
  // Search filter for the model dropdown (providers can expose hundreds).
  const [modelQuery, setModelQuery] = useState("");
  const [modelOpen, setModelOpen] = useState(false);

  const provList: any[] = providers?.providers ?? [];
  const activeProvider = sel.provider || providers?.active || "";
  const activeModel = sel.model || providers?.active_model || status?.active_model || "auto";
  const allModels: any[] = models?.models ?? [{ id: "auto", name: "auto" }];
  const filteredModels = modelQuery.trim()
    ? allModels.filter((m) => (m.name || m.id).toLowerCase().includes(modelQuery.trim().toLowerCase()))
    : allModels;

  const apply = useMutation({
    mutationFn: () => api.post("/api/admin/provider", { provider: activeProvider, model: activeModel }),
    onSuccess: (r: any) => {
      qc.invalidateQueries({ queryKey: ["admin-providers"] });
      qc.invalidateQueries({ queryKey: ["admin-llm-status"] });
      push({ kind: r?.ok ? "success" : "warning", message: r?.message || "Applied." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  const addProvider = useMutation({
    mutationFn: () => api.post("/api/admin/providers", np),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-providers"] });
      setAddOpen(false);
      setNp({ id: "", label: "", base_url: "", api_key: "", model: "auto" });
      push({ kind: "success", message: "Provider added." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  const delProvider = useMutation({
    mutationFn: (id: string) => api.del(`/api/admin/providers/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-providers"] });
      push({ kind: "success", message: "Provider removed." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  const online = status?.online;
  const serving = status?.serving_provider;
  const failoverActive = !!status?.failover_active;
  const activeId = providers?.active || status?.active_provider || "";
  const failoverLabel = failoverActive && serving && serving !== activeId
    ? `failover → ${serving}`
    : status?.reachable
      ? "router reachable"
      : "router unreachable";
  const provHealth: any[] = status?.providers ?? [];

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          icon={Zap}
          label="Mode"
          value={online === true ? "Online" : online === false ? "Offline" : "Unknown"}
          sub={failoverLabel}
        />
        <StatCard icon={Brain} label="Active model" value={String(activeModel)} />
        <StatCard icon={Server} label="Provider" value={String(activeId || "—")}
          sub={`${status?.online_providers ?? 0}/${status?.total_providers ?? 0} providers online`} />
      </div>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle>Model selection</CardTitle>
          <Dialog open={addOpen} onOpenChange={setAddOpen}>
            <Button variant="outline" size="sm" onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" /> Add provider
            </Button>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Add LLM provider</DialogTitle>
                <DialogDescription>
                  The router validates the API key before saving. The key is sent to the router only.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>ID</Label>
                    <Input value={np.id} onChange={(e) => setNp({ ...np, id: e.target.value })} placeholder="groq" />
                  </div>
                  <div className="space-y-1.5">
                    <Label>Label</Label>
                    <Input value={np.label} onChange={(e) => setNp({ ...np, label: e.target.value })} placeholder="Groq" />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <Label>Base URL</Label>
                  <Input
                    value={np.base_url}
                    onChange={(e) => setNp({ ...np, base_url: e.target.value })}
                    placeholder="https://api.groq.com/openai/v1"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>API key</Label>
                  <Input
                    type="password"
                    value={np.api_key}
                    onChange={(e) => setNp({ ...np, api_key: e.target.value })}
                  />
                </div>
              </div>
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Cancel</Button>
                </DialogClose>
                <Button onClick={() => addProvider.mutate()} disabled={!np.id || !np.base_url || addProvider.isPending}>
                  {addProvider.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Add
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label>Provider</Label>
              <Select
                value={activeProvider}
                onChange={(e) => setSel({ provider: e.target.value, model: "" })}
              >
                {provList.length === 0 && <option value="">(none configured)</option>}
                {provList.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label || p.id}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label>Model</Label>
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                  title="Re-fetch this provider's model list"
                  onClick={() => qc.invalidateQueries({ queryKey: ["admin-models", modelProvider] })}
                >
                  {modelsFetching ? <Spinner /> : <RefreshCw className="h-3.5 w-3.5" />} Refresh
                </button>
              </div>
              <div className="relative">
                <Input
                  value={modelOpen ? modelQuery : activeModel}
                  placeholder={activeModel || "auto"}
                  onChange={(e) => { setModelQuery(e.target.value); setModelOpen(true); setSel({ provider: activeProvider, model: activeModel }); }}
                  onFocus={() => setModelOpen(true)}
                  onBlur={() => setTimeout(() => setModelOpen(false), 150)}
                  disabled={modelsFetching && allModels.length <= 1}
                />
                {modelOpen && (
                  <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-md border border-input bg-popover shadow-md">
                    {allModels.length <= 1 && modelsFetching ? (
                      <div className="px-3 py-2 text-xs text-muted-foreground">Loading models…</div>
                    ) : filteredModels.length === 0 ? (
                      <div className="px-3 py-2 text-xs text-muted-foreground">No models match “{modelQuery}”.</div>
                    ) : (
                      filteredModels.map((m: any) => (
                        <button
                          type="button"
                          key={m.id}
                          className={`flex w-full items-center justify-between px-3 py-1.5 text-left text-sm hover:bg-accent ${m.id === activeModel ? "font-medium text-primary" : ""}`}
                          onMouseDown={(e) => { e.preventDefault(); setSel({ provider: activeProvider, model: m.id }); setModelQuery(""); setModelOpen(false); }}
                        >
                          <span className="truncate">{m.name || m.id}</span>
                          {m.id === activeModel && <Check className="h-3.5 w-3.5" />}
                        </button>
                      ))
                    )}
                    {allModels.length > 8 && (
                      <div className="border-t px-3 py-1 text-[11px] text-muted-foreground">
                        {filteredModels.length} of {allModels.length} models
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
          <div className="flex justify-end">
            <Button onClick={() => apply.mutate()} disabled={apply.isPending || !activeProvider}>
              {apply.isPending ? <Spinner /> : <Check className="h-4 w-4" />} Apply
            </Button>
          </div>
        </CardContent>
      </Card>

      {provList.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Configured providers</CardTitle>
          </CardHeader>
          <CardContent className="divide-y">
            {provList.map((p) => (
              <div key={p.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="text-sm font-medium">{p.label || p.id}</p>
                  <p className="text-xs text-muted-foreground">{p.base_url || p.id}</p>
                </div>
                <div className="flex items-center gap-2">
                  {p.id === providers?.active && <Badge variant="success">active</Badge>}
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => {
                      if (confirm(`Remove provider ${p.label || p.id}?`)) delProvider.mutate(p.id);
                    }}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* ── Provider live health ─────────────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle>Provider health</CardTitle>
          <CardDescription>
            Live reachability per configured provider. &ldquo;Verify&rdquo; asks the router which model
            it will actually serve right now.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {provHealth.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No provider health reported. Is the router running at {cfgVal("llm", "OLLAMA_BASE_URL", "http://localhost:4000")}?
            </p>
          ) : (
            provHealth.map((ph) => (
              <div key={ph.id || ph.base_url} className="flex items-center justify-between rounded-md border px-3 py-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{ph.label || ph.id}</p>
                  <p className="truncate text-xs text-muted-foreground">{ph.base_url}</p>
                </div>
                <div className="flex items-center gap-2">
                  {ph.in_cooldown && <Badge variant="warning">cooldown</Badge>}
                  <Badge variant={ph.online ? "success" : "destructive"}>
                    {ph.online ? "online" : "offline"}
                  </Badge>
                </div>
              </div>
            ))
          )}
          <div className="flex justify-end pt-1">
            <Button variant="outline" size="sm" onClick={() => verifyModel.mutate()} disabled={verifyModel.isPending}>
              {verifyModel.isPending ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />} Verify active model
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* ── Generation & agent behaviour ─────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle>Generation &amp; agent behaviour</CardTitle>
          <p className="text-sm text-muted-foreground">
            These apply to the running agent immediately — no server restart needed.
          </p>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* Mode / streaming / confirmation */}
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-1.5">
              <Label>Agent mode</Label>
              <Select
                value={cfgVal("agent", "AGENT_MODE", "compact")}
                onChange={(e) => setCfgKey("AGENT_MODE", e.target.value)}
              >
                <option value="compact">Compact</option>
                <option value="frontier">Frontier</option>
              </Select>
              <p className="text-xs text-muted-foreground">
                {AGENT_MODES[cfgVal("agent", "AGENT_MODE", "compact")]?.blurb}
              </p>
            </div>
            <div className="space-y-1.5">
              <Label>Streaming</Label>
              <Select
                value={cfgVal("agent", "LLM_STREAM", "auto")}
                onChange={(e) => setCfgKey("LLM_STREAM", e.target.value)}
              >
                <option value="auto">Auto (follow agent mode)</option>
                <option value="true">Force streaming on</option>
                <option value="false">Force streaming off</option>
              </Select>
              <p className="text-xs text-muted-foreground">
                "Auto" streams in frontier mode and simulates word-by-word in compact mode.
              </p>
            </div>
          </div>

          {/* Effects preview of the selected mode */}
          <div className="rounded-md border bg-muted/40 p-3">
            <p className="text-xs font-medium text-muted-foreground">What this mode changes</p>
            <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
              {AGENT_MODES[cfgVal("agent", "AGENT_MODE", "compact")]?.effects.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </div>

          {/* Confirmation strategy */}
          <div className="flex items-center justify-between rounded-md border px-3 py-2.5">
            <div>
              <Label>Model-driven confirmation</Label>
              <p className="text-xs text-muted-foreground">
                On: the model itself calls <code>confirm_action</code> when you agree (pure agent).
                Off: the server commits on "yes" without asking the model.
              </p>
            </div>
            <Switch
              checked={!!cfgVal("agent", "MODEL_DRIVEN_CONFIRM", false)}
              onCheckedChange={(v) => setCfgKey("MODEL_DRIVEN_CONFIRM", v)}
            />
          </div>

          {/* Request budget */}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="space-y-1.5">
              <Label>Router base URL</Label>
              <Input
                value={cfgVal("llm", "OLLAMA_BASE_URL", "http://localhost:4000")}
                onChange={(e) => setCfgKey("OLLAMA_BASE_URL", e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Max tool iterations</Label>
              <Input
                type="number"
                value={cfgVal("llm", "LLM_MAX_TOOL_ITERATIONS", 14)}
                onChange={(e) => setCfgKey("LLM_MAX_TOOL_ITERATIONS", Number(e.target.value))}
              />
              <p className="text-xs text-muted-foreground">Safety cap on the agentic loop.</p>
            </div>
            <div className="space-y-1.5">
              <Label>Request timeout (s)</Label>
              <Input
                type="number"
                value={cfgVal("llm", "LLM_REQUEST_TIMEOUT", 120)}
                onChange={(e) => setCfgKey("LLM_REQUEST_TIMEOUT", Number(e.target.value))}
              />
            </div>
          </div>

          {/* Temperature */}
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-1.5">
              <Label>Temperature</Label>
              <Input
                type="number"
                step="0.1"
                min="0"
                max="2"
                value={cfgVal("llm", "LLM_TEMPERATURE", 0.3)}
                onChange={(e) => setCfgKey("LLM_TEMPERATURE", Number(e.target.value))}
              />
              <p className="text-xs text-muted-foreground">
                Lower = more deterministic; 0.3 is a good default for tool calling.
              </p>
            </div>
            <div className="space-y-1.5">
              <Label>Model (request override)</Label>
              <Input
                value={cfgVal("llm", "LLM_MODEL", "auto")}
                onChange={(e) => setCfgKey("LLM_MODEL", e.target.value)}
                placeholder="auto"
              />
              <p className="text-xs text-muted-foreground">
                "auto" = let the router pick. Set a concrete model to force it.
              </p>
            </div>
          </div>

          <div className="flex justify-end border-t pt-4">
            <Button onClick={() => saveCfg.mutate()} disabled={saveCfg.isPending || !dirty}>
              {saveCfg.isPending ? <Spinner /> : <Save className="h-4 w-4" />} Save agent settings
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

/* ── Devices tab ──────────────────────────────────────────── */
function DevicesTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ device_uid: "", name: "", device_type: "DISPLAY", class_id: "", ip_address: "" });

  const { data: devices = [], isLoading } = useQuery({
    queryKey: ["admin-devices"],
    queryFn: () => api.get<any[]>("/api/admin/devices"),
    refetchInterval: 20000,
  });
  const { data: classes = [] } = useQuery({
    queryKey: ["admin-classes"],
    queryFn: () => api.get<any[]>("/api/admin/classes"),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-devices"] });
  const add = useMutation({
    mutationFn: () =>
      api.post("/api/admin/devices", {
        ...form,
        class_id: form.class_id ? Number(form.class_id) : null,
      }),
    onSuccess: () => {
      invalidate();
      setOpen(false);
      setForm({ device_uid: "", name: "", device_type: "DISPLAY", class_id: "", ip_address: "" });
      push({ kind: "success", message: "Device added." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/api/admin/devices/${id}`),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "Device removed." });
    },
  });

  if (isLoading) return <LoadingScreen label="Loading devices…" />;

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Dialog open={open} onOpenChange={setOpen}>
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" /> Add device
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Register device</DialogTitle>
              <DialogDescription>A bell player or a class display on the network.</DialogDescription>
            </DialogHeader>
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Device UID</Label>
                  <Input value={form.device_uid} onChange={(e) => setForm({ ...form, device_uid: e.target.value })} />
                </div>
                <div className="space-y-1.5">
                  <Label>Name</Label>
                  <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                </div>
                <div className="space-y-1.5">
                  <Label>Type</Label>
                  <Select value={form.device_type} onChange={(e) => setForm({ ...form, device_type: e.target.value })}>
                    <option value="DISPLAY">Display</option>
                    <option value="BELL">Bell</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Class (optional)</Label>
                  <Select value={form.class_id} onChange={(e) => setForm({ ...form, class_id: e.target.value })}>
                    <option value="">— none —</option>
                    {classes.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div className="space-y-1.5">
                <Label>IP address (optional)</Label>
                <Input value={form.ip_address} onChange={(e) => setForm({ ...form, ip_address: e.target.value })} />
              </div>
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button onClick={() => add.mutate()} disabled={!form.device_uid || !form.name || add.isPending}>
                {add.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Add
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      {devices.length === 0 ? (
        <EmptyState icon={MonitorSmartphone} title="No devices registered" description="Add bell players and class displays here." />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {devices.map((d) => (
            <Card key={d.id}>
              <CardContent className="flex items-start justify-between gap-2 p-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <MonitorSmartphone className="h-4 w-4 text-primary" />
                    <p className="truncate font-medium">{d.name}</p>
                  </div>
                  <p className="mt-1 truncate text-xs text-muted-foreground">{d.device_uid}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Badge variant="muted">{d.device_type}</Badge>
                    {d.class && <Badge variant="outline">{d.class}</Badge>}
                    <Badge variant={d.status === "ONLINE" ? "success" : "muted"}>{d.status?.toLowerCase?.()}</Badge>
                  </div>
                </div>
                <Button variant="ghost" size="icon-sm" onClick={() => del.mutate(d.id)}>
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Overrides tab ────────────────────────────────────────── */
function OverridesTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const { data: overrides = [], isLoading } = useQuery({
    queryKey: ["admin-overrides"],
    queryFn: () => api.get<any[]>("/api/admin/overrides"),
    refetchInterval: 20000,
  });
  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-overrides"] });

  const cancelAll = useMutation({
    mutationFn: () => api.post("/api/admin/overrides/cancel-all"),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "All of today's overrides cancelled." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });
  const approve = useMutation({
    mutationFn: (id: string) => api.post(`/api/admin/overrides/${id}/approve`),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "Approved." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => api.post(`/api/admin/overrides/${id}/cancel`),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "Cancelled." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });

  if (isLoading) return <LoadingScreen label="Loading overrides…" />;

  const statusVariant = (s: string) =>
    s === "APPLIED" ? "success" : s === "PENDING" ? "warning" : s === "CANCELLED" ? "muted" : "default";

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="outline" onClick={() => cancelAll.mutate()} disabled={cancelAll.isPending}>
          {cancelAll.isPending ? <Spinner /> : <Ban className="h-4 w-4" />} Cancel all (today)
        </Button>
      </div>
      {overrides.length === 0 ? (
        <EmptyState icon={CalendarClock} title="No schedule overrides" description="Postponements, cancellations, and late starts appear here." />
      ) : (
        <Card>
          <div className="divide-y">
            {overrides.map((o) => (
              <div key={o.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
                <Badge variant={statusVariant(o.status) as any}>{o.status?.toLowerCase?.()}</Badge>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">
                    {o.event_type?.replace?.(/_/g, " ")} · {o.class}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {o.target_date}
                    {o.period_number ? ` · P${o.period_number}` : ""}
                    {o.delta_minutes ? ` · ${o.delta_minutes} min` : ""}
                    {o.message ? ` · ${o.message}` : ""} · by {o.created_by}
                  </p>
                </div>
                {o.status === "PENDING" && (
                  <Button size="sm" variant="success" onClick={() => approve.mutate(o.id)}>
                    <Check className="h-4 w-4" /> Approve
                  </Button>
                )}
                {(o.status === "PENDING" || o.status === "APPLIED") && (
                  <Button size="sm" variant="outline" onClick={() => cancel.mutate(o.id)}>
                    <Ban className="h-4 w-4" /> Cancel
                  </Button>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

/* ── Teaching assignments tab ─────────────────────────────── */
function AssignmentsTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const [form, setForm] = useState({ teacher_id: "", subject_id: "", class_id: "" });

  const { data: assignments = [], isLoading } = useQuery({
    queryKey: ["admin-assignments"],
    queryFn: () => api.get<any[]>("/api/admin/assignments"),
  });
  const { data: subjects = [] } = useQuery({
    queryKey: ["admin-subjects"],
    queryFn: () => api.get<any[]>("/api/admin/subjects"),
  });
  const { data: classes = [] } = useQuery({
    queryKey: ["admin-classes"],
    queryFn: () => api.get<any[]>("/api/admin/classes"),
  });
  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => api.get<AdminUser[]>("/api/admin/users"),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin-assignments"] });
  const create = useMutation({
    mutationFn: () =>
      api.post("/api/admin/assignments", {
        teacher_id: Number(form.teacher_id),
        subject_id: Number(form.subject_id),
        class_id: Number(form.class_id),
      }),
    onSuccess: () => {
      invalidate();
      setForm({ teacher_id: "", subject_id: "", class_id: "" });
      push({ kind: "success", message: "Assignment added." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Failed." }),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/api/admin/assignments/${id}`),
    onSuccess: () => {
      invalidate();
      push({ kind: "success", message: "Assignment removed." });
    },
  });

  const teachers = users.filter((u) => ["TEACHER", "CLASS_TEACHER", "ACADEMIC_MASTER"].includes(u.role));

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Add assignment</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid items-end gap-3 sm:grid-cols-4">
            <div className="space-y-1.5">
              <Label>Teacher</Label>
              <Select value={form.teacher_id} onChange={(e) => setForm({ ...form, teacher_id: e.target.value })}>
                <option value="">— select —</option>
                {teachers.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.display_name || u.full_name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Subject</Label>
              <Select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
                <option value="">— select —</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Class</Label>
              <Select value={form.class_id} onChange={(e) => setForm({ ...form, class_id: e.target.value })}>
                <option value="">— select —</option>
                {classes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <Button
              onClick={() => create.mutate()}
              disabled={!form.teacher_id || !form.subject_id || !form.class_id || create.isPending}
            >
              {create.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Add
            </Button>
          </div>
        </CardContent>
      </Card>

      {isLoading ? (
        <LoadingScreen label="Loading assignments…" />
      ) : assignments.length === 0 ? (
        <EmptyState icon={GraduationCap} title="No teaching assignments" description="Assign teachers to subjects and classes above." />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs uppercase text-muted-foreground">
                  <th className="p-3 font-medium">Teacher</th>
                  <th className="p-3 font-medium">Subject</th>
                  <th className="p-3 font-medium">Class</th>
                  <th className="p-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {assignments.map((a) => (
                  <tr key={a.id} className="border-b last:border-0 hover:bg-accent/40">
                    <td className="p-3 font-medium">{a.teacher}</td>
                    <td className="p-3">{a.subject}</td>
                    <td className="p-3">{a.class}</td>
                    <td className="p-3 text-right">
                      <Button variant="ghost" size="icon-sm" onClick={() => del.mutate(a.id)}>
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

/* ── System settings tab ──────────────────────────────────── */
function SystemTab() {
  const qc = useQueryClient();
  const { push } = useToast();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-system-settings"],
    queryFn: () => api.get<any>("/api/admin/system-settings"),
  });
  const [form, setForm] = useState<Record<string, any>>({});
  const val = (group: string, key: string, def: any = "") =>
    form[key] !== undefined ? form[key] : data?.[group]?.[key] ?? def;
  const set = (key: string, v: any) => setForm((p) => ({ ...p, [key]: v }));

  const save = useMutation({
    mutationFn: () => api.put("/api/admin/system-settings", form),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-system-settings"] });
      setForm({});
      push({ kind: "success", message: "System settings saved." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Save failed." }),
  });

  if (isLoading) return <LoadingScreen label="Loading system settings…" />;

  const Field = ({
    label,
    k,
    group,
    type = "text",
    hint,
  }: {
    label: string;
    k: string;
    group: string;
    type?: string;
    hint?: string;
  }) => (
    <div className="space-y-1.5">
      <Label>{label}</Label>
      <Input
        type={type}
        value={val(group, k)}
        onChange={(e) => set(k, type === "number" ? Number(e.target.value) : e.target.value)}
      />
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader><CardTitle>Identity</CardTitle></CardHeader>
        <CardContent className="grid gap-3">
          <Field label="App name" k="APP_NAME" group="identity" />
          <Field label="School name" k="SCHOOL_NAME" group="identity" />
          <Field label="Assistant name" k="ASSISTANT_NAME" group="identity" />
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>School day</CardTitle></CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2">
          <Field label="Start (HH:MM)" k="SCHOOL_START" group="school" />
          <Field label="End (HH:MM)" k="SCHOOL_END" group="school" />
          <Field label="Period minutes" k="PERIOD_MINUTES" group="school" type="number" />
          <Field label="Session timeout (min)" k="SESSION_MINUTES" group="security" type="number" />
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Scheduler</CardTitle></CardHeader>
        <CardContent className="grid gap-3">
          <div className="flex items-center justify-between">
            <Label>Scheduler enabled</Label>
            <Switch
              checked={!!val("scheduler", "SCHEDULER_ENABLED", true)}
              onCheckedChange={(v) => set("SCHEDULER_ENABLED", v)}
            />
          </div>
          <Field label="Bell warning (seconds)" k="BELL_WARNING_SECONDS" group="scheduler" type="number" hint="Optional pre-ring warning (0 = off)" />
          <Field label="Timezone" k="TIMEZONE" group="scheduler" />
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Hardware (MQTT)</CardTitle></CardHeader>
        <CardContent className="grid gap-3">
          <div className="flex items-center justify-between">
            <Label>MQTT enabled</Label>
            <Switch
              checked={!!val("mqtt", "MQTT_ENABLED", false)}
              onCheckedChange={(v) => set("MQTT_ENABLED", v)}
            />
          </div>
          <Field label="Broker host" k="MQTT_HOST" group="mqtt" />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Port" k="MQTT_PORT" group="mqtt" type="number" />
            <Field label="Topic prefix" k="MQTT_TOPIC_PREFIX" group="mqtt" />
          </div>
          <Field label="Username" k="MQTT_USERNAME" group="mqtt" />
          <div className="space-y-1.5">
            <Label>Password</Label>
            <Input
              type="password"
              value={form.MQTT_PASSWORD ?? ""}
              onChange={(e) => set("MQTT_PASSWORD", e.target.value)}
              placeholder={data?.mqtt?.has_MQTT_PASSWORD ? "•••••• (leave blank to keep)" : "MQTT password"}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Model &amp; agent</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm text-muted-foreground">
            Provider, model, agent mode, streaming, confirmation strategy and the request
            budget all live in the <span className="font-medium text-foreground">LLM</span> tab,
            where they are shown with live provider health.
          </p>
          <p className="text-xs text-muted-foreground">
            Currently: <span className="font-medium text-foreground">{String(val("agent", "AGENT_MODE", "compact"))}</span> mode
            {" · "}model <span className="font-medium text-foreground">{String(val("llm", "LLM_MODEL", "auto"))}</span>
          </p>
        </CardContent>
      </Card>

      <div className="lg:col-span-2 flex justify-end">
        <Button onClick={() => save.mutate()} disabled={save.isPending || Object.keys(form).length === 0}>
          {save.isPending ? <Spinner /> : <Save className="h-4 w-4" />} Save system settings
        </Button>
      </div>
    </div>
  );
}

/* ── Admin page shell ─────────────────────────────────────── */
export default function AdminPage() {
  return (
    <PageContainer>
      <PageHeader icon={Shield} title="Admin" description="System health, users, bells, logs, and messaging." />
      <Tabs defaultValue="overview">
        <TabsList className="mb-2 flex-wrap">
          <TabsTrigger value="overview"><Server className="h-4 w-4" /> Overview</TabsTrigger>
          <TabsTrigger value="users"><Users className="h-4 w-4" /> Users</TabsTrigger>
          <TabsTrigger value="timetable"><CalendarDays className="h-4 w-4" /> Timetable</TabsTrigger>
          <TabsTrigger value="assignments"><GraduationCap className="h-4 w-4" /> Assignments</TabsTrigger>
          <TabsTrigger value="bells"><Bell className="h-4 w-4" /> Bells</TabsTrigger>
          <TabsTrigger value="overrides"><CalendarClock className="h-4 w-4" /> Overrides</TabsTrigger>
          <TabsTrigger value="devices"><MonitorSmartphone className="h-4 w-4" /> Devices</TabsTrigger>
          <TabsTrigger value="llm"><Brain className="h-4 w-4" /> LLM</TabsTrigger>
          <TabsTrigger value="system"><SlidersHorizontal className="h-4 w-4" /> System</TabsTrigger>
          <TabsTrigger value="logs"><ScrollText className="h-4 w-4" /> Logs</TabsTrigger>
          <TabsTrigger value="messaging"><MessageCircle className="h-4 w-4" /> Messaging</TabsTrigger>
        </TabsList>
        <TabsContent value="overview"><OverviewTab /></TabsContent>
        <TabsContent value="users"><UsersTab /></TabsContent>
        <TabsContent value="timetable"><TimetableTab /></TabsContent>
        <TabsContent value="assignments"><AssignmentsTab /></TabsContent>
        <TabsContent value="bells"><BellTab /></TabsContent>
        <TabsContent value="overrides"><OverridesTab /></TabsContent>
        <TabsContent value="devices"><DevicesTab /></TabsContent>
        <TabsContent value="llm"><LlmTab /></TabsContent>
        <TabsContent value="system"><SystemTab /></TabsContent>
        <TabsContent value="logs"><LogsTab /></TabsContent>
        <TabsContent value="messaging"><MessagingTab /></TabsContent>
      </Tabs>
    </PageContainer>
  );
}
