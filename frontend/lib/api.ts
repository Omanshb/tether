/**
 * API client for the Tether dashboard (FastAPI backend).
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ApiResponse<T> {
  data?: T;
  error?: string;
}

async function fetchApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<ApiResponse<T>> {
  try {
    const normalizedEndpoint = endpoint.includes("?")
      ? endpoint.replace("?", "/?")
      : endpoint.endsWith("/")
        ? endpoint
        : `${endpoint}/`;

    const response = await fetch(`${API_URL}${normalizedEndpoint}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return { error: errorData.detail || `HTTP error: ${response.status}` };
    }

    const data = await response.json();
    return { data };
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Network error" };
  }
}

export interface Patient {
  _id: string;
  doctor_id: string;
  first_name: string;
  last_name: string;
  phone: string;
  email?: string;
  date_of_birth: string;
  language: string;
  conditions: string[];
  medications: Medication[];
  allergies: string[];
  check_in_frequency: string;
  preferred_call_time: string;
  latest_pain_level?: number;
  latest_sentiment?: string;
  risk_score?: number;
  last_call_date?: string;
  next_scheduled_call?: string;
  notes: PatientNote[];
  created_at: string;
  updated_at: string;
}

export interface Medication {
  name: string;
  dosage: string;
  frequency: string;
  start_date: string;
}

export interface PatientNote {
  content: string;
  created_at: string;
  call_id?: string;
}

export interface PatientCreate {
  first_name: string;
  last_name: string;
  phone: string;
  email?: string;
  date_of_birth: string;
  language?: string;
  conditions?: string[];
  medications?: Medication[];
  allergies?: string[];
  check_in_frequency?: string;
  preferred_call_time?: string;
}

export interface Call {
  _id: string;
  patient_id: string;
  doctor_id: string;
  workflow_id: string;
  vapi_call_id?: string;
  status: string;
  direction: string;
  start_time?: string;
  end_time?: string;
  duration?: number;
  transcript?: string;
  summary?: string;
  extracted_data?: ExtractedCallData;
  urgency_score?: number;
  urgency_level?: string;
  escalated: boolean;
  escalation_reason?: string;
  created_at: string;
}

export interface ExtractedCallData {
  pain_level?: number;
  sentiment?: string;
  medication_adherence?: string;
  side_effects: string[];
  new_symptoms: string[];
  patient_questions: string[];
  appointment_requested: boolean;
  key_quotes: string[];
}

export interface Notification {
  _id: string;
  doctor_id: string;
  patient_id: string;
  call_id?: string;
  type: string;
  urgency_level: string;
  title: string;
  message: string;
  read: boolean;
  resolved: boolean;
  resolved_at?: string;
  created_at: string;
}

export interface Schedule {
  _id: string;
  workflow_id?: string;
  patient_id: string;
  patient_name: string;
  scheduled_for: string;
  status: string;
  reason?: string;
  planning_type?: string;
  attempt_number?: number;
  created_at?: string;
}

export interface ScheduleWeekStats {
  week_starts_at: string;
  week_ends_at: string;
  calendar_booked: number;
  completed_calls: number;
}

export interface CallInitiateResponse {
  status: string;
  call_id: string;
  workflow_id: string;
  vapi_call_id?: string;
  patient_name: string;
  /** False if PUBLIC_BASE_URL is unset — Vapi cannot POST webhooks to your API. */
  webhooks_configured?: boolean;
}

export interface CallVapiStatusResponse {
  vapi_call_id: string;
  status?: string;
  duration?: number;
  ended_reason?: string;
  mongo_status?: string | null;
  webhooks_configured?: boolean;
}

export interface DoctorProfile {
  _id: string;
  first_name: string;
  last_name: string;
  email: string;
  specialty: string;
  default_check_in_frequency: string;
  default_call_time: string;
  max_retry_attempts: number;
  weekly_call_target: number;
  notification_critical: boolean;
  notification_call_completion: boolean;
  notification_daily_summary: boolean;
}

export type DoctorProfileUpdatePayload = Partial<
  Pick<
    DoctorProfile,
    | "first_name"
    | "last_name"
    | "email"
    | "specialty"
    | "default_check_in_frequency"
    | "default_call_time"
    | "max_retry_attempts"
    | "weekly_call_target"
    | "notification_critical"
    | "notification_call_completion"
    | "notification_daily_summary"
  >
>;

export const DOCTOR_PROFILE_UPDATED_EVENT = "tether-doctor-profile-updated";

