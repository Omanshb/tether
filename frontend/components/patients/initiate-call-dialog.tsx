"use client";

import { useState, useEffect, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Phone, PhoneCall, Loader2, CheckCircle, XCircle } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, type Patient } from "@/lib/api";
import { CALLS_REFRESH_EVENT } from "@/lib/websocket";

interface InitiateCallDialogProps {
  patient: Patient | null;
  onClose: () => void;
}

type CallState = "idle" | "calling" | "success" | "error";

export function InitiateCallDialog({
  patient,
  onClose,
}: InitiateCallDialogProps) {
  const [callState, setCallState] = useState<CallState>("idle");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [callInfo, setCallInfo] = useState<any>(null);
  const [vapiPhase, setVapiPhase] = useState<string | null>(null);
  const pollStopRef = useRef(false);

  useEffect(() => {
    if (callState !== "success" || !callInfo?.vapi_call_id) return;
    pollStopRef.current = false;
    const vapiId = callInfo.vapi_call_id as string;
    const patientId = patient?._id;

    const tick = async () => {
      if (pollStopRef.current) return;
      const { data } = await api.calls.getVapiStatus(vapiId);
      if (!data) return;
      setVapiPhase(data.status || "unknown");
      if (data.status === "ended" && patientId) {
        window.dispatchEvent(
          new CustomEvent(CALLS_REFRESH_EVENT, { detail: { patientId } })
        );
      }
    };

    void tick();
    const id = setInterval(tick, 3000);
    return () => {
      clearInterval(id);
      pollStopRef.current = true;
    };
  }, [callState, callInfo, patient?._id]);

  const handleInitiateCall = async () => {
    if (!patient) return;

    setCallState("calling");
    setError("");

    const { data, error: apiError } = await api.calls.initiate(
      patient._id,
      reason || undefined
    );

    if (apiError) {
      setCallState("error");
      setError(apiError);
      return;
    }

    setCallInfo(data);
    setCallState("success");
  };

  const handleClose = () => {
    pollStopRef.current = true;
    setCallState("idle");
    setReason("");
    setError("");
    setCallInfo(null);
    setVapiPhase(null);
    onClose();
  };

  if (!patient) return null;

  return (
    <Dialog open={!!patient} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Phone className="h-4 w-4 text-accent" />
            Initiate Call
          </DialogTitle>
          <DialogDescription>
            Call {patient.first_name} {patient.last_name} for a check-in.
            The assistant collects updates for the care team only — it does not
            book visits or give medical advice.
          </DialogDescription>
        </DialogHeader>

        <AnimatePresence mode="wait">
          {callState === "idle" && (
            <motion.div
              key="idle"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <div className="p-4 bg-muted border border-border">
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 flex items-center justify-center border border-border text-sm font-medium">
                    {patient.first_name[0]}
                    {patient.last_name[0]}
                  </div>
                  <div>
                    <p className="text-sm font-medium">
                      {patient.first_name} {patient.last_name}
                    </p>
                    <p className="text-2xs text-muted-foreground mono">
                      {patient.phone}
                    </p>
                  </div>
                </div>
              </div>

              <div>
                <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                  Call Reason (Optional)
                </label>
                <Input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g., Follow-up on medication"
                  className="mt-1"
                />
              </div>

              <div className="p-3 bg-warning/10 border border-warning/20 text-warning text-xs">
                <strong>Important:</strong> The AI assistant will only collect
                information from the patient. It will never provide medical
                advice or recommendations.
              </div>

              <div className="flex gap-3">
                <Button variant="outline" onClick={handleClose} className="flex-1">
                  Cancel
                </Button>
                <Button onClick={handleInitiateCall} className="flex-1">
                  <PhoneCall className="h-4 w-4 mr-2" />
                  Start Call
                </Button>
              </div>
            </motion.div>
          )}

          {callState === "calling" && (
            <motion.div
              key="calling"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="py-12 text-center"
            >
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                className="inline-block"
              >
                <Loader2 className="h-12 w-12 text-accent" />
              </motion.div>
              <p className="mt-4 text-sm font-medium">Initiating call...</p>
              <p className="text-2xs text-muted-foreground">
                Connecting to {patient.phone}
              </p>
            </motion.div>
          )}

          {callState === "success" && (
            <motion.div
              key="success"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="py-8 text-center"
            >
              <motion.div
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                transition={{ type: "spring", stiffness: 200 }}
              >
                <CheckCircle className="h-12 w-12 text-success mx-auto" />
              </motion.div>
              <p className="mt-4 text-sm font-medium">Call Initiated</p>
              <p className="text-2xs text-muted-foreground">
                The AI assistant is now speaking with {patient.first_name}
              </p>

              {callInfo?.webhooks_configured === false && (
                <div className="mt-3 p-3 bg-warning/10 border border-warning/25 text-left text-2xs text-warning">
                  <strong>Webhooks not configured.</strong> Set{" "}
                  <code className="mono">PUBLIC_BASE_URL</code> in the backend{" "}
                  <code className="mono">.env</code> to your public https URL (e.g. ngrok)
                  so Vapi can POST call events. Until then, we poll Vapi when this dialog is
                  open to finalize the transcript.
                </div>
              )}

              {vapiPhase && (
                <p className="mt-2 text-2xs text-muted-foreground">
                  Vapi status: <span className="mono">{vapiPhase}</span> (refreshed every 3s)
                </p>
              )}

              {callInfo && (
                <div className="mt-4 p-3 bg-muted border border-border text-left">
                  <p className="text-2xs text-muted-foreground uppercase tracking-wider">
                    Call ID
                  </p>
                  <p className="text-xs mono truncate">{callInfo.call_id}</p>
                </div>
              )}

              <Button onClick={handleClose} className="mt-6">
                Close
              </Button>
            </motion.div>
          )}

          {callState === "error" && (
            <motion.div
              key="error"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="py-8 text-center"
            >
              <XCircle className="h-12 w-12 text-error mx-auto" />
              <p className="mt-4 text-sm font-medium">Failed to Initiate Call</p>
              <p className="text-2xs text-muted-foreground">{error}</p>

              <div className="flex gap-3 mt-6">
                <Button variant="outline" onClick={handleClose} className="flex-1">
                  Close
                </Button>
                <Button
                  onClick={() => setCallState("idle")}
                  className="flex-1"
                >
                  Try Again
                </Button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </DialogContent>
    </Dialog>
  );
}

