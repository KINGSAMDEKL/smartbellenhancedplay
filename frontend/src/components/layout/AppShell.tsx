import { useMemo, useState } from "react";
import {
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  MessageSquare,
  Settings,
  Shield,
  Bell,
  LogOut,
  Sun,
  Moon,
  MonitorSmartphone,
  CircleDot,
  ChevronDown,
  PanelLeft,
  PanelLeftClose,
  Plus,
  Trash2,
} from "lucide-react";
import { useAuth, isAdminLike } from "@/providers/auth";
import { useTheme } from "@/providers/theme";
import { api } from "@/lib/api";
import type { Conversation, ThemePref } from "@/lib/types";
import { cn, initials, relativeDay } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown";

/** Shared context so child routes (e.g. the chat page) can toggle the one sidebar. */
export interface ShellContext {
  sidebarOpen: boolean;
  setSidebarOpen: React.Dispatch<React.SetStateAction<boolean>>;
  toggleSidebar: () => void;
}

const THEMES: { value: ThemePref; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "oled", label: "OLED black", icon: CircleDot },
  { value: "system", label: "System", icon: MonitorSmartphone },
];

function BrandMark() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
        <Bell className="h-5 w-5" />
      </div>
      <div className="leading-tight">
        <p className="text-sm font-bold tracking-tight">SmartBell</p>
        <p className="text-[11px] text-muted-foreground">School Assistant</p>
      </div>
    </div>
  );
}

function ThemeToggle() {
  const { pref, setPref } = useTheme();
  const current = THEMES.find((t) => t.value === pref) ?? THEMES[1];
  const Icon = current.icon;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Theme">
          <Icon className="h-5 w-5" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>Appearance</DropdownMenuLabel>
        {THEMES.map((t) => {
          const TIcon = t.icon;
          return (
            <DropdownMenuItem key={t.value} onClick={() => setPref(t.value)}>
              <TIcon className="h-4 w-4" />
              <span>{t.label}</span>
              {pref === t.value && <span className="ml-auto text-xs text-primary">●</span>}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const NAV = [
  { to: "/", label: "Chat", icon: MessageSquare, end: true },
  { to: "/bell-monitor", label: "Bell Monitor", icon: Bell, adminOnly: true },
  { to: "/admin", label: "Admin", icon: Shield, adminOnly: true },
  { to: "/settings", label: "Settings", icon: Settings },
];

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useAuth();
  const admin = isAdminLike(user);
  return (
    <nav className="flex flex-col gap-1 px-3 py-4">
      {NAV.filter((n) => !n.adminOnly || admin).map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
              )
            }
          >
            <Icon className="h-[18px] w-[18px]" />
            {item.label}
          </NavLink>
        );
      })}
    </nav>
  );
}

/** Conversation history — lives in the unified sidebar, shown on chat routes. */
function ConversationList({ onNavigate }: { onNavigate?: () => void }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { conversationId } = useParams();

  const { data: conversations = [] } = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api.get<Conversation[]>("/api/chat/history"),
  });

  const convList = useMemo(
    () => [...conversations].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [conversations],
  );

  const deleteConversation = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    await api.del(`/api/chat/${id}`);
    qc.invalidateQueries({ queryKey: ["conversations"] });
    if (id === conversationId) navigate("/");
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col border-t">
      <div className="px-3 pb-2 pt-3">
        <p className="px-1 pb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          Conversations
        </p>
        <Button
          className="w-full justify-start"
          onClick={() => {
            navigate("/");
            onNavigate?.();
          }}
        >
          <Plus className="h-4 w-4" /> New chat
        </Button>
      </div>
      <div className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2 pb-3">
        {convList.map((c) => (
          <button
            key={c.id}
            onClick={() => {
              navigate(`/chat/${c.id}`);
              onNavigate?.();
            }}
            className={cn(
              "group flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors",
              c.id === conversationId
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:bg-accent hover:text-foreground",
            )}
          >
            <MessageSquare className="h-4 w-4 shrink-0" />
            <span className="min-w-0 flex-1 truncate">{c.title || "Untitled"}</span>
            <span className="hidden shrink-0 text-[10px] opacity-60 group-hover:hidden sm:inline">
              {relativeDay(c.updated_at)}
            </span>
            <span
              onClick={(e) => deleteConversation(c.id, e)}
              className="hidden rounded p-1 hover:bg-destructive/15 hover:text-destructive group-hover:block"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </span>
          </button>
        ))}
        {convList.length === 0 && (
          <p className="px-3 py-6 text-center text-xs text-muted-foreground">
            No conversations yet.
          </p>
        )}
      </div>
    </div>
  );
}

