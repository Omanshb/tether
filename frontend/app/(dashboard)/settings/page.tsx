"use client";

import { useState, useEffect, useCallback } from "react";
import { motion } from "framer-motion";
import {
  User,
  Bell,
  Shield,
  Clock,
  Check,
} from "lucide-react";
import { Header } from "@/components/layout/header";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { api, DOCTOR_PROFILE_UPDATED_EVENT, type DoctorProfile } from "@/lib/api";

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

function applyProfileToState(
  data: DoctorProfile,
  setters: {
    setFirstName: (v: string) => void;
    setLastName: (v: string) => void;
    setEmail: (v: string) => void;
    setSpecialty: (v: string) => void;
    setDefaultCheckInFrequency: (v: string) => void;
    setDefaultCallTime: (v: string) => void;
    setMaxRetryAttempts: (v: string) => void;
    setNotificationCritical: (v: boolean) => void;
    setNotificationCallCompletion: (v: boolean) => void;
    setNotificationDailySummary: (v: boolean) => void;
  }
) {
  setters.setFirstName(data.first_name);
  setters.setLastName(data.last_name);
  setters.setEmail(data.email);
  setters.setSpecialty(data.specialty);
  setters.setDefaultCheckInFrequency(data.default_check_in_frequency);
  setters.setDefaultCallTime(data.default_call_time);
  setters.setMaxRetryAttempts(String(data.max_retry_attempts));
  setters.setNotificationCritical(data.notification_critical);
  setters.setNotificationCallCompletion(data.notification_call_completion);
  setters.setNotificationDailySummary(data.notification_daily_summary);
}

