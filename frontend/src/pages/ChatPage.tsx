import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Send,
  Square,
  Wrench,
  Sparkles,
  Bell,
  ChevronRight,
  ChevronDown,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ChatMessage, Conversation } from "@/lib/types";
import { useAuth } from "@/providers/auth";
import { useToast } from "@/providers/toast";
import { useWebSocket } from "@/hooks/useWebSocket";
import { cn, initials } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Spinner } from "@/components/ui/misc";

interface ToolEvent {
  tool: string;
  args?: Record<string, unknown>;
  result?: unknown;
}

interface UiMessage {
  id: string | number;
  role: "user" | "assistant";
  content: string;
  tools?: ToolEvent[];
}

function MarkdownBubble({ content }: { content: string }) {
  return (
    <div className="prose-chat text-sm">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  );
}

function ToolChip({ t }: { t: ToolEvent }) {
  return (
    <div className="mt-2 flex items-center gap-2 rounded-lg border bg-muted/50 px-3 py-1.5 text-xs text-muted-foreground">
      <Wrench className="h-3.5 w-3.5 text-primary" />
      <span className="font-medium text-foreground">{t.tool}</span>
      {t.args && Object.keys(t.args).length > 0 && (
        <span className="truncate opacity-70">
          {Object.entries(t.args)
            .map(([k, v]) => `${k}: ${String(v)}`)
            .join(", ")}
        </span>
      )}
    </div>
  );
}

/**
 * Collapsible reveal of the tools an assistant message used. Tool names/args are
 * hidden by default and only shown after the user clicks — the chat never leaks
 * the real tools without an explicit reveal.
 */
