"use client";

import { useState, useEffect, useCallback, useMemo } from "react";
import { motion } from "framer-motion";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import {
  Users,
  Phone,
  AlertTriangle,
  CheckCircle,
  Clock,
  Activity,
  PhoneCall,
  Calendar,
  ListChecks,
} from "lucide-react";
import { Header } from "@/components/layout/header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  api,
  type Patient,
  type Call,
  type Schedule,
  type Notification,
  type ScheduleWeekStats,
} from "@/lib/api";
import {
  formatRelativeTime,
  formatTime,
  formatDateTime,
  getUrgencyColor,
  getStatusColor,
  cn,
} from "@/lib/utils";
import { useCallsRefresh, usePendingCallsPoll } from "@/lib/websocket";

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

const PENDING = new Set([
  "SCHEDULED",
  "CALLING",
  "IN_PROGRESS",
  "TRANSCRIBING",
  "ANALYZING",
  "RETRY_SCHEDULED",
]);
const DONE = new Set(["COMPLETE", "ESCALATED"]);

function isPendingStatus(status: string) {
  return PENDING.has((status || "").toUpperCase());
}
function isDoneStatus(status: string) {
  return DONE.has((status || "").toUpperCase());
}

export default function DashboardPage() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [calls, setCalls] = useState<Call[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [weekStats, setWeekStats] = useState<ScheduleWeekStats | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async (opts?: { silent?: boolean }) => {
    const silent = opts?.silent;
    if (!silent) setLoading(true);
    const [patientsRes, callsRes, schedulesRes, notificationsRes, weekRes] =
      await Promise.all([
        api.patients.list(),
        api.calls.list(),
        api.schedules.getToday(),
        api.notifications.list(true),
        api.schedules.getWeekStats(),
      ]);

    if (patientsRes.data) setPatients(patientsRes.data);
    if (callsRes.data) setCalls(callsRes.data);
    if (schedulesRes.data) setSchedules(schedulesRes.data);
    if (notificationsRes.data) setNotifications(notificationsRes.data);
    if (weekRes.data) setWeekStats(weekRes.data);
    if (!silent) setLoading(false);
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const silentRefresh = useCallback(
    () => loadData({ silent: true }),
    [loadData]
  );
  useCallsRefresh(silentRefresh);
  usePendingCallsPoll(calls, silentRefresh);

  const totalPatients = patients.length;

  const pendingToday = useMemo(
    () => schedules.filter((s) => isPendingStatus(s.status)),
    [schedules]
  );
  const doneToday = useMemo(
    () => schedules.filter((s) => isDoneStatus(s.status)),
    [schedules]
  );
  const otherToday = useMemo(
    () =>
      schedules.filter(
        (s) => !isPendingStatus(s.status) && !isDoneStatus(s.status)
      ),
    [schedules]
  );

  const byScheduledTime = (a: Schedule, b: Schedule) =>
    new Date(a.scheduled_for).getTime() - new Date(b.scheduled_for).getTime();

  const pendingTodaySorted = useMemo(
    () => [...pendingToday].sort(byScheduledTime),
    [pendingToday]
  );
  const doneTodaySorted = useMemo(
    () => [...doneToday].sort(byScheduledTime),
    [doneToday]
  );
  const otherTodaySorted = useMemo(
    () => [...otherToday].sort(byScheduledTime),
    [otherToday]
  );

  const urgentAlerts = notifications.filter(
    (n) => n.urgency_level === "high" || n.urgency_level === "critical"
  ).length;

  const booked = weekStats?.calendar_booked ?? 0;
  const completedWeek = weekStats?.completed_calls ?? 0;
  const weekProgressPct =
    booked > 0
      ? Math.min(100, Math.round((completedWeek / booked) * 100))
      : completedWeek > 0
        ? 100
        : 0;

  const recentCalls = useMemo(() => calls.slice(0, 20), [calls]);

  const highRiskPatients = useMemo(
    () =>
      patients
        .filter((p) => (p.risk_score || 0) > 50)
        .sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0))
        .slice(0, 5),
    [patients]
  );

  if (loading) {
    return (
      <>
        <Header title="Dashboard" subtitle="Check-ins, schedule, and alerts" />
        <div className="p-6 space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-28" />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Skeleton className="h-96 lg:col-span-2" />
            <Skeleton className="h-96" />
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <Header title="Dashboard" subtitle="Check-ins, schedule, and alerts" />

      <motion.div
        variants={container}
        initial="hidden"
        animate="show"
        className="p-6 space-y-6"
      >
        <motion.div variants={item} className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard
            title="Patients"
            value={totalPatients}
            icon={Users}
            trend="Total patients in your practice"
          />
          <MetricCard
            title="Today"
            value={`${pendingToday.length} pending`}
            icon={ListChecks}
            trend={
              doneToday.length
                ? `${doneToday.length} completed on calendar`
                : "No completed slots yet today"
            }
            accentColor="accent"
          />
          <MetricCard
            title="Urgent alerts"
            value={urgentAlerts}
            icon={AlertTriangle}
            trend="Unread high / critical"
            accentColor={urgentAlerts > 0 ? "error" : "success"}
          />
          <MetricCard
            title="This week"
            value={
              booked > 0
                ? `${completedWeek} / ${booked}`
                : `${completedWeek} done`
            }
            icon={Activity}
            trend={
              booked > 0
                ? "Completed check-ins vs calendar bookings (Sun–Sat)"
                : "No calendar bookings this week — number is on-demand + auto completed calls"
            }
            progress={weekProgressPct}
          />
        </motion.div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <motion.div variants={item} className="lg:col-span-2 space-y-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Calendar className="h-4 w-4 text-accent" />
                  Today&apos;s check-ins
                </CardTitle>
                <p className="text-2xs text-muted-foreground">
                  Workflows scheduled for today&apos;s calendar day in US Eastern
                  (EST/EDT). Use the tabs to switch between pending, completed, and
                  other statuses — lists scroll inside the card.
                </p>
              </CardHeader>
              <CardContent className="p-0">
                {schedules.length === 0 ? (
                  <div className="p-8 text-center text-sm text-muted-foreground">
                    Nothing on the calendar for today. Schedule from a patient&apos;s
                    profile to add check-ins.
                  </div>
                ) : (
                  <Tabs
                    defaultValue={
                      pendingToday.length > 0 ? "pending" : "completed"
                    }
                    className="w-full"
                  >
                    <TabsList className="h-auto w-full flex-wrap justify-start gap-1 rounded-none border-0 border-b border-border bg-transparent px-3 py-2">
                      <TabsTrigger value="pending" className="text-2xs sm:text-xs">
                        Pending ({pendingToday.length})
                      </TabsTrigger>
                      <TabsTrigger value="completed" className="text-2xs sm:text-xs">
                        Completed ({doneToday.length})
                      </TabsTrigger>
                      {otherToday.length > 0 && (
                        <TabsTrigger value="other" className="text-2xs sm:text-xs">
                          Other ({otherToday.length})
                        </TabsTrigger>
                      )}
                    </TabsList>
                    <TabsContent value="pending" className="mt-0 focus-visible:outline-none">
                      {pendingTodaySorted.length === 0 ? (
                        <div className="p-6 text-center text-sm text-muted-foreground">
                          No pending check-ins for today.
                        </div>
                      ) : (
                        <div className="max-h-[min(22rem,45vh)] divide-y divide-border overflow-y-auto">
                          {pendingTodaySorted.map((schedule) => (
                            <ScheduleRow key={schedule._id} schedule={schedule} />
                          ))}
                        </div>
                      )}
                    </TabsContent>
                    <TabsContent value="completed" className="mt-0 focus-visible:outline-none">
                      {doneTodaySorted.length === 0 ? (
                        <div className="p-6 text-center text-sm text-muted-foreground">
                          No completed check-ins for today yet.
                        </div>
                      ) : (
                        <div className="max-h-[min(22rem,45vh)] divide-y divide-border overflow-y-auto">
                          {doneTodaySorted.map((schedule) => (
                            <ScheduleRow key={schedule._id} schedule={schedule} />
                          ))}
                        </div>
                      )}
                    </TabsContent>
                    {otherToday.length > 0 && (
                      <TabsContent value="other" className="mt-0 focus-visible:outline-none">
                        <div className="max-h-[min(22rem,45vh)] divide-y divide-border overflow-y-auto">
                          {otherTodaySorted.map((schedule) => (
                            <ScheduleRow key={schedule._id} schedule={schedule} />
                          ))}
                        </div>
                      </TabsContent>
                    )}
                  </Tabs>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <PhoneCall className="h-4 w-4 text-info" />
                  Recent calls
                </CardTitle>
                <p className="text-2xs text-muted-foreground">
                  Latest activity across all patients (incl. Call Now).
                </p>
              </CardHeader>
              <CardContent className="p-0 max-h-[480px] overflow-y-auto">
                {recentCalls.length === 0 ? (
                  <div className="p-8 text-center text-sm text-muted-foreground">
                    No calls yet
                  </div>
                ) : (
                  <div className="divide-y divide-border">
                    {recentCalls.map((call) => (
                      <CallRow key={call._id} call={call} patients={patients} />
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </motion.div>

          <motion.div variants={item} className="space-y-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <AlertTriangle className="h-4 w-4 text-warning" />
                  Alerts
                </CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                {notifications.length === 0 ? (
                  <div className="p-6 text-center text-sm text-muted-foreground">
                    No unread alerts
                  </div>
                ) : (
                  <div className="divide-y divide-border max-h-[320px] overflow-y-auto">
                    {notifications.slice(0, 8).map((notification) => (
                      <AlertRow key={notification._id} notification={notification} />
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Activity className="h-4 w-4 text-error" />
                  Higher risk
                </CardTitle>
                <p className="text-2xs text-muted-foreground">
                  Risk score over 50 — review in Patients.
                </p>
              </CardHeader>
              <CardContent className="p-0">
                {highRiskPatients.length === 0 ? (
                  <div className="p-6 text-center text-sm text-muted-foreground">
                    None right now
                  </div>
                ) : (
                  <div className="divide-y divide-border">
                    {highRiskPatients.map((patient) => (
                      <PatientRiskRow key={patient._id} patient={patient} />
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="border-dashed">
              <CardContent className="p-4 text-sm text-muted-foreground">
                <Clock className="h-4 w-4 mb-2 text-muted-foreground" />
                <p>
                  To <strong>schedule</strong> a future check-in, open a{" "}
                  <Link href="/patients" className="text-accent underline-offset-2 hover:underline">
                    patient
                  </Link>{" "}
                  and use <strong>Schedule check-in</strong>.
                </p>
              </CardContent>
            </Card>
          </motion.div>
        </div>
      </motion.div>
    </>
  );
}

function MetricCard({
  title,
  value,
  icon: Icon,
  trend,
  accentColor,
  progress,
}: {
  title: string;
  value: string | number;
  icon: LucideIcon;
  trend?: string;
  accentColor?: string;
  progress?: number;
}) {
  return (
    <Card className="card-hover">
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              {title}
            </p>
            <p className="mt-2 text-2xl font-light tracking-tight truncate">{value}</p>
            {trend && (
              <p
                className={cn(
                  "mt-1 text-2xs",
                  accentColor === "error"
                    ? "text-error"
                    : accentColor === "accent"
                      ? "text-accent"
                      : "text-muted-foreground"
                )}
              >
                {trend}
              </p>
            )}
            {progress !== undefined && (
              <div className="mt-3">
                <Progress value={progress} className="h-1" />
              </div>
            )}
          </div>
          <div
            className={cn(
              "flex h-8 w-8 shrink-0 items-center justify-center border",
              accentColor === "error"
                ? "border-error/30"
                : accentColor === "accent"
                  ? "border-accent/30"
                  : "border-border"
            )}
          >
            <Icon
              className={cn(
                "h-4 w-4",
                accentColor === "error"
                  ? "text-error"
                  : accentColor === "accent"
                    ? "text-accent"
                    : "text-muted-foreground"
              )}
            />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function ScheduleRow({ schedule }: { schedule: Schedule }) {
  const statusColor = getStatusColor(schedule.status);
  const active = isPendingStatus(schedule.status);
  const done = isDoneStatus(schedule.status);

  return (
    <Link href={`/patients/${schedule.patient_id}`}>
      <div
        className={cn(
          "flex flex-col gap-1 p-4 transition-colors hover:bg-muted/30 sm:flex-row sm:items-center sm:justify-between",
          active && "bg-info/5"
        )}
      >
        <div className="flex items-center gap-4 min-w-0">
          <div className="text-center min-w-[72px] shrink-0">
            <p className="text-sm font-medium">{formatTime(schedule.scheduled_for)}</p>
            <p className="text-2xs text-muted-foreground truncate">
              {formatDateTime(schedule.scheduled_for).split(",")[0]}
            </p>
          </div>
          <div className="h-8 border-l border-border hidden sm:block" />
          <div className="min-w-0">
            <p className="text-sm font-medium truncate">{schedule.patient_name}</p>
            <p className="text-2xs text-muted-foreground truncate">
              {schedule.reason || "Check-in"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0 pl-[88px] sm:pl-0">
          <Badge variant={statusColor as never}>{schedule.status.replace(/_/g, " ")}</Badge>
          {done && <CheckCircle className="h-4 w-4 text-success" />}
          {active && (
            <span className="flex items-center gap-1 text-2xs text-info">
              <span className="status-dot status-dot-info animate-pulse" />
              Active
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}

function AlertRow({ notification }: { notification: Notification }) {
  const urgencyColor = getUrgencyColor(notification.urgency_level);

  return (
    <Link href={`/patients/${notification.patient_id}`}>
      <div className="p-4 transition-colors hover:bg-muted/30">
        <div className="flex items-start gap-3">
          <div
            className={cn(
              "mt-0.5 status-dot",
              urgencyColor === "error"
                ? "status-dot-error"
                : urgencyColor === "warning"
                  ? "status-dot-warning"
                  : "status-dot-info"
            )}
          />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{notification.title}</p>
            <p className="mt-0.5 text-2xs text-muted-foreground line-clamp-2">
              {notification.message}
            </p>
            <p className="mt-1 text-2xs text-muted-foreground">
              {formatRelativeTime(notification.created_at)}
            </p>
          </div>
        </div>
      </div>
    </Link>
  );
}

function CallRow({ call, patients }: { call: Call; patients: Patient[] }) {
  const patient = patients.find((p) => p._id === call.patient_id);
  const patientName = patient
    ? `${patient.first_name} ${patient.last_name}`
    : "Unknown patient";

  return (
    <Link href={`/patients/${call.patient_id}`}>
      <div className="flex items-center justify-between p-4 transition-colors hover:bg-muted/30 gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div
            className={cn(
              "status-dot shrink-0",
              call.status === "completed"
                ? "status-dot-success"
                : call.status === "failed"
                  ? "status-dot-error"
                  : "status-dot-info"
            )}
          />
          <div className="min-w-0">
            <p className="text-sm font-medium truncate">{patientName}</p>
            <p className="text-2xs text-muted-foreground truncate">
              {(call.summary || "Check-in").slice(0, 72)}
              {(call.summary?.length || 0) > 72 ? "…" : ""}
            </p>
          </div>
        </div>
        <div className="text-right shrink-0">
          <p className="text-xs text-muted-foreground whitespace-nowrap">
            {formatRelativeTime(call.created_at)}
          </p>
          {call.urgency_score != null && (
            <Badge
              variant={getUrgencyColor(call.urgency_level || "low") as never}
              className="mt-1"
            >
              {call.urgency_score}
            </Badge>
          )}
        </div>
      </div>
    </Link>
  );
}

function PatientRiskRow({ patient }: { patient: Patient }) {
  const riskColor = (patient.risk_score || 0) >= 70 ? "error" : "warning";

  return (
    <Link href={`/patients/${patient._id}`}>
      <div className="flex items-center justify-between p-4 transition-colors hover:bg-muted/30">
        <div className="flex items-center gap-3 min-w-0">
          <div
            className={cn(
              "h-8 w-8 flex shrink-0 items-center justify-center border text-xs font-medium",
              riskColor === "error" ? "border-error/30 text-error" : "border-warning/30 text-warning"
            )}
          >
            {patient.first_name[0]}
            {patient.last_name[0]}
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium truncate">
              {patient.first_name} {patient.last_name}
            </p>
            <p className="text-2xs text-muted-foreground">
              Pain {patient.latest_pain_level ?? "—"}/10
            </p>
          </div>
        </div>
        <div className="text-right shrink-0">
          <p
            className={cn(
              "text-lg font-light",
              riskColor === "error" ? "text-error" : "text-warning"
            )}
          >
            {patient.risk_score || 0}
          </p>
          <p className="text-2xs text-muted-foreground">risk</p>
        </div>
      </div>
    </Link>
  );
}