/** The single unified sidebar body: brand, nav, and (on chat routes) conversations. */
function SidebarBody({ onNavigate, onCollapse }: { onNavigate?: () => void; onCollapse?: () => void }) {
  const location = useLocation();
  const isChat = location.pathname === "/" || location.pathname.startsWith("/chat");
  return (
    <>
      <div className="flex h-16 shrink-0 items-center justify-between border-b px-5">
        <BrandMark />
        {onCollapse && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onCollapse}
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
          >
            <PanelLeftClose className="h-5 w-5" />
          </Button>
        )}
      </div>
      <SidebarNav onNavigate={onNavigate} />
      {isChat ? (
        <ConversationList onNavigate={onNavigate} />
      ) : (
        <div className="flex-1" />
      )}
      <div className="border-t p-3 text-center text-[11px] text-muted-foreground">
        SmartBell v1 · CIVE
      </div>
    </>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex items-center gap-2 rounded-lg p-1 pr-2 transition-colors hover:bg-accent">
          <Avatar className="h-8 w-8">
            {user.avatar_url && <AvatarImage src={user.avatar_url} alt={user.display_name} />}
            <AvatarFallback>{initials(user.full_name || user.username)}</AvatarFallback>
          </Avatar>
          <div className="hidden text-left sm:block">
            <p className="max-w-[140px] truncate text-sm font-medium leading-tight">
              {user.display_name || user.full_name}
            </p>
            <p className="text-[11px] capitalize text-muted-foreground">
              {user.role.replace(/_/g, " ").toLowerCase()}
            </p>
          </div>
          <ChevronDown className="hidden h-4 w-4 text-muted-foreground sm:block" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel>{user.email}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => navigate("/settings")}>
          <Settings className="h-4 w-4" /> Settings
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onClick={() => logout()}
          className="text-destructive focus:text-destructive"
        >
          <LogOut className="h-4 w-4" /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function AppShell() {
  // One unified sidebar. Hidden by default on every load (i.e. at login);
  // reopened on demand via the header toggle.
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleSidebar = () => {
    // On desktop the sidebar slides in/out; on mobile it's a drawer.
    if (window.matchMedia("(min-width: 1024px)").matches) {
      setSidebarOpen((v) => !v);
    } else {
      setMobileOpen((v) => !v);
    }
  };

  const shellContext: ShellContext = { sidebarOpen, setSidebarOpen, toggleSidebar };

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      {/* Desktop unified sidebar (nav + conversations), hidden by default */}
      <aside
        className={cn(
          "hidden shrink-0 flex-col border-r bg-sidebar transition-all lg:flex",
          sidebarOpen ? "w-72" : "lg:w-0 lg:overflow-hidden lg:border-r-0",
        )}
      >
        <SidebarBody onCollapse={() => setSidebarOpen(false)} />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute left-0 top-0 flex h-full w-72 flex-col border-r bg-sidebar animate-slide-in">
            <SidebarBody
              onNavigate={() => setMobileOpen(false)}
              onCollapse={() => setMobileOpen(false)}
            />
          </aside>
        </div>
      )}

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between gap-3 border-b bg-background/80 px-4 backdrop-blur">
          <div className="flex items-center gap-2">
            {/* Single toggle: opens the sidebar. When the sidebar is open on
                desktop it hosts its own collapse button, so this one hides. */}
            <Button
              variant="ghost"
              size="icon"
              onClick={toggleSidebar}
              aria-label="Show sidebar"
              title="Show sidebar"
              className={cn(sidebarOpen && "lg:hidden")}
            >
              <PanelLeft className="h-5 w-5" />
            </Button>
            <div className="lg:hidden">
              <BrandMark />
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <ThemeToggle />
            <UserMenu />
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-hidden">
          <Outlet context={shellContext} />
        </main>
      </div>
    </div>
  );
}
