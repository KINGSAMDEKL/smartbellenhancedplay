import { useAuth } from "@/providers/auth";
import { useToast } from "@/providers/toast";
import { useWebSocket } from "@/hooks/useWebSocket";

/**
 * Global listener for the per-user notification channel (/ws/notifications).
 * Surfaces period reminders, announcements, and emergency notices as toasts.
 * Mounted once at the app root; only connects when a user is authenticated.
 */
export function NotificationsListener() {
  const { user } = useAuth();
  const { push } = useToast();

  useWebSocket(user ? "/ws/notifications" : null, {
    enabled: !!user,
    onMessage: (data) => {
      if (data?.type !== "notification") return;
      const emergency = !!data.emergency || data.kind === "emergency";
      push({
        kind: emergency ? "emergency" : data.kind === "announcement" ? "info" : "info",
        title: emergency
          ? "Emergency"
          : data.kind === "announcement"
            ? "Announcement"
            : data.kind === "reminder"
              ? "Reminder"
              : "Notification",
        message: String(data.message ?? ""),
      });
    },
  });

  return null;
}