function ToolDetails({ tools }: { tools: ToolEvent[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mb-1.5">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
      >
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        <Wrench className="h-3.5 w-3.5" />
        {open ? "Hide details" : `Show details (${tools.length})`}
      </button>
      {open && (
        <div className="mt-0.5">
          {tools.map((t, i) => (
            <ToolChip key={i} t={t} />
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * The live "thinking" indicator. Shows a generic status while the model works;
 * the actual tool activity is revealed only when the user clicks to expand.
 */
function ThinkingBubble({ label, tools }: { label: string; tools: ToolEvent[] }) {
  const [open, setOpen] = useState(false);
  const hasDetails = tools.length > 0;
  return (
    <div className="flex gap-3 animate-fade-in">
      <Avatar className="h-8 w-8 shrink-0">
        <AvatarFallback className="bg-primary/15 text-primary">
          <Bell className="h-4 w-4" />
        </AvatarFallback>
      </Avatar>
      <div className="rounded-2xl border bg-card">
        <button
          type="button"
          onClick={() => hasDetails && setOpen((o) => !o)}
          className={cn(
            "flex w-full items-center gap-2 px-4 py-3 text-left",
            hasDetails && "cursor-pointer",
          )}
          title={hasDetails ? "Click to see what I'm doing" : undefined}
        >
          <span className="flex gap-1">
            <span className="typing-dot h-2 w-2 rounded-full bg-muted-foreground" />
            <span className="typing-dot h-2 w-2 rounded-full bg-muted-foreground" />
            <span className="typing-dot h-2 w-2 rounded-full bg-muted-foreground" />
          </span>
          <span className="text-xs text-muted-foreground">{label}</span>
          {hasDetails &&
            (open ? (
              <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
            ))}
        </button>
        {open && hasDetails && (
          <div className="border-t px-3 pb-2">
            {tools.map((t, i) => (
              <ToolChip key={i} t={t} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

const SUGGESTIONS = [
  "What's my timetable today?",
  "Postpone my next class",
  "Who is teaching Form 3 Science now?",
  "Announce assembly to all staff",
];

export default function ChatPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { user } = useAuth();
  const { push } = useToast();

  // First message for a brand-new chat. Set in handleSend right before we
  // navigate to /chat/:id; sent automatically once that conversation's socket
  // opens, so the user never has to type twice. React Router reuses this same
  // ChatPage instance across the navigation, so component state survives.
  const [pending, setPending] = useState<string | null>(null);
  const pendingSentRef = useRef(false);
  const newChatConvRef = useRef<string | null>(null);

  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [thinking, setThinking] = useState<string | null>(null);
  const [toolsLive, setToolsLive] = useState<ToolEvent[]>([]);
  const streamRef = useRef("");
  const toolsRef = useRef<ToolEvent[]>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Load messages for the active conversation.
  const { data: history } = useQuery({
    queryKey: ["messages", conversationId],
    queryFn: () => api.get<ChatMessage[]>(`/api/chat/${conversationId}/messages`),
    enabled: !!conversationId,
  });

  useEffect(() => {
    if (!conversationId) {
      setMessages([]);
      return;
    }
    if (history) {
      // A brand-new chat's history is empty while the first message is still in
      // flight; don't clobber the optimistic message we just placed.
      if (history.length === 0 && newChatConvRef.current === conversationId) return;
      setMessages(
        history
          .filter((m) => m.role === "user" || m.role === "assistant")
          .map((m) => ({
            id: m.id,
            role: m.role as "user" | "assistant",
            content: m.content,
          })),
      );
    }
  }, [history, conversationId]);

  const scrollToBottom = () => {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    });
  };
  useEffect(scrollToBottom, [messages, thinking, streaming]);

  // Chat WebSocket for the active conversation.
  const { send, status } = useWebSocket(conversationId ? `/ws/chat/${conversationId}` : null, {
    enabled: !!conversationId,
    onMessage: (data) => {
      switch (data?.type) {
        case "thinking":
          setThinking(String(data.content || "Thinking…"));
          break;
        case "tool_call":
          toolsRef.current = [...toolsRef.current, { tool: data.tool, args: data.args }];
          setToolsLive(toolsRef.current);
          // Keep the label generic — the real tool is revealed only on click.
          setThinking("Working on it…");
          break;
        case "tool_result":
          break;
        case "resume":
          streamRef.current = String(data.content || "");
          setStreaming(true);
          updateAssistantDraft();
          break;
        case "token":
          streamRef.current += String(data.content || "");
          setStreaming(true);
          setThinking(null);
          updateAssistantDraft();
          break;
        case "done":
        case "stopped":
          finalizeAssistant(String(data.full_response ?? streamRef.current));
          break;
        case "error":
          push({ kind: "error", message: String(data.content || "Something went wrong.") });
          setStreaming(false);
          setThinking(null);
          break;
      }
    },
  });

  // Send the first message as soon as the new conversation's socket is open.
  useEffect(() => {
    if (pending && !pendingSentRef.current && conversationId && status === "open") {
      pendingSentRef.current = true;
      const ok = send({ type: "message", content: pending });
      if (ok) setPending(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending, conversationId, status]);

  const updateAssistantDraft = () => {
    setMessages((prev) => {
      const next = [...prev];
      const last = next[next.length - 1];
      if (last && last.role === "assistant" && last.id === "streaming") {
        next[next.length - 1] = { ...last, content: streamRef.current, tools: toolsRef.current };
      } else {
        next.push({
          id: "streaming",
          role: "assistant",
          content: streamRef.current,
          tools: toolsRef.current,
        });
      }
      return next;
    });
  };

  const finalizeAssistant = (full: string) => {
    setStreaming(false);
    setThinking(null);
    streamRef.current = "";
    const tools = toolsRef.current;
    toolsRef.current = [];
    setToolsLive([]);
    setMessages((prev) => {
      const next = [...prev];
      const last = next[next.length - 1];
      if (last && last.id === "streaming") {
        next[next.length - 1] = { id: Date.now(), role: "assistant", content: full, tools };
      } else {
        next.push({ id: Date.now(), role: "assistant", content: full, tools });
      }
      return next;
    });
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };

  const startNewChat = async (firstMessage?: string) => {
    const conv = await api.post<Conversation>("/api/chat/new", {
      title: firstMessage ? firstMessage.slice(0, 40) : "New chat",
    });
    qc.invalidateQueries({ queryKey: ["conversations"] });
    navigate(`/chat/${conv.id}`);
    return conv.id;
  };

  const handleSend = async (text?: string) => {
    const content = (text ?? draft).trim();
    if (!content || streaming) return;
    setDraft("");

    toolsRef.current = [];
    setToolsLive([]);

    if (!conversationId) {
      // Brand-new chat: create it, show the message optimistically, and queue it
      // to send once the new conversation's socket opens. React Router keeps this
      // same component mounted across the navigation, so this state survives.
      const id = await startNewChat(content);
      newChatConvRef.current = String(id);
      pendingSentRef.current = false;
      setMessages([{ id: Date.now(), role: "user", content }]);
      setThinking("Thinking…");
      setPending(content);
      return;
    }

    setMessages((prev) => [...prev, { id: Date.now(), role: "user", content }]);
    setThinking("Thinking…");
    const ok = send({ type: "message", content });
    if (!ok) push({ kind: "warning", message: "Reconnecting… please resend in a moment." });
  };

  const stop = () => send({ type: "stop" });

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const empty = messages.length === 0;
  const wsConnecting = !!conversationId && status !== "open";

  return (
    <div className="flex h-full">
      {/* Chat main (the sidebar + its toggle live in the AppShell now) */}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-12 items-center gap-2 border-b px-3">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Sparkles className="h-4 w-4 text-primary" />
            Assistant
          </div>
          {wsConnecting && (
            <span className="ml-2 flex items-center gap-1 text-xs text-muted-foreground">
              <Spinner className="h-3 w-3" /> connecting
            </span>
          )}
        </div>

        <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-6">
            {empty ? (
              <div className="flex flex-col items-center justify-center gap-6 py-16 text-center">
                <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-lg">
                  <Bell className="h-8 w-8" />
                </div>
                <div>
                  <h2 className="text-xl font-bold">Hi {user?.display_name?.split(" ")[0] || "there"} 👋</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Ask about timetables, bells, or manage your day.
                  </p>
                </div>
                <div className="grid w-full max-w-lg grid-cols-1 gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      onClick={() => handleSend(s)}
                      className="rounded-xl border bg-card p-3 text-left text-sm transition-colors hover:border-primary/40 hover:bg-accent"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-5">
                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={cn("flex gap-3 animate-fade-in", m.role === "user" && "flex-row-reverse")}
                  >
                    <Avatar className="h-8 w-8 shrink-0">
                      <AvatarFallback
                        className={cn(
                          m.role === "assistant" ? "bg-primary/15 text-primary" : "bg-secondary text-secondary-foreground",
                        )}
                      >
                        {m.role === "assistant" ? <Bell className="h-4 w-4" /> : initials(user?.full_name || "U")}
                      </AvatarFallback>
                    </Avatar>
                    <div
                      className={cn(
                        "max-w-[85%] rounded-2xl px-4 py-2.5",
                        m.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "border bg-card",
                      )}
                    >
                      {m.role === "assistant" ? (
                        <>
                          {m.tools && m.tools.length > 0 && <ToolDetails tools={m.tools} />}
                          {m.content ? (
                            <MarkdownBubble content={m.content} />
                          ) : (
                            <span className="text-sm text-muted-foreground">…</span>
                          )}
                        </>
                      ) : (
                        <p className="whitespace-pre-wrap text-sm">{m.content}</p>
                      )}
                    </div>
                  </div>
                ))}

                {thinking && !streaming && (
                  <ThinkingBubble label={thinking} tools={toolsLive} />
                )}
              </div>
            )}
          </div>
        </div>

        {/* Composer */}
        <div className="border-t bg-background/80 p-3 backdrop-blur">
          <div className="mx-auto flex w-full max-w-3xl items-end gap-2">
            <Textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Message SmartBell…"
              rows={1}
              className="max-h-40 min-h-[44px] flex-1 resize-none"
            />
            {streaming ? (
              <Button variant="destructive" size="icon" onClick={stop} aria-label="Stop">
                <Square className="h-4 w-4" />
              </Button>
            ) : (
              <Button
                size="icon"
                onClick={() => handleSend()}
                disabled={!draft.trim()}
                aria-label="Send"
              >
                <Send className="h-4 w-4" />
              </Button>
            )}
          </div>
          <p className="mx-auto mt-1.5 max-w-3xl text-center text-[11px] text-muted-foreground">
            SmartBell can take real actions on your timetable — review before confirming.
          </p>
        </div>
      </div>
    </div>
  );
}
