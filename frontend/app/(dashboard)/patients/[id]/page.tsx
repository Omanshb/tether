"use client";

import { useState, useEffect, useCallback, type FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Phone,
  Calendar,
  Activity,
  Pill,
  AlertTriangle,
  FileText,
  Clock,
  Trash2,
  Plus,
  Mail,
  Globe,
} from "lucide-react";
import Link from "next/link";
import { Header } from "@/components/layout/header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";
import { fromZonedTime } from "date-fns-tz";
import { api, type Patient, type Call, type Schedule } from "@/lib/api";
import {
  APP_TIMEZONE,
  formatDate,
  formatDateUTC,
  formatDateTime,
  formatRelativeTime,
  formatDuration,
  getUrgencyColor,
  cn,
} from "@/lib/utils";
import { InitiateCallDialog } from "@/components/patients/initiate-call-dialog";
import { useCallsRefresh, usePendingCallsPoll, CALLS_REFRESH_EVENT } from "@/lib/websocket";

const container = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: { staggerChildren: 0.05 },
  },
};

const item = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0 },
};

export default function PatientDetailPage() {
  const params = useParams();
  const router = useRouter();
  const patientId = params.id as string;

  const [patient, setPatient] = useState<Patient | null>(null);
  const [calls, setCalls] = useState<Call[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCallDialog, setShowCallDialog] = useState(false);
  const [newNote, setNewNote] = useState("");
  const [addingNote, setAddingNote] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [upcomingSchedules, setUpcomingSchedules] = useState<Schedule[]>([]);
  const [scheduleAt, setScheduleAt] = useState("");
  const [scheduleReason, setScheduleReason] = useState("");
  const [scheduleBusy, setScheduleBusy] = useState(false);
  const [scheduleMsg, setScheduleMsg] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    setLoading(true);
    const [patientRes, callsRes, schedRes] = await Promise.all([
      api.patients.get(patientId),
      api.calls.list(patientId),
      api.schedules.list({ patientId }),
    ]);

    if (patientRes.data) setPatient(patientRes.data);
    if (callsRes.data) setCalls(callsRes.data);
    if (schedRes.data) {
      const terminal = new Set([
        "COMPLETE",
        "ESCALATED",
        "FAILED_CALL",
        "CANCELLED",
      ]);
      setUpcomingSchedules(
        schedRes.data
          .filter((s) => !terminal.has((s.status || "").toUpperCase()))
          .sort(
            (a, b) =>
              new Date(a.scheduled_for).getTime() -
              new Date(b.scheduled_for).getTime()
          )
      );
    } else {
      setUpcomingSchedules([]);
    }
    setLoading(false);
  }, [patientId]);

  const refreshInPlace = useCallback(async () => {
    const [patientRes, callsRes, schedRes] = await Promise.all([
      api.patients.get(patientId),
      api.calls.list(patientId),
      api.schedules.list({ patientId }),
    ]);
    if (patientRes.data) setPatient(patientRes.data);
    if (callsRes.data) setCalls(callsRes.data);
    if (schedRes.data) {
      const terminal = new Set([
        "COMPLETE",
        "ESCALATED",
        "FAILED_CALL",
        "CANCELLED",
      ]);
      setUpcomingSchedules(
        schedRes.data
          .filter((s) => !terminal.has((s.status || "").toUpperCase()))
          .sort(
            (a, b) =>
              new Date(a.scheduled_for).getTime() -
              new Date(b.scheduled_for).getTime()
          )
      );
    }
  }, [patientId]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  useCallsRefresh(refreshInPlace, patientId);
  usePendingCallsPoll(calls, refreshInPlace);

  const handleAddNote = async () => {
    const text = newNote.trim();
    if (!text) return;
    setAddingNote(true);
    setNoteError(null);
    const { error } = await api.patients.addNote(patientId, text);
    setAddingNote(false);
    if (error) {
      setNoteError(error);
      return;
    }
    setNewNote("");
    await refreshInPlace();
  };

  const handleDelete = async () => {
    if (!confirm("Are you sure you want to delete this patient?")) return;
    await api.patients.delete(patientId);
    router.push("/patients");
  };

  const handleScheduleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setScheduleMsg(null);
    if (!scheduleAt) {
      setScheduleMsg("Pick a date and time.");
      return;
    }
    const when = fromZonedTime(scheduleAt, APP_TIMEZONE);
    if (Number.isNaN(when.getTime()) || when.getTime() <= Date.now()) {
      setScheduleMsg("Choose a time in the future.");
      return;
    }
    setScheduleBusy(true);
    const { error, data } = await api.schedules.create({
      patient_id: patientId,
      scheduled_for: when.toISOString(),
      reason: scheduleReason.trim() || undefined,
    });
    setScheduleBusy(false);
    if (error) {
      setScheduleMsg(error);
      return;
    }
    if (data?.mock) {
      setScheduleMsg(
        "Demo: schedule request was accepted, but nothing was saved and no automated call will run."
      );
      return;
    }
    setScheduleReason("");
    setScheduleMsg("Scheduled. It will appear on the dashboard.");
    void refreshInPlace();
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent(CALLS_REFRESH_EVENT, { detail: { patientId } })
      );
    }
  };

  if (loading) {
    return (
      <>
        <Header title="Patient Details" />
        <div className="p-6 space-y-6">
          <Skeleton className="h-48" />
          <div className="grid grid-cols-3 gap-4">
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
          </div>
        </div>
      </>
    );
  }

  if (!patient) {
    return (
      <>
        <Header title="Patient Not Found" />
        <div className="p-6 text-center">
          <p className="text-muted-foreground">
            The requested patient could not be found.
          </p>
          <Link href="/patients">
            <Button variant="outline" className="mt-4">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back to Patients
            </Button>
          </Link>
        </div>
      </>
    );
  }

  const riskScore = patient.risk_score || 0;
  const riskColor =
    riskScore >= 70 ? "error" : riskScore >= 40 ? "warning" : "success";
  const completedCalls = calls.filter((c) => c.status === "completed").length;

  return (
    <>
      <Header
        title={`${patient.first_name} ${patient.last_name}`}
        subtitle="Patient Profile"
      />

      <motion.div
        variants={container}
        initial="hidden"
        animate="show"
        className="p-6 space-y-6"
      >
        {/* Back Button & Actions */}
        <motion.div
          variants={item}
          className="flex items-center justify-between"
        >
          <Link href="/patients">
            <Button variant="ghost" size="sm">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back to Patients
            </Button>
          </Link>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={handleDelete}>
              <Trash2 className="h-4 w-4 mr-2" />
              Delete
            </Button>
            <Button onClick={() => setShowCallDialog(true)}>
              <Phone className="h-4 w-4 mr-2" />
              Call Now
            </Button>
          </div>
        </motion.div>

        {/* Patient Header Card */}
        <motion.div variants={item}>
          <Card>
            <CardContent className="p-6">
              <div className="flex items-start gap-6">
                {/* Avatar */}
                <div
                  className={cn(
                    "h-20 w-20 flex items-center justify-center border-2 text-2xl font-light",
                    riskColor === "error"
                      ? "border-error/50 text-error"
                      : riskColor === "warning"
                      ? "border-warning/50 text-warning"
                      : "border-border text-muted-foreground"
                  )}
                >
                  {patient.first_name[0]}
                  {patient.last_name[0]}
                </div>

                {/* Info */}
                <div className="flex-1">
                  <div className="flex items-start justify-between">
                    <div>
                      <h2 className="text-xl font-light">
                        {patient.first_name} {patient.last_name}
                      </h2>
                      <div className="mt-2 flex flex-wrap gap-4 text-sm text-muted-foreground">
                        <span className="flex items-center gap-1">
                          <Phone className="h-3 w-3" />
                          {patient.phone}
                        </span>
                        {patient.email && (
                          <span className="flex items-center gap-1">
                            <Mail className="h-3 w-3" />
                            {patient.email}
                          </span>
                        )}
                        <span className="flex items-center gap-1">
                          <Globe className="h-3 w-3" />
                          {patient.language.toUpperCase()}
                        </span>
                        <span className="flex items-center gap-1">
                          <Calendar className="h-3 w-3" />
                          {formatDateUTC(patient.date_of_birth)}
                        </span>
                      </div>
                    </div>

                    {/* Risk Score */}
                    <div className="text-right">
                      <p
                        className={cn(
                          "text-4xl font-light",
                          riskColor === "error"
                            ? "text-error"
                            : riskColor === "warning"
                            ? "text-warning"
                            : "text-success"
                        )}
                      >
                        {riskScore}
                      </p>
                      <p className="text-2xs text-muted-foreground uppercase tracking-wider">
                        Risk Score
                      </p>
                    </div>
                  </div>

                  {/* Conditions */}
                  {patient.conditions.length > 0 && (
                    <div className="mt-4 flex flex-wrap gap-2">
                      {patient.conditions.map((condition) => (
                        <Badge key={condition} variant="default">
                          {condition}
                        </Badge>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        {/* Stats Cards */}
        <motion.div variants={item} className="grid grid-cols-4 gap-4">
          <StatCard
            icon={Activity}
            label="Latest Pain"
            value={patient.latest_pain_level ? `${patient.latest_pain_level}/10` : "N/A"}
            color={
              (patient.latest_pain_level || 0) >= 7
                ? "error"
                : (patient.latest_pain_level || 0) >= 4
                ? "warning"
                : "success"
            }
          />
          <StatCard
            icon={FileText}
            label="Sentiment"
            value={patient.latest_sentiment || "N/A"}
            color={
              patient.latest_sentiment === "distressed"
                ? "error"
                : patient.latest_sentiment === "concerned"
                ? "warning"
                : "success"
            }
          />
          <StatCard
            icon={Phone}
            label="Total Calls"
            value={completedCalls.toString()}
          />
          <StatCard
            icon={Clock}
            label="Check-in"
            value={patient.check_in_frequency}
            subtext={`${patient.preferred_call_time}`}
          />
        </motion.div>

        {/* Schedule check-in */}
        <motion.div variants={item}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Calendar className="h-4 w-4 text-accent" />
                Schedule check-in
              </CardTitle>
              <p className="text-sm text-muted-foreground">
                Enter date and time in <strong>US Eastern</strong> (same zone as the
                dashboard). By default the server runs scheduling in{" "}
                <strong>demo mode</strong>: you get a success response but no workflow
                is saved and no automated call is booked (set{" "}
                <code className="text-xs">MOCK_SCHEDULE_CREATE=false</code> in the API
                .env to persist real calendar slots).
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleScheduleSubmit} className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-1">
                  <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                    Date & time (US Eastern)
                  </label>
                  <Input
                    type="datetime-local"
                    value={scheduleAt}
                    onChange={(e) => setScheduleAt(e.target.value)}
                    className="mt-1"
                    required
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                    Reason (optional)
                  </label>
                  <textarea
                    value={scheduleReason}
                    onChange={(e) => setScheduleReason(e.target.value)}
                    rows={2}
                    placeholder="e.g. Post-discharge follow-up"
                    className="mt-1 flex w-full bg-muted border border-border px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:border-muted-foreground"
                  />
                </div>
                <div className="sm:col-span-2 flex items-center gap-3">
                  <Button type="submit" disabled={scheduleBusy}>
                    {scheduleBusy ? "Saving…" : "Add to calendar"}
                  </Button>
                  {scheduleMsg && (
                    <span className="text-xs text-muted-foreground">{scheduleMsg}</span>
                  )}
                </div>
              </form>

              {upcomingSchedules.length > 0 && (
                <div className="border-t border-border pt-4">
                  <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground mb-2">
                    Upcoming for this patient
                  </p>
                  <ul className="space-y-2 text-sm">
                    {upcomingSchedules.map((s) => (
                      <li
                        key={s._id}
                        className="flex flex-wrap items-baseline justify-between gap-2 border border-border p-2"
                      >
                        <span className="font-medium">
                          {formatDateTime(s.scheduled_for)}
                        </span>
                        <span className="text-2xs text-muted-foreground">
                          {s.status.replace(/_/g, " ")}
                          {s.reason ? ` · ${s.reason}` : ""}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>
        </motion.div>

        {/* Tabs */}
        <motion.div variants={item}>
          <Tabs defaultValue="calls">
            <TabsList className="w-full justify-start">
              <TabsTrigger value="calls">Call History</TabsTrigger>
              <TabsTrigger value="medications">Medications</TabsTrigger>
              <TabsTrigger value="notes">Notes</TabsTrigger>
            </TabsList>

            {/* Call History Tab */}
            <TabsContent value="calls">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Phone className="h-4 w-4 text-accent" />
                    Call History
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-0">
                  {calls.length === 0 ? (
                    <div className="p-6 text-center text-muted-foreground">
                      No calls recorded yet
                    </div>
                  ) : (
                    <div className="divide-y divide-border">
                      {calls.map((call) => (
                        <CallHistoryRow key={call._id} call={call} />
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Medications Tab */}
            <TabsContent value="medications">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Pill className="h-4 w-4 text-accent" />
                    Current Medications
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-0">
                  {patient.medications.length === 0 ? (
                    <div className="p-6 text-center text-muted-foreground">
                      No medications listed
                    </div>
                  ) : (
                    <div className="divide-y divide-border">
                      {patient.medications.map((med, index) => (
                        <div
                          key={index}
                          className="flex items-center justify-between p-4"
                        >
                          <div>
                            <p className="text-sm font-medium">{med.name}</p>
                            <p className="text-2xs text-muted-foreground">
                              {med.dosage} • {med.frequency}
                            </p>
                          </div>
                          <p className="text-2xs text-muted-foreground">
                            Since {formatDateUTC(med.start_date)}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Notes Tab */}
            <TabsContent value="notes">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-accent" />
                    Doctor's Notes
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                      New note
                    </label>
                    <textarea
                      value={newNote}
                      onChange={(e) => {
                        setNewNote(e.target.value);
                        setNoteError(null);
                      }}
                      placeholder="Clinical observations, care plan updates, or anything the care team should know…"
                      rows={4}
                      className="flex w-full resize-y bg-muted border border-border px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:border-muted-foreground"
                    />
                    <div className="flex flex-wrap items-center gap-3">
                      <Button
                        type="button"
                        onClick={() => void handleAddNote()}
                        loading={addingNote}
                        disabled={!newNote.trim()}
                      >
                        <Plus className="h-4 w-4 mr-1" />
                        Save note
                      </Button>
                      {noteError && (
                        <span className="text-xs text-error">{noteError}</span>
                      )}
                    </div>
                  </div>

                  {/* Notes List */}
                  {patient.notes.length === 0 ? (
                    <div className="text-center py-6 text-muted-foreground">
                      No notes yet
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {patient.notes
                        .slice()
                        .reverse()
                        .map((note, index) => (
                          <div
                            key={`${note.created_at}-${index}`}
                            className="p-4 bg-muted border border-border"
                          >
                            <p className="text-sm">{note.content}</p>
                            <p className="mt-2 text-2xs text-muted-foreground">
                              {formatDateTime(note.created_at)}
                            </p>
                          </div>
                        ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </motion.div>
      </motion.div>

      {/* Call Dialog */}
      <InitiateCallDialog
        patient={showCallDialog ? patient : null}
        onClose={() => setShowCallDialog(false)}
      />
    </>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  color,
  subtext,
}: {
  icon: any;
  label: string;
  value: string;
  color?: string;
  subtext?: string;
}) {
  return (
    <Card className="card-hover">
      <CardContent className="p-4">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              {label}
            </p>
            <p
              className={cn(
                "mt-2 text-xl font-light capitalize",
                color === "error"
                  ? "text-error"
                  : color === "warning"
                  ? "text-warning"
                  : color === "success"
                  ? "text-success"
                  : ""
              )}
            >
              {value}
            </p>
            {subtext && (
              <p className="text-2xs text-muted-foreground capitalize">
                {subtext}
              </p>
            )}
          </div>
          <Icon className="h-4 w-4 text-muted-foreground" />
        </div>
      </CardContent>
    </Card>
  );
}

function CallHistoryRow({ call }: { call: Call }) {
  const [expanded, setExpanded] = useState(false);
  const urgencyColor = getUrgencyColor(call.urgency_level || "low");

  return (
    <div className="border-b border-border last:border-0">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full p-4 text-left hover:bg-muted/30 transition-colors"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div
              className={cn(
                "status-dot",
                call.status === "completed"
                  ? "status-dot-success"
                  : call.status === "failed"
                  ? "status-dot-error"
                  : "status-dot-info"
              )}
            />
            <div>
              <p className="text-sm font-medium">
                {formatDateTime(call.created_at)}
              </p>
              <p className="text-2xs text-muted-foreground">
                {call.duration ? formatDuration(call.duration) : "—"} •{" "}
                {call.status}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {call.urgency_score && (
              <Badge variant={urgencyColor as any}>
                Score: {call.urgency_score}
              </Badge>
            )}
            {call.escalated && (
              <Badge variant="error">
                <AlertTriangle className="h-3 w-3 mr-1" />
                Escalated
              </Badge>
            )}
          </div>
        </div>
      </button>

      {/* Expanded Content */}
      {expanded && call.summary && (
        <motion.div
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          className="px-4 pb-4"
        >
          <div className="p-4 bg-muted border border-border space-y-4">
            {/* Summary */}
            <div>
              <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground mb-1">
                Summary
              </p>
              <p className="text-sm">{call.summary}</p>
            </div>

            {/* Extracted Data */}
            {call.extracted_data && (
              <div className="grid grid-cols-2 gap-4">
                {call.extracted_data.pain_level && (
                  <div>
                    <p className="text-2xs text-muted-foreground">Pain Level</p>
                    <p className="text-sm font-medium">
                      {call.extracted_data.pain_level}/10
                    </p>
                  </div>
                )}
                {call.extracted_data.sentiment && (
                  <div>
                    <p className="text-2xs text-muted-foreground">Sentiment</p>
                    <p className="text-sm font-medium capitalize">
                      {call.extracted_data.sentiment}
                    </p>
                  </div>
                )}
                {call.extracted_data.medication_adherence && (
                  <div>
                    <p className="text-2xs text-muted-foreground">
                      Medication Adherence
                    </p>
                    <p className="text-sm font-medium capitalize">
                      {call.extracted_data.medication_adherence.replace(/_/g, " ")}
                    </p>
                  </div>
                )}
              </div>
            )}

            {/* Key Quotes */}
            {call.extracted_data?.key_quotes &&
              call.extracted_data.key_quotes.length > 0 && (
                <div>
                  <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground mb-2">
                    Key Quotes
                  </p>
                  <div className="space-y-2">
                    {call.extracted_data.key_quotes.map((quote, i) => (
                      <p
                        key={i}
                        className="text-sm italic text-muted-foreground border-l-2 border-accent pl-3"
                      >
                        "{quote}"
                      </p>
                    ))}
                  </div>
                </div>
              )}

            {/* Transcript Toggle */}
            {call.transcript && (
              <details className="group">
                <summary className="text-2xs font-medium uppercase tracking-wider text-muted-foreground cursor-pointer hover:text-foreground">
                  View Full Transcript
                </summary>
                <pre className="mt-2 p-3 bg-background border border-border text-xs whitespace-pre-wrap max-h-64 overflow-y-auto">
                  {call.transcript}
                </pre>
              </details>
            )}
          </div>
        </motion.div>
      )}
    </div>
  );
}