export default function SettingsPage() {
  const [saved, setSaved] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [defaultCheckInFrequency, setDefaultCheckInFrequency] = useState("weekly");
  const [defaultCallTime, setDefaultCallTime] = useState("morning");
  const [maxRetryAttempts, setMaxRetryAttempts] = useState("3");
  const [notificationCritical, setNotificationCritical] = useState(true);
  const [notificationCallCompletion, setNotificationCallCompletion] = useState(true);
  const [notificationDailySummary, setNotificationDailySummary] = useState(false);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setSaveError(null);
    const { data, error } = await api.doctors.getProfile();
    if (data) {
      applyProfileToState(data, {
        setFirstName,
        setLastName,
        setEmail,
        setSpecialty,
        setDefaultCheckInFrequency,
        setDefaultCallTime,
        setMaxRetryAttempts,
        setNotificationCritical,
        setNotificationCallCompletion,
        setNotificationDailySummary,
      });
    } else if (error) {
      setSaveError(error);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const handleSave = async () => {
    setSaveError(null);
    const maxR = parseInt(maxRetryAttempts, 10);
    const { data, error } = await api.doctors.updateProfile({
      first_name: firstName,
      last_name: lastName,
      email,
      specialty,
      default_check_in_frequency: defaultCheckInFrequency,
      default_call_time: defaultCallTime,
      max_retry_attempts: Number.isFinite(maxR) ? maxR : 3,
      notification_critical: notificationCritical,
      notification_call_completion: notificationCallCompletion,
      notification_daily_summary: notificationDailySummary,
    });
    if (error) {
      setSaveError(error);
      return;
    }
    if (data) {
      applyProfileToState(data, {
        setFirstName,
        setLastName,
        setEmail,
        setSpecialty,
        setDefaultCheckInFrequency,
        setDefaultCallTime,
        setMaxRetryAttempts,
        setNotificationCritical,
        setNotificationCallCompletion,
        setNotificationDailySummary,
      });
    }
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event(DOCTOR_PROFILE_UPDATED_EVENT));
    }
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  const envLabel =
    typeof process !== "undefined" && process.env.NODE_ENV === "production"
      ? "Production"
      : "Development";

  return (
    <>
      <Header title="Settings" subtitle="Configure your preferences" />

      <motion.div
        variants={container}
        initial="hidden"
        animate="show"
        className="p-6 space-y-6 max-w-4xl"
      >
        <motion.div variants={item}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <User className="h-4 w-4 text-accent" />
                Profile
              </CardTitle>
              <CardDescription>
                Stored in MongoDB and used across the dashboard and voice calls.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {loading ? (
                <p className="text-sm text-muted-foreground">Loading profile…</p>
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                        First Name
                      </label>
                      <Input
                        value={firstName}
                        onChange={(e) => setFirstName(e.target.value)}
                        className="mt-1"
                      />
                    </div>
                    <div>
                      <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                        Last Name
                      </label>
                      <Input
                        value={lastName}
                        onChange={(e) => setLastName(e.target.value)}
                        className="mt-1"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                      Email
                    </label>
                    <Input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="mt-1"
                    />
                  </div>
                  <div>
                    <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                      Specialty
                    </label>
                    <Input
                      value={specialty}
                      onChange={(e) => setSpecialty(e.target.value)}
                      className="mt-1"
                    />
                  </div>
                </>
              )}
              {saveError && <p className="text-sm text-error">{saveError}</p>}
            </CardContent>
          </Card>
        </motion.div>

        <motion.div variants={item}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-accent" />
                Notifications
              </CardTitle>
              <CardDescription>
                Preferences stored with your doctor profile (UI wiring; delivery
                channels depend on your deployment).
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between py-2">
                <div>
                  <p className="text-sm font-medium">Critical alerts</p>
                  <p className="text-2xs text-muted-foreground">
                    Urgent patient issues and escalations
                  </p>
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setNotificationCritical((v) => !v)}
                  className="cursor-pointer disabled:opacity-50"
                >
                  <Badge variant={notificationCritical ? "success" : "default"}>
                    {notificationCritical ? "Enabled" : "Disabled"}
                  </Badge>
                </button>
              </div>
              <div className="border-t border-border" />
              <div className="flex items-center justify-between py-2">
                <div>
                  <p className="text-sm font-medium">Call completions</p>
                  <p className="text-2xs text-muted-foreground">
                    When an AI check-in call finishes
                  </p>
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setNotificationCallCompletion((v) => !v)}
                  className="cursor-pointer disabled:opacity-50"
                >
                  <Badge
                    variant={notificationCallCompletion ? "success" : "default"}
                  >
                    {notificationCallCompletion ? "Enabled" : "Disabled"}
                  </Badge>
                </button>
              </div>
              <div className="border-t border-border" />
              <div className="flex items-center justify-between py-2">
                <div>
                  <p className="text-sm font-medium">Daily summary</p>
                  <p className="text-2xs text-muted-foreground">
                    Digest of check-ins (when implemented)
                  </p>
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => setNotificationDailySummary((v) => !v)}
                  className="cursor-pointer disabled:opacity-50"
                >
                  <Badge variant={notificationDailySummary ? "success" : "default"}>
                    {notificationDailySummary ? "Enabled" : "Disabled"}
                  </Badge>
                </button>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div variants={item}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-accent" />
                Call defaults
              </CardTitle>
              <CardDescription>
                Defaults for new patients and dashboard targets.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                    Default check-in frequency
                  </label>
                  <Select
                    value={defaultCheckInFrequency}
                    onValueChange={setDefaultCheckInFrequency}
                    disabled={loading}
                  >
                    <SelectTrigger className="mt-1">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="daily">Daily</SelectItem>
                      <SelectItem value="weekly">Weekly</SelectItem>
                      <SelectItem value="biweekly">Biweekly</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                    Default call time window
                  </label>
                  <Select
                    value={defaultCallTime}
                    onValueChange={setDefaultCallTime}
                    disabled={loading}
                  >
                    <SelectTrigger className="mt-1">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="morning">Morning (9–12)</SelectItem>
                      <SelectItem value="afternoon">Afternoon (12–5)</SelectItem>
                      <SelectItem value="evening">Evening (5–8)</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div>
                <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                  Max retry attempts (failed calls)
                </label>
                <Select
                  value={maxRetryAttempts}
                  onValueChange={setMaxRetryAttempts}
                  disabled={loading}
                >
                  <SelectTrigger className="mt-1 w-full max-w-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="1">1</SelectItem>
                    <SelectItem value="2">2</SelectItem>
                    <SelectItem value="3">3</SelectItem>
                    <SelectItem value="5">5</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div variants={item}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-accent" />
                System information
              </CardTitle>
              <CardDescription>Runtime and stack (read-only).</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <p className="text-2xs text-muted-foreground">App version</p>
                  <p className="font-mono">v0.1.0</p>
                </div>
                <div>
                  <p className="text-2xs text-muted-foreground">Environment</p>
                  <p className="font-mono">{envLabel}</p>
                </div>
                <div>
                  <p className="text-2xs text-muted-foreground">Backend</p>
                  <p className="font-mono">Python / FastAPI</p>
                </div>
                <div>
                  <p className="text-2xs text-muted-foreground">Database</p>
                  <p className="font-mono">MongoDB</p>
                </div>
              </div>

              <div className="border-t border-border pt-4">
                <p className="text-2xs text-muted-foreground mb-2">Medical disclaimer</p>
                <div className="p-3 bg-warning/10 border border-warning/20">
                  <p className="text-xs text-warning">
                    <strong>Medical disclaimer:</strong> Tether collects information
                    only. The assistant does not provide medical advice. Licensed
                    professionals make all clinical decisions.
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div variants={item} className="flex justify-end gap-3">
          {saved && (
            <motion.div
              initial={{ opacity: 0, x: 10 }}
              animate={{ opacity: 1, x: 0 }}
              className="flex items-center gap-2 text-success text-sm"
            >
              <Check className="h-4 w-4" />
              Settings saved
            </motion.div>
          )}
          <Button onClick={handleSave} disabled={loading}>
            Save changes
          </Button>
        </motion.div>
      </motion.div>
    </>
  );
}
