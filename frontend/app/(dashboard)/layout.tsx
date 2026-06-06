"use client";

import { useCallback } from "react";
import { Sidebar } from "@/components/layout/sidebar";
import { ToastContainer } from "@/components/notifications/toast-container";
import {
  useWebSocket,
  useNotificationToasts,
  type WebSocketMessage,
  CALLS_REFRESH_EVENT,
} from "@/lib/websocket";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { toasts, addToast, removeToast } = useNotificationToasts();

  const handleWebSocketMessage = useCallback((message: WebSocketMessage) => {
    if (message.type === "call_update") {
      const raw = message as unknown as {
        call?: { status?: string; details?: { patient_id?: string } };
      };
      const patientId = raw.call?.details?.patient_id;
      if (patientId) {
        window.dispatchEvent(
          new CustomEvent(CALLS_REFRESH_EVENT, { detail: { patientId } })
        );
      }
      // Intermediate push: transcript is in DB; triage still running — no toast.
      if (raw.call?.status === "transcript_ready") {
        return;
      }
    }

    if (
      message.type === "notification" ||
      message.type === "escalation" ||
      message.type === "call_update" ||
      message.type === "urgent_during_call" ||
      message.type === "call_completed"
    ) {
      addToast(message);
    }
  }, [addToast]);

  useWebSocket({
    onMessage: handleWebSocketMessage,
    onConnect: () => console.log("Connected to real-time notifications"),
    onDisconnect: () => console.log("Disconnected from notifications"),
  });

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />
      <main className="flex-1 ml-56">
        {children}
      </main>
      
      {/* Real-time notification toasts */}
      <ToastContainer toasts={toasts} onRemove={removeToast} />
      
      {/* Connection indicator (hidden but useful for debugging) */}
      {/* {!isConnected && (
        <div className="fixed bottom-4 left-60 text-xs text-muted-foreground">
          Reconnecting...
        </div>
      )} */}
    </div>
  );
}
