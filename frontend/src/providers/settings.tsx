import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { UserSettings } from "@/lib/types";
import { useAuth } from "@/providers/auth";

const FONT_KEY = "smartbell-font-size";

export const DEFAULT_SETTINGS: UserSettings = {
  theme: "dark",
  font_size: 15,
  notifications: true,
  stream_responses: true,
  show_tool_calls: true,
  send_on_enter: true,
  sound_alerts: true,
  period_reminders: true,
  announcement_alerts: true,
};

/**
 * Base text size is applied to the document root, so every rem-based size in
 * the app scales with it. Cached in localStorage and applied synchronously at
 * module load so a reload does not flash at the wrong size before the
 * /api/auth/settings query resolves.
 */
function applyFontSize(px: number) {
  document.documentElement.style.fontSize = `${px}px`;
  localStorage.setItem(FONT_KEY, String(px));
}

const cached = Number(localStorage.getItem(FONT_KEY));
if (cached >= 12 && cached <= 24) {
  document.documentElement.style.fontSize = `${cached}px`;
}

interface SettingsCtx {
  settings: UserSettings;
  /** False until the server copy has loaded (the defaults are in use). */
  loaded: boolean;
  /** Optimistically apply a patch and persist it. */
  save: (patch: Partial<UserSettings>) => void;
  saving: boolean;
}

const Ctx = createContext<SettingsCtx>({
  settings: DEFAULT_SETTINGS,
  loaded: false,
  save: () => {},
  saving: false,
});

/**
 * Single source of truth for per-user preferences. Everything that reads a
 * preference (chat, notifications, text size) goes through here, so a toggle in
 * Settings takes effect app-wide without a reload.
 */
export function SettingsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [local, setLocal] = useState<UserSettings | null>(null);

  const { data } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<UserSettings>("/api/auth/settings"),
    enabled: !!user,
    staleTime: 60_000,
  });

  useEffect(() => {
    if (data) setLocal(data);
  }, [data]);

  const settings = local ?? DEFAULT_SETTINGS;

  useEffect(() => {
    applyFontSize(settings.font_size);
  }, [settings.font_size]);

  const mutation = useMutation({
    mutationFn: (patch: Partial<UserSettings>) => api.put("/api/auth/settings", patch),
    onSettled: () => qc.invalidateQueries({ queryKey: ["settings"] }),
  });

  const save = useCallback(
    (patch: Partial<UserSettings>) => {
      // Apply first so the UI (and anything reading a preference) responds
      // immediately; the request reconciles in the background.
      setLocal((prev) => ({ ...(prev ?? DEFAULT_SETTINGS), ...patch }));
      mutation.mutate(patch);
    },
    [mutation],
  );

  const value = useMemo<SettingsCtx>(
    () => ({ settings, loaded: !!local, save, saving: mutation.isPending }),
    [settings, local, save, mutation.isPending],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSettings() {
  return useContext(Ctx);
}
