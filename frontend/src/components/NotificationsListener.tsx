import { useAuth } from "@/providers/auth";
import { useToast } from "@/providers/toast";
import { useSettings } from "@/providers/settings";
import { useWebSocket } from "@/hooks/useWebSocket";

/**
 * Short two-tone chime via WebAudio, so an alert is noticeable when the tab is
 * not in focus. Browsers block audio until the page has been interacted with;
 * that rejection is not worth surfacing, so failures are swallowed.
 */
function chime(urgent: boolean) {
  try {
    const Ctor = window.AudioContext ?? (window as any).webkitAudioContext;
    if (!Ctor) return;
    const ctx = new Ctor();
    const play = (freq: number, at: number, dur: number) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, ctx.currentTime + at);
      gain.gain.exponentialRampToValueAtTime(0.2, ctx.currentTime + at + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + at + dur);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + at);
      osc.stop(ctx.currentTime + at + dur);
    };
    play(880, 0, 0.18);
    play(urgent ? 1320 : 660, 0.2, 0.22);
    setTimeout(() => ctx.close(), 800);
  } catch {
    /* audio blocked or unavailable — the toast is still shown */
  }
}

/**
 * Global listener for the per-user notification channel (/ws/notifications).
 * Surfaces period reminders, announcements, and emergency notices as toasts,
 * respecting each user's notification preferences. Mounted once at the app
 * root; only connects when a user is authenticated.
 */
export function NotificationsListener() {
  const { user } = useAuth();
  const { push } = useToast();
  const { settings } = useSettings();

  useWebSocket(user ? "/ws/notifications" : null, {
    enabled: !!user,
    onMessage: (data) => {
      if (data?.type !== "notification") return;
      const emergency = !!data.emergency || data.kind === "emergency";
      const kind: "reminder" | "announcement" | "notice" =
        data.kind === "reminder" ? "reminder" : data.kind === "announcement" ? "announcement" : "notice";

      // Respect each user's preferences: reminders, announcements, and the
      // master switch. Emergency alerts always surface.
      if (!emergency) {
        if (!settings.notifications) return;
        if (kind === "reminder" && !settings.period_reminders) return;
        if (kind === "announcement" && !settings.announcement_alerts) return;
      }

      if (settings.sound_alerts) chime(emergency);

      push({
        kind: emergency ? "emergency" : "info",
        title: emergency
          ? "Emergency"
          : kind === "announcement"
            ? "Announcement"
            : kind === "reminder"
              ? "Reminder"
              : "Notification",
        message: String(data.message ?? ""),
      });
    },
  });

  return null;
}
