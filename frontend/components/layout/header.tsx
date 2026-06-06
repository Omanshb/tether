"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Bell, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  api,
  DOCTOR_PROFILE_UPDATED_EVENT,
  type DoctorProfile,
  type Notification,
} from "@/lib/api";
import { formatRelativeTime, getUrgencyColor } from "@/lib/utils";
import { cn } from "@/lib/utils";

interface HeaderProps {
  title: string;
  subtitle?: string;
}

function applyDoctorProfile(
  p: DoctorProfile,
  setLabel: (s: string) => void,
  setSubtitle: (s: string) => void,
  setInitials: (s: string) => void
) {
  const line = `${p.first_name} ${p.last_name}`.trim() || "Doctor";
  setLabel(line);
  setSubtitle(p.specialty || "");
  const a = (p.first_name || "?").charAt(0);
  const b = (p.last_name || "?").charAt(0);
  setInitials(`${a}${b}`.toUpperCase());
}

export function Header({ title, subtitle }: HeaderProps) {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [showNotifications, setShowNotifications] = useState(false);
  const [doctorLabel, setDoctorLabel] = useState("");
  const [doctorSubtitle, setDoctorSubtitle] = useState("");
  const [doctorInitials, setDoctorInitials] = useState("");

  const loadDoctorProfile = async () => {
    const { data } = await api.doctors.getProfile();
    if (data) {
      applyDoctorProfile(data, setDoctorLabel, setDoctorSubtitle, setDoctorInitials);
    }
  };

  useEffect(() => {
    loadNotifications();
    const interval = setInterval(loadNotifications, 30000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    loadDoctorProfile();
    const onUpdate = () => {
      loadDoctorProfile();
    };
    window.addEventListener(DOCTOR_PROFILE_UPDATED_EVENT, onUpdate);
    return () => window.removeEventListener(DOCTOR_PROFILE_UPDATED_EVENT, onUpdate);
  }, []);

  const loadNotifications = async () => {
    const { data } = await api.notifications.list();
    if (data) {
      setNotifications(data.slice(0, 10));
      setUnreadCount(data.filter((n) => !n.read).length);
    }
  };

  const markAsRead = async (id: string) => {
    await api.notifications.markRead(id);
    loadNotifications();
  };

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-background/95 backdrop-blur px-6">
      {/* Title */}
      <div>
        <h1 className="text-sm font-medium">{title}</h1>
        {subtitle && (
          <p className="text-2xs text-muted-foreground">{subtitle}</p>
        )}
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3">
        {/* Notifications */}
        <div className="relative">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setShowNotifications(!showNotifications)}
            className="relative"
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <motion.span
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center bg-accent text-2xs font-medium text-accent-foreground"
              >
                {unreadCount}
              </motion.span>
            )}
          </Button>

          <AnimatePresence>
            {showNotifications && (
              <>
                {/* Backdrop */}
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="fixed inset-0 z-40"
                  onClick={() => setShowNotifications(false)}
                />

                {/* Panel */}
                <motion.div
                  initial={{ opacity: 0, y: -10, scale: 0.95 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -10, scale: 0.95 }}
                  transition={{ duration: 0.15 }}
                  className="absolute right-0 top-full z-50 mt-2 w-80 border border-border bg-card shadow-xl"
                >
                  <div className="flex items-center justify-between border-b border-border p-3">
                    <span className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                      Notifications
                    </span>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        api.notifications.markAllRead();
                        loadNotifications();
                      }}
                    >
                      Mark all read
                    </Button>
                  </div>

                  <div className="max-h-96 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <div className="p-6 text-center text-sm text-muted-foreground">
                        No notifications
                      </div>
                    ) : (
                      notifications.map((notification) => (
                        <div
                          key={notification._id}
                          className={cn(
                            "border-b border-border p-3 transition-colors hover:bg-muted/50",
                            !notification.read && "bg-muted/30"
                          )}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2">
                                <Badge
                                  variant={
                                    getUrgencyColor(notification.urgency_level) as any
                                  }
                                >
                                  {notification.urgency_level}
                                </Badge>
                                {!notification.read && (
                                  <div className="h-1.5 w-1.5 rounded-full bg-accent" />
                                )}
                              </div>
                              <p className="mt-1 text-sm font-medium truncate">
                                {notification.title}
                              </p>
                              <p className="mt-0.5 text-xs text-muted-foreground line-clamp-2">
                                {notification.message}
                              </p>
                              <p className="mt-1 text-2xs text-muted-foreground">
                                {formatRelativeTime(notification.created_at)}
                              </p>
                            </div>
                            {!notification.read && (
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                onClick={() => markAsRead(notification._id)}
                              >
                                <Check className="h-3 w-3" />
                              </Button>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </motion.div>
              </>
            )}
          </AnimatePresence>
        </div>

        {/* User */}
        <div className="flex items-center gap-2 border-l border-border pl-3">
          <div className="h-7 w-7 bg-muted flex items-center justify-center text-xs font-medium">
            {doctorInitials || "—"}
          </div>
          <div className="hidden sm:block">
            <p className="text-xs font-medium">
              {doctorLabel || "Loading…"}
            </p>
            <p className="text-2xs text-muted-foreground">
              {doctorSubtitle || "—"}
            </p>
          </div>
        </div>
      </div>
    </header>
  );
}

