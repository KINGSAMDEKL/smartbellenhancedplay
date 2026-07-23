import { useEffect, useRef, useState, useCallback } from "react";
import { wsUrl } from "@/lib/api";

type Status = "connecting" | "open" | "closed";

interface Options {
  onMessage?: (data: any) => void;
  enabled?: boolean;
  reconnect?: boolean;
}

/**
 * Managed WebSocket with auto-reconnect (exponential-ish backoff) that survives
 * component re-renders. Returns the live status and a `send` helper.
 */
export function useWebSocket(path: string | null, opts: Options = {}) {
  const { onMessage, enabled = true, reconnect = true } = opts;
  const [status, setStatus] = useState<Status>("closed");
  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onMessageRef = useRef(onMessage);
  onMessageRef.current = onMessage;
  const closedByUs = useRef(false);

  const send = useCallback((data: unknown) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(typeof data === "string" ? data : JSON.stringify(data));
      return true;
    }
    return false;
  }, []);

  useEffect(() => {
    if (!path || !enabled) return;
    closedByUs.current = false;

    const connect = () => {
      setStatus("connecting");
      const ws = new WebSocket(wsUrl(path));
      wsRef.current = ws;

      ws.onopen = () => {
        retryRef.current = 0;
        setStatus("open");
      };
      ws.onmessage = (ev) => {
        let data: any = ev.data;
        try {
          data = JSON.parse(ev.data);
        } catch {
          /* keep raw */
        }
        onMessageRef.current?.(data);
      };
      ws.onclose = () => {
        setStatus("closed");
        if (!closedByUs.current && reconnect) {
          const delay = Math.min(1000 * 2 ** retryRef.current, 15000);
          retryRef.current += 1;
          timerRef.current = setTimeout(connect, delay);
        }
      };
      ws.onerror = () => ws.close();
    };

    connect();

    return () => {
      closedByUs.current = true;
      if (timerRef.current) clearTimeout(timerRef.current);
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [path, enabled, reconnect]);

  return { status, send };
}