export const api = {
  patients: {
    list: async (search?: string): Promise<ApiResponse<Patient[]>> => {
      const params = search ? `?search=${encodeURIComponent(search)}` : "";
      return fetchApi<Patient[]>(`/api/patients${params}`);
    },

    get: async (id: string): Promise<ApiResponse<Patient>> => {
      return fetchApi<Patient>(`/api/patients/${id}`);
    },

    create: async (data: PatientCreate): Promise<ApiResponse<Patient>> => {
      return fetchApi<Patient>("/api/patients", {
        method: "POST",
        body: JSON.stringify(data),
      });
    },

    delete: async (id: string): Promise<ApiResponse<{ status: string }>> => {
      return fetchApi<{ status: string }>(`/api/patients/${id}`, {
        method: "DELETE",
      });
    },

    addNote: async (
      id: string,
      content: string
    ): Promise<ApiResponse<{ status: string }>> => {
      return fetchApi<{ status: string }>(`/api/patients/${id}/notes`, {
        method: "POST",
        body: JSON.stringify({ content }),
      });
    },
  },

  calls: {
    list: async (patientId?: string): Promise<ApiResponse<Call[]>> => {
      const params = patientId ? `?patient_id=${patientId}` : "";
      return fetchApi<Call[]>(`/api/calls${params}`);
    },

    initiate: async (
      patientId: string,
      reason?: string
    ): Promise<ApiResponse<CallInitiateResponse>> => {
      return fetchApi<CallInitiateResponse>("/api/calls/initiate", {
        method: "POST",
        body: JSON.stringify({ patient_id: patientId, reason }),
      });
    },

    /** Poll while a call is active; triggers server-side reconcile when Vapi=ended but webhooks missed. */
    getVapiStatus: async (
      vapiCallId: string
    ): Promise<ApiResponse<CallVapiStatusResponse>> => {
      return fetchApi<CallVapiStatusResponse>(
        `/api/calls/status/${encodeURIComponent(vapiCallId)}`
      );
    },
  },

  schedules: {
    list: async (opts?: {
      status?: string;
      patientId?: string;
    }): Promise<ApiResponse<Schedule[]>> => {
      const q = new URLSearchParams();
      if (opts?.status) q.set("status", opts.status);
      if (opts?.patientId) q.set("patient_id", opts.patientId);
      const qs = q.toString();
      return fetchApi<Schedule[]>(`/api/schedules${qs ? `?${qs}` : ""}`);
    },

    getToday: async (): Promise<ApiResponse<Schedule[]>> => {
      return fetchApi<Schedule[]>("/api/schedules/today");
    },

    getWeekStats: async (): Promise<ApiResponse<ScheduleWeekStats>> => {
      return fetchApi<ScheduleWeekStats>("/api/schedules/week-stats");
    },

    create: async (body: {
      patient_id: string;
      scheduled_for: string;
      reason?: string;
    }): Promise<
      ApiResponse<{
        workflow_id: string;
        patient_id: string;
        scheduled_for: string;
        status: string;
        mock?: boolean;
      }>
    > => {
      return fetchApi<{
        workflow_id: string;
        patient_id: string;
        scheduled_for: string;
        status: string;
        mock?: boolean;
      }>("/api/schedules", {
        method: "POST",
        body: JSON.stringify(body),
      });
    },
  },

  notifications: {
    list: async (unreadOnly = false): Promise<ApiResponse<Notification[]>> => {
      const params = unreadOnly ? "?unread_only=true" : "";
      return fetchApi<Notification[]>(`/api/notifications${params}`);
    },

    markRead: async (id: string): Promise<ApiResponse<Notification>> => {
      return fetchApi<Notification>(`/api/notifications/${id}?read=true`, {
        method: "PATCH",
      });
    },

    markAllRead: async (): Promise<ApiResponse<{ marked_read: number }>> => {
      return fetchApi<{ marked_read: number }>(
        "/api/notifications/mark-all-read",
        { method: "POST" }
      );
    },
  },

  doctors: {
    getProfile: async (): Promise<ApiResponse<DoctorProfile>> => {
      return fetchApi<DoctorProfile>("/api/doctors/profile");
    },

    updateProfile: async (
      data: DoctorProfileUpdatePayload
    ): Promise<ApiResponse<DoctorProfile>> => {
      return fetchApi<DoctorProfile>("/api/doctors/profile", {
        method: "PATCH",
        body: JSON.stringify(data),
      });
    },
  },
};
