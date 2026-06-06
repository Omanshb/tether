import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** US Eastern (EST/EDT). Matches backend APP_TIMEZONE default. */
export const APP_TIMEZONE = "America/New_York";

const localeOpts = { timeZone: APP_TIMEZONE } as const;

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Calendar date in US Eastern — for call times, schedules, notes. */
export function formatDate(date: string | Date): string {
  const d = new Date(date);
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    ...localeOpts,
  });
}

/** Date-only fields stored at UTC midnight (DOB, med start) — avoid TZ shifting the day. */
export function formatDateUTC(date: string | Date): string {
  const d = new Date(date);
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function formatTime(date: string | Date): string {
  const d = new Date(date);
  return d.toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    ...localeOpts,
  });
}

export function formatDateTime(date: string | Date): string {
  const d = new Date(date);
  return `${formatDate(d)} at ${formatTime(d)}`;
}

export function formatRelativeTime(date: string | Date): string {
  const now = new Date();
  const d = new Date(date);
  const diffMs = now.getTime() - d.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffMins < 1) return "just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return formatDate(d); // Eastern calendar day for the instant
}

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function getUrgencyColor(level: string): string {
  switch (level?.toLowerCase()) {
    case "critical":
      return "error";
    case "high":
      return "warning";
    case "medium":
      return "info";
    default:
      return "success";
  }
}

export function getStatusColor(status: string): string {
  switch (status?.toLowerCase()) {
    case "completed":
    case "complete":
      return "success";
    case "in_progress":
    case "in-progress":
    case "calling":
      return "info";
    case "failed":
    case "error":
      return "error";
    case "scheduled":
    case "pending":
      return "warning";
    default:
      return "muted-foreground";
  }
}

