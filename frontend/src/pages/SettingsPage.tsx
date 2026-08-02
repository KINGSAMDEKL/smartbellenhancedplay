import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  Settings as SettingsIcon,
  User as UserIcon,
  Palette,
  MessageSquare,
  BellRing,
  KeyRound,
  Save,
  Sun,
  Moon,
  CircleDot,
  MonitorSmartphone,
  Eye,
  EyeOff,
  ShieldCheck,
  Clock,
  LogIn,
  UserCircle,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { ThemePref } from "@/lib/types";
import { useAuth } from "@/providers/auth";
import { useTheme } from "@/providers/theme";
import { useSettings } from "@/providers/settings";
import { useToast } from "@/providers/toast";
import { PageContainer, PageHeader } from "@/components/layout/Page";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoadingScreen } from "@/components/ui/misc";
import { cn, formatTime } from "@/lib/utils";

const THEMES: { value: ThemePref; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "oled", label: "OLED", icon: CircleDot },
  { value: "system", label: "System", icon: MonitorSmartphone },
];

function Row({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div>
        <p className="text-sm font-medium">{label}</p>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </div>
      {children}
    </div>
  );
}

/** 0-4 strength score for a password, based on length + character classes. */
function passwordScore(pw: string): number {
  if (!pw) return 0;
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (pw.length >= 12) score += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score += 1;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score += 1;
  return score;
}

const STRENGTH: { label: string; color: string }[] = [
  { label: "Too short", color: "bg-destructive" },
  { label: "Weak", color: "bg-warning" },
  { label: "Fair", color: "bg-warning" },
  { label: "Good", color: "bg-success" },
  { label: "Strong", color: "bg-success" },
];

function StrengthMeter({ value }: { value: string }) {
  const score = passwordScore(value);
  const s = STRENGTH[score];
  return (
    <div className="space-y-1.5">
      <div className="flex gap-1">
        {STRENGTH.map((_, i) => (
          <div
            key={i}
            className={cn("h-1.5 flex-1 rounded-full", i < score ? s.color : "bg-muted")}
          />
        ))}
      </div>
      <p className={cn("text-xs", score > 1 ? "text-muted-foreground" : "text-muted-foreground")}>
        {value ? `${s.label} — use at least 6 characters` : "Use a strong, unique password"}
      </p>
    </div>
  );
}

