// Shared API types mirroring the FastAPI response models.

export interface User {
  id: number;
  username: string;
  email: string;
  title: string;
  full_name: string;
  display_name: string;
  role: string;
  phone?: string | null;
  avatar_url?: string | null;
  theme: string;
  /** Set at login time, so this is the start of the current session. */
  last_login?: string | null;
  /** Server-side inactivity timeout for the session cookie, in minutes. */
  session_minutes?: number;
}

export type ThemePref = "light" | "dark" | "system" | "oled";

export interface UserSettings {
  theme: string;
  font_size: number;
  notifications: boolean;
  stream_responses: boolean;
  show_tool_calls: boolean;
  send_on_enter: boolean;
  sound_alerts: boolean;
  period_reminders: boolean;
  announcement_alerts: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: number;
  role: string;
  content: string;
  tool_calls?: string | null;
  created_at: string;
}

// Live chat WebSocket events (server -> client).
export type ChatEvent =
  | { type: "thinking"; content: string }
  | { type: "tool_call"; tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; tool: string; result: unknown }
  | { type: "resume"; content: string }
  | { type: "token"; content: string }
  | { type: "done"; full_response: string }
  | { type: "stopped"; full_response: string }
  | { type: "error"; content: string };

export interface DisplayPeriod {
  period_number?: number | null;
  label?: string;
  subject?: string;
  teacher?: string;
  room?: string;
  start?: string;
  end?: string;
  kind?: string;
  status?: string;
  [k: string]: unknown;
}

export interface DisplayData {
  class: string;
  date: string;
  day: string;
  time_now: string;
  is_school_day: boolean;
  current_period?: Record<string, unknown> | null;
  next_event?: Record<string, unknown> | null;
  minutes_remaining?: number | null;
  periods: DisplayPeriod[];
}

export interface BellSlot {
  label: string;
  start: string;
  end?: string;
  pattern?: string;
  [k: string]: unknown;
}

export interface BellMonitorData {
  date: string;
  day: string;
  time_now: string;
  is_school_day: boolean;
  current_period?: Record<string, unknown> | null;
  next_event?: Record<string, unknown> | null;
  minutes_remaining?: number | null;
  next_ring?: { label: string; time: string; seconds_until: number } | null;
  bell_schedule: BellSlot[];
}

export interface HealthInfo {
  [k: string]: unknown;
}

export interface AdminUser {
  id: number;
  username: string;
  email: string;
  title?: string;
  full_name: string;
  display_name?: string;
  role: string;
  phone?: string | null;
  is_active?: boolean;
  last_login?: string | null;
  periods_per_week?: number;
  assignments_count?: number;
  created_at?: string | null;
  [k: string]: unknown;
}

export interface LogEntry {
  id?: number;
  user_id?: number | null;
  user?: string;
  command?: string;
  result?: string;
  detail?: string;
  created_at?: string;
  [k: string]: unknown;
}

export interface Notification {
  id: string;
  kind: string;
  message: string;
  emergency?: boolean;
  at: number;
}
