"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { api } from "./api";

type CallsRefreshDetail = { patientId?: string };

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws/notifications";

/** Dispatched when call transcript or analysis updates so pages can refetch. */
export const CALLS_REFRESH_EVENT = "tether:calls-refresh";

export interface WebSocketMessage {
  type: string;
  title?: string;
  message?: string;
  urgency_level?: string;
  data?: Record<string, any>;
  timestamp?: string;
}

interface UseWebSocketOptions {
  onMessage?: (message: WebSocketMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  autoReconnect?: boolean;
  reconnectInterval?: number;
}

export function useWebSocket(options: UseWebSocketOptions = {}) {
  const {
    onMessage,
    onConnect,
    onDisconnect,
    autoReconnect = true,
    reconnectInterval = 5000,
  } = options;

  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<WebSocketMessage | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const pingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Keep latest handlers without recreating `connect` / re-running the socket effect
  const onMessageRef = useRef(onMessage);
  const onConnectRef = useRef(onConnect);
  const onDisconnectRef = useRef(onDisconnect);
  onMessageRef.current = onMessage;
  onConnectRef.current = onConnect;
  onDisconnectRef.current = onDisconnect;

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      return;
    }

    try {
      const ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        console.log("WebSocket connected");
        setIsConnected(true);
        onConnectRef.current?.();

        // Setup ping interval to keep connection alive
        pingIntervalRef.current = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 30000);
      };

      ws.onmessage = (event) => {
        if (event.data === "pong") {
          return; // Ignore pong responses
        }

        try {
          const message = JSON.parse(event.data) as WebSocketMessage;
          setLastMessage(message);
          onMessageRef.current?.(message);
        } catch (e) {
          console.warn("Failed to parse WebSocket message:", event.data);
        }
      };

      ws.onclose = () => {
        console.log("WebSocket disconnected");
        setIsConnected(false);
        onDisconnectRef.current?.();

        // Clear ping interval
        if (pingIntervalRef.current) {
          clearInterval(pingIntervalRef.current);
        }

        // Auto reconnect
        if (autoReconnect) {
          reconnectTimeoutRef.current = setTimeout(() => {
            console.log("Attempting to reconnect...");
            connect();
          }, reconnectInterval);
        }
      };

      ws.onerror = (error) => {
        console.error("WebSocket error:", error);
      };

      wsRef.current = ws;
    } catch (error) {
      console.error("Failed to create WebSocket:", error);
    }
  }, [autoReconnect, reconnectInterval]);

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
    }
    if (pingIntervalRef.current) {
      clearInterval(pingIntervalRef.current);
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
  }, []);

  useEffect(() => {
    connect();

    return () => {
      disconnect();
    };
  }, [connect, disconnect]);

  return {
    isConnected,
    lastMessage,
    connect,
    disconnect,
  };
}

// Notification toast component hook
export function useNotificationToasts() {
  const [toasts, setToasts] = useState<WebSocketMessage[]>([]);

  const addToast = useCallback((message: WebSocketMessage) => {
    setToasts((prev) => [...prev, message]);

    // Auto-remove after 5 seconds
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t !== message));
    }, 5000);
  }, []);

  const removeToast = useCallback((index: number) => {
    setToasts((prev) => prev.filter((_, i) => i !== index));
  }, []);

  return { toasts, addToast, removeToast };
}

/** Refetch calls when the server pushes `call_update` (e.g. transcript ready). */
export function useCallsRefresh(
  loadData: () => void | Promise<void>,
  onlyPatientId?: string | null
) {
  useEffect(() => {
    const handler = (e: Event) => {
      const ce = e as CustomEvent<CallsRefreshDetail>;
      const pid = ce.detail?.patientId;
      if (onlyPatientId != null && onlyPatientId !== "" && pid !== onlyPatientId) {
        return;
      }
      void Promise.resolve(loadData());
    };
    window.addEventListener(CALLS_REFRESH_EVENT, handler);
    return () => window.removeEventListener(CALLS_REFRESH_EVENT, handler);
  }, [loadData, onlyPatientId]);
}

/** Shape needed to nudge Vapi reconcile while Mongo is still mid-flight. */
export interface PendingPollCall {
  status?: string;
  vapi_call_id?: string;
  /** When set, triage finished — only status refresh needed (rare edge case). */
  summary?: string | null;
}

/**
 * Poll while a call is still connecting / processing.
 * Also hits `GET /calls/status/:vapiCallId` so the backend can reconcile from Vapi
 * when `end-of-call-report` webhooks never arrive (tunnel down, wrong URL, etc.).
 * Listing calls alone does not trigger reconcile — that was why rows stayed in_progress.
 */
export function usePendingCallsPoll(
  calls: PendingPollCall[],
  loadData: () => void | Promise<void>,
  intervalMs = 2500
) {
  useEffect(() => {
    const pending = calls.some((c) =>
      ["processing", "in_progress", "initiating"].includes(c.status || "")
    );
    if (!pending) return;

    const tick = async () => {
      const stuck = calls.filter(
        (c) =>
          ["processing", "in_progress", "initiating"].includes(c.status || "") &&
          Boolean(c.vapi_call_id?.trim())
      );
      await Promise.all(
        stuck.map((c) => api.calls.getVapiStatus(c.vapi_call_id as string))
      );
      await Promise.resolve(loadData());
    };

    void tick();
    const id = setInterval(() => void tick(), intervalMs);
    return () => clearInterval(id);
  }, [calls, loadData, intervalMs]);
}
