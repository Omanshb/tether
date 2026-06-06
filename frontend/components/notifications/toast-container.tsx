"use client";

import { motion, AnimatePresence } from "framer-motion";
import { X, AlertTriangle, CheckCircle, Info, Phone } from "lucide-react";
import { type WebSocketMessage } from "@/lib/websocket";
import { cn } from "@/lib/utils";

interface ToastContainerProps {
  toasts: WebSocketMessage[];
  onRemove: (index: number) => void;
}

export function ToastContainer({ toasts, onRemove }: ToastContainerProps) {
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
      <AnimatePresence mode="popLayout">
        {toasts.map((toast, index) => (
          <Toast key={index} toast={toast} onRemove={() => onRemove(index)} />
        ))}
      </AnimatePresence>
    </div>
  );
}

function Toast({
  toast,
  onRemove,
}: {
  toast: WebSocketMessage;
  onRemove: () => void;
}) {
  const getIcon = () => {
    switch (toast.type) {
      case "escalation":
      case "urgent_during_call":
        return <AlertTriangle className="h-4 w-4 text-error" />;
      case "call_completed":
        return <CheckCircle className="h-4 w-4 text-success" />;
      case "call_update":
        return <Phone className="h-4 w-4 text-info" />;
      default:
        return <Info className="h-4 w-4 text-accent" />;
    }
  };

  const getBorderColor = () => {
    switch (toast.urgency_level) {
      case "critical":
        return "border-l-error";
      case "high":
        return "border-l-warning";
      case "medium":
        return "border-l-info";
      default:
        return "border-l-accent";
    }
  };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, x: 50, scale: 0.95 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={{ opacity: 0, x: 50, scale: 0.95 }}
      transition={{ duration: 0.2 }}
      className={cn(
        "w-80 bg-card border border-border border-l-4 shadow-xl",
        getBorderColor()
      )}
    >
      <div className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            {getIcon()}
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{toast.title}</p>
              {toast.message && (
                <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                  {toast.message}
                </p>
              )}
            </div>
          </div>
          <button
            onClick={onRemove}
            className="text-muted-foreground hover:text-foreground transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>
    </motion.div>
  );
}

