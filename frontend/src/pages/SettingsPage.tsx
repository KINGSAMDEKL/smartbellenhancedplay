import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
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
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { UserSettings, ThemePref } from "@/lib/types";
import { useAuth } from "@/providers/auth";
import { useTheme } from "@/providers/theme";
import { useToast } from "@/providers/toast";
import { PageContainer, PageHeader } from "@/components/layout/Page";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoadingScreen } from "@/components/ui/misc";
import { cn } from "@/lib/utils";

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

export default function SettingsPage() {
  const { user, refresh } = useAuth();
  const { pref, setPref } = useTheme();
  const { push } = useToast();
  const qc = useQueryClient();

  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<UserSettings>("/api/auth/settings"),
  });

  const [local, setLocal] = useState<UserSettings | null>(null);
  useEffect(() => {
    if (settings) setLocal(settings);
  }, [settings]);

  const saveSettings = useMutation({
    mutationFn: (patch: Partial<UserSettings>) => api.put("/api/auth/settings", patch),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      push({ kind: "success", message: "Settings saved." });
    },
    onError: (e) => push({ kind: "error", message: e instanceof ApiError ? e.detail : "Save failed." }),
  });

  const set = (patch: Partial<UserSettings>) => {
    setLocal((prev) => (prev ? { ...prev, ...patch } : prev));
    saveSettings.mutate(patch);
  };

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

  if (isLoading || !local) return <LoadingScreen label="Loading settings…" />;

  return (
    <PageContainer>
      <PageHeader icon={SettingsIcon} title="Settings" description="Manage your profile, appearance, and preferences." />

      <Tabs defaultValue="profile">
        <TabsList className="mb-2 flex-wrap">
          <TabsTrigger value="profile"><UserIcon className="h-4 w-4" /> Profile</TabsTrigger>
          <TabsTrigger value="appearance"><Palette className="h-4 w-4" /> Appearance</TabsTrigger>
          <TabsTrigger value="chat"><MessageSquare className="h-4 w-4" /> Chat &amp; Voice</TabsTrigger>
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
                          set({ theme: t.value });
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
                      max={20}
                      value={local.font_size}
                      onChange={(e) => set({ font_size: Number(e.target.value) })}
                      className="w-40 accent-[hsl(var(--primary))]"
                    />
                    <span className="w-8 text-sm text-muted-foreground">{local.font_size}px</span>
                  </div>
                </Row>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Chat & Voice */}
        <TabsContent value="chat">
          <Card>
            <CardHeader>
              <CardTitle>Chat &amp; Voice</CardTitle>
              <CardDescription>How the assistant responds and behaves.</CardDescription>
            </CardHeader>
            <CardContent className="divide-y">
              <Row label="Stream responses" hint="Show the reply as it is generated.">
                <Switch checked={local.stream_responses} onCheckedChange={(v) => set({ stream_responses: v })} />
              </Row>
              <Row label="Show tool calls" hint="Reveal the actions the agent takes.">
                <Switch checked={local.show_tool_calls} onCheckedChange={(v) => set({ show_tool_calls: v })} />
              </Row>
              <Row label="Send on Enter" hint="Enter sends; Shift+Enter adds a new line.">
                <Switch checked={local.send_on_enter} onCheckedChange={(v) => set({ send_on_enter: v })} />
              </Row>
              <Row label="Voice input" hint="Enable microphone dictation in chat.">
                <Switch checked={local.voice_enabled} onCheckedChange={(v) => set({ voice_enabled: v })} />
              </Row>
              <Row label="Speak replies" hint="Read the assistant's replies aloud.">
                <Switch checked={local.speak_replies} onCheckedChange={(v) => set({ speak_replies: v })} />
              </Row>
              <Row label="Speech language">
                <Select
                  className="w-40"
                  value={local.speech_lang}
                  onChange={(e) => set({ speech_lang: e.target.value })}
                >
                  <option value="en-US">English (US)</option>
                  <option value="en-GB">English (UK)</option>
                  <option value="sw-TZ">Kiswahili (TZ)</option>
                </Select>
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
                <Switch checked={local.notifications} onCheckedChange={(v) => set({ notifications: v })} />
              </Row>
              <Row label="Sound alerts" hint="Play a sound with notifications.">
                <Switch checked={local.sound_alerts} onCheckedChange={(v) => set({ sound_alerts: v })} />
              </Row>
              <Row label="Period reminders" hint="Reminders before your periods.">
                <Switch checked={local.period_reminders} onCheckedChange={(v) => set({ period_reminders: v })} />
              </Row>
              <Row label="Announcement alerts" hint="School-wide announcements.">
                <Switch
                  checked={local.announcement_alerts}
                  onCheckedChange={(v) => set({ announcement_alerts: v })}
                />
              </Row>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Security */}
        <TabsContent value="security">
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
                    type="password"
                    value={pw.current_password}
                    onChange={(e) => setPw({ ...pw, current_password: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label>New password</Label>
                  <Input
                    type="password"
                    value={pw.new_password}
                    onChange={(e) => setPw({ ...pw, new_password: e.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Confirm new password</Label>
                  <Input
                    type="password"
                    value={pw.confirm}
                    onChange={(e) => setPw({ ...pw, confirm: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <Button
                  onClick={() => {
                    if (pw.new_password.length < 6)
                      return push({ kind: "warning", message: "New password must be at least 6 characters." });
                    if (pw.new_password !== pw.confirm)
                      return push({ kind: "warning", message: "Passwords do not match." });
                    changePw.mutate();
                  }}
                  disabled={changePw.isPending}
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