/** Read-only account/session facts surfaced from the authenticated user. */
function AccountCard() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4" /> Account &amp; session
        </CardTitle>
        <CardDescription>Who you are signed in as, and how your session behaves.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex items-center gap-3">
          <UserCircle className="h-8 w-8 text-muted-foreground" />
          <div>
            <p className="text-sm font-medium">{user.display_name || user.username}</p>
            <p className="text-xs text-muted-foreground">{user.email}</p>
          </div>
        </div>
        <div className="divide-y text-sm">
          <div className="flex justify-between py-2">
            <span className="text-muted-foreground">Username</span>
            <span className="font-medium">{user.username}</span>
          </div>
          <div className="flex justify-between py-2">
            <span className="text-muted-foreground">Role</span>
            <span className="font-medium capitalize">{user.role}</span>
          </div>
          <div className="flex justify-between py-2">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" /> Inactivity timeout
            </span>
            <span className="font-medium">
              {user.session_minutes ? `${user.session_minutes} min` : "—"}
            </span>
          </div>
          <div className="flex justify-between py-2">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <LogIn className="h-3.5 w-3.5" /> Signed in
            </span>
            <span className="font-medium">
              {user.last_login ? formatTime(user.last_login) : "—"}
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export default function SettingsPage() {
  const { user, refresh } = useAuth();
  const { pref, setPref } = useTheme();
  const { settings, save, loaded } = useSettings();
  const { push } = useToast();

  // Profile form
  const [profile, setProfile] = useState({ full_name: "", title: "", email: "", phone: "" });
  useEffect(() => {
    if (user)
      setProfile({
        full_name: user.full_name || "",
        title: user.title || "",
        email: user.email || "",
        phone: user.phone || "",
      });
  }, [user]);

  const saveProfile = useMutation({
    mutationFn: () => api.put("/api/auth/profile", profile),
    onSuccess: async () => {
      await refresh();
      push({ kind: "success", message: "Profile updated." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Update failed." }),
  });

  // Password form
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [showPw, setShowPw] = useState(false);
  const changePw = useMutation({
    mutationFn: () =>
      api.post("/api/auth/change-password", {
        current_password: pw.current_password,
        new_password: pw.new_password,
      }),
    onSuccess: () => {
      setPw({ current_password: "", new_password: "", confirm: "" });
      push({ kind: "success", message: "Password changed." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Change failed." }),
  });

  if (!loaded) return <LoadingScreen label="Loading settings…" />;

  const pwOk = pw.new_password.length >= 6;
  const pwMatch = pw.confirm === pw.new_password;

  return (
    <PageContainer>
      <PageHeader icon={SettingsIcon} title="Settings" description="Manage your profile, appearance, and preferences." />

      <Tabs defaultValue="profile">
        <TabsList className="mb-2 flex-wrap">
          <TabsTrigger value="profile"><UserIcon className="h-4 w-4" /> Profile</TabsTrigger>
          <TabsTrigger value="appearance"><Palette className="h-4 w-4" /> Appearance</TabsTrigger>
          <TabsTrigger value="chat"><MessageSquare className="h-4 w-4" /> Chat</TabsTrigger>
          <TabsTrigger value="notifications"><BellRing className="h-4 w-4" /> Notifications</TabsTrigger>
          <TabsTrigger value="security"><KeyRound className="h-4 w-4" /> Security</TabsTrigger>
        </TabsList>

        {/* Profile */}
        <TabsContent value="profile">
          <Card>
            <CardHeader>
              <CardTitle>Profile</CardTitle>
              <CardDescription>Your name and contact details.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label>Full name</Label>
                  <Input
                    value={profile.full_name}
                    onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Title</Label>
                  <Input
                    value={profile.title}
                    onChange={(e) => setProfile({ ...profile, title: e.target.value })}
                    placeholder="Mr / Mrs / Dr…"
                  />
                </div>
                <div className="space-y-2">
                  <Label>Email</Label>
                  <Input
                    type="email"
                    value={profile.email}
                    onChange={(e) => setProfile({ ...profile, email: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Phone</Label>
                  <Input
                    value={profile.phone}
                    onChange={(e) => setProfile({ ...profile, phone: e.target.value })}
                    placeholder="+255…"
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <Button onClick={() => saveProfile.mutate()} disabled={saveProfile.isPending}>
                  <Save className="h-4 w-4" /> Save profile
                </Button>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Appearance */}
        <TabsContent value="appearance">
          <Card>
            <CardHeader>
              <CardTitle>Appearance</CardTitle>
              <CardDescription>Theme and reading preferences.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div>
                <Label className="mb-2 block">Theme</Label>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {THEMES.map((t) => {
                    const Icon = t.icon;
                    const active = pref === t.value;
                    return (
                      <button
                        key={t.value}
                        onClick={() => {
                          setPref(t.value);
                          save({ theme: t.value });
                        }}
                        className={cn(
                          "flex flex-col items-center gap-2 rounded-xl border p-4 text-sm transition-all",
                          active
                            ? "border-primary bg-primary/5 text-primary ring-1 ring-primary"
                            : "hover:border-primary/40 hover:bg-accent",
                        )}
                      >
                        <Icon className="h-5 w-5" />
                        {t.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="divide-y">
                <Row label="Font size" hint="Base text size across the app.">
                  <div className="flex items-center gap-3">
                    <input
                      type="range"
                      min={12}
                      max={24}
                      value={settings.font_size}
                      onChange={(e) => save({ font_size: Number(e.target.value) })}
                      className="w-40 accent-[hsl(var(--primary))]"
                    />
                    <span className="w-8 text-sm text-muted-foreground">{settings.font_size}px</span>
                  </div>
                </Row>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Chat */}
        <TabsContent value="chat">
          <Card>
            <CardHeader>
              <CardTitle>Chat</CardTitle>
              <CardDescription>How the assistant responds and behaves.</CardDescription>
            </CardHeader>
            <CardContent className="divide-y">
              <Row label="Stream responses" hint="Show the reply as it is generated.">
                <Switch
                  checked={settings.stream_responses}
                  onCheckedChange={(v) => save({ stream_responses: v })}
                />
              </Row>
              <Row label="Show tool calls" hint="Reveal the actions the agent takes.">
                <Switch
                  checked={settings.show_tool_calls}
                  onCheckedChange={(v) => save({ show_tool_calls: v })}
                />
              </Row>
              <Row label="Send on Enter" hint="Enter sends; Shift+Enter adds a new line.">
                <Switch
                  checked={settings.send_on_enter}
                  onCheckedChange={(v) => save({ send_on_enter: v })}
                />
              </Row>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Notifications */}
        <TabsContent value="notifications">
          <Card>
            <CardHeader>
              <CardTitle>Notifications</CardTitle>
              <CardDescription>What you get notified about.</CardDescription>
            </CardHeader>
            <CardContent className="divide-y">
              <Row label="In-app notifications" hint="Master switch for pop-up alerts.">
                <Switch
                  checked={settings.notifications}
                  onCheckedChange={(v) => save({ notifications: v })}
                />
              </Row>
              <Row label="Sound alerts" hint="Play a sound with notifications.">
                <Switch
                  checked={settings.sound_alerts}
                  onCheckedChange={(v) => save({ sound_alerts: v })}
                />
              </Row>
              <Row label="Period reminders" hint="Reminders before your periods.">
                <Switch
                  checked={settings.period_reminders}
                  onCheckedChange={(v) => save({ period_reminders: v })}
                />
              </Row>
              <Row label="Announcement alerts" hint="School-wide announcements.">
                <Switch
                  checked={settings.announcement_alerts}
                  onCheckedChange={(v) => save({ announcement_alerts: v })}
                />
              </Row>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Security */}
        <TabsContent value="security" className="space-y-4">
          <AccountCard />
          <Card>
            <CardHeader>
              <CardTitle>Change password</CardTitle>
              <CardDescription>Use a strong, unique password.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:max-w-md">
                <div className="space-y-2">
                  <Label>Current password</Label>
                  <Input
                    type={showPw ? "text" : "password"}
                    value={pw.current_password}
                    onChange={(e) => setPw({ ...pw, current_password: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label>New password</Label>
                  <div className="relative">
                    <Input
                      type={showPw ? "text" : "password"}
                      value={pw.new_password}
                      onChange={(e) => setPw({ ...pw, new_password: e.target.value })}
                      className="pr-10"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPw((v) => !v)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground transition-colors hover:text-foreground"
                      aria-label={showPw ? "Hide password" : "Show password"}
                    >
                      {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  <StrengthMeter value={pw.new_password} />
                </div>
                <div className="space-y-2">
                  <Label>Confirm new password</Label>
                  <Input
                    type={showPw ? "text" : "password"}
                    value={pw.confirm}
                    onChange={(e) => setPw({ ...pw, confirm: e.target.value })}
                    className={cn(pw.confirm && !pwMatch && "border-destructive")}
                  />
                  {pw.confirm && !pwMatch && (
                    <p className="text-xs text-destructive">Passwords do not match.</p>
                  )}
                </div>
              </div>
              <div className="flex justify-end">
                <Button
                  onClick={() => {
                    if (!pwOk)
                      return push({ kind: "warning", message: "New password must be at least 6 characters." });
                    if (!pwMatch)
                      return push({ kind: "warning", message: "Passwords do not match." });
                    changePw.mutate();
                  }}
                  disabled={changePw.isPending || !pwOk || !pwMatch || !pw.current_password}
                >
                  <KeyRound className="h-4 w-4" /> Update password
                </Button>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </PageContainer>
  );
}
