"use client";

import { useState, useEffect } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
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
import { Plus, X } from "lucide-react";
import { api, type DoctorProfile, type PatientCreate, type Medication } from "@/lib/api";
import { cn } from "@/lib/utils";

function emptyPatientForm(
  checkInFrequency: string,
  preferredCallTime: string
): PatientCreate {
  return {
    first_name: "",
    last_name: "",
    phone: "",
    email: "",
    date_of_birth: "",
    language: "en",
    conditions: [],
    allergies: [],
    medications: [],
    check_in_frequency: checkInFrequency,
    preferred_call_time: preferredCallTime,
  };
}

function emptyMedRow(): Medication {
  return {
    name: "",
    dosage: "",
    frequency: "",
    start_date: new Date().toISOString().slice(0, 10),
  };
}

interface AddPatientDialogProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export function AddPatientDialog({
  open,
  onClose,
  onSuccess,
}: AddPatientDialogProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [formData, setFormData] = useState<PatientCreate>(
    emptyPatientForm("weekly", "morning")
  );
  const [conditionDraft, setConditionDraft] = useState("");
  const [allergyDraft, setAllergyDraft] = useState("");

  useEffect(() => {
    if (!open) return;
    (async () => {
      const res = await api.doctors.getProfile();
      const profile = res.data as DoctorProfile | undefined;
      const freq = profile?.default_check_in_frequency ?? "weekly";
      const time = profile?.default_call_time ?? "morning";
      setFormData(emptyPatientForm(freq, time));
      setConditionDraft("");
      setAllergyDraft("");
      setError("");
    })();
  }, [open]);

  const addCondition = () => {
    const v = conditionDraft.trim();
    if (!v) return;
    setFormData((fd) => {
      const cur = fd.conditions || [];
      if (cur.some((c) => c.toLowerCase() === v.toLowerCase())) return fd;
      return { ...fd, conditions: [...cur, v] };
    });
    setConditionDraft("");
  };

  const removeCondition = (idx: number) => {
    setFormData((fd) => ({
      ...fd,
      conditions: (fd.conditions || []).filter((_, i) => i !== idx),
    }));
  };

  const addAllergy = () => {
    const v = allergyDraft.trim();
    if (!v) return;
    setFormData((fd) => {
      const cur = fd.allergies || [];
      if (cur.some((a) => a.toLowerCase() === v.toLowerCase())) return fd;
      return { ...fd, allergies: [...cur, v] };
    });
    setAllergyDraft("");
  };

  const removeAllergy = (idx: number) => {
    setFormData((fd) => ({
      ...fd,
      allergies: (fd.allergies || []).filter((_, i) => i !== idx),
    }));
  };

  const addMedRow = () => {
    setFormData((fd) => ({
      ...fd,
      medications: [...(fd.medications || []), emptyMedRow()],
    }));
  };

  const updateMed = (index: number, patch: Partial<Medication>) => {
    setFormData((fd) => {
      const meds = [...(fd.medications || [])];
      meds[index] = { ...meds[index], ...patch };
      return { ...fd, medications: meds };
    });
  };

  const removeMedRow = (index: number) => {
    setFormData((fd) => ({
      ...fd,
      medications: (fd.medications || []).filter((_, i) => i !== index),
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    const meds = (formData.medications || [])
      .filter((m) => m.name.trim())
      .map((m) => ({
        name: m.name.trim(),
        dosage: (m.dosage || "").trim() || "—",
        frequency: (m.frequency || "").trim() || "as directed",
        start_date: m.start_date || new Date().toISOString().slice(0, 10),
      }));

    const payload: PatientCreate = {
      ...formData,
      conditions: formData.conditions || [],
      allergies: formData.allergies || [],
      medications: meds,
    };

    const { error: apiError } = await api.patients.create(payload);

    if (apiError) {
      setError(apiError);
      setLoading(false);
      return;
    }

    setLoading(false);
    const profRes = await api.doctors.getProfile();
    const profile = profRes.data as DoctorProfile | undefined;
    const freq = profile?.default_check_in_frequency ?? "weekly";
    const time = profile?.default_call_time ?? "morning";
    setFormData(emptyPatientForm(freq, time));
    setConditionDraft("");
    setAllergyDraft("");
    onSuccess();
  };

  const medications = formData.medications || [];

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Add New Patient</DialogTitle>
          <DialogDescription>
            Demographics, conditions, allergies, and medications are stored on the
            chart and passed into check-in calls — callers are not asked to list their
            medications from scratch.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                First Name
              </label>
              <Input
                value={formData.first_name}
                onChange={(e) =>
                  setFormData({ ...formData, first_name: e.target.value })
                }
                required
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                Last Name
              </label>
              <Input
                value={formData.last_name}
                onChange={(e) =>
                  setFormData({ ...formData, last_name: e.target.value })
                }
                required
                className="mt-1"
              />
            </div>
          </div>

          <div>
            <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              Phone Number
            </label>
            <Input
              type="tel"
              value={formData.phone}
              onChange={(e) =>
                setFormData({ ...formData, phone: e.target.value })
              }
              placeholder="+1 (555) 123-4567"
              required
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              Email (Optional)
            </label>
            <Input
              type="email"
              value={formData.email}
              onChange={(e) =>
                setFormData({ ...formData, email: e.target.value })
              }
              className="mt-1"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                Date of Birth
              </label>
              <Input
                type="date"
                value={formData.date_of_birth}
                onChange={(e) =>
                  setFormData({ ...formData, date_of_birth: e.target.value })
                }
                required
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                Language
              </label>
              <Select
                value={formData.language || "en"}
                onValueChange={(value) =>
                  setFormData({ ...formData, language: value })
                }
              >
                <SelectTrigger className="mt-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="en">English</SelectItem>
                  <SelectItem value="es">Spanish</SelectItem>
                  <SelectItem value="zh">Chinese</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                Check-in Frequency
              </label>
              <Select
                value={formData.check_in_frequency}
                onValueChange={(value) =>
                  setFormData({ ...formData, check_in_frequency: value })
                }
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
                Preferred Time
              </label>
              <Select
                value={formData.preferred_call_time}
                onValueChange={(value) =>
                  setFormData({ ...formData, preferred_call_time: value })
                }
              >
                <SelectTrigger className="mt-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="morning">Morning</SelectItem>
                  <SelectItem value="afternoon">Afternoon</SelectItem>
                  <SelectItem value="evening">Evening</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="border border-border p-3 space-y-2">
            <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              Conditions
            </p>
            <div className="flex gap-2">
              <Input
                value={conditionDraft}
                onChange={(e) => setConditionDraft(e.target.value)}
                placeholder="e.g. Type 2 diabetes"
                className="flex-1"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCondition();
                  }
                }}
              />
              <Button type="button" variant="outline" size="sm" onClick={addCondition}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
            {(formData.conditions || []).length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {(formData.conditions || []).map((c, i) => (
                  <Badge
                    key={`${c}-${i}`}
                    variant="default"
                    className="gap-1 pr-1 font-normal normal-case"
                  >
                    {c}
                    <button
                      type="button"
                      className="rounded p-0.5 hover:bg-muted-foreground/20"
                      onClick={() => removeCondition(i)}
                      aria-label={`Remove ${c}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
          </div>

          <div className="border border-border p-3 space-y-2">
            <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              Allergies
            </p>
            <div className="flex gap-2">
              <Input
                value={allergyDraft}
                onChange={(e) => setAllergyDraft(e.target.value)}
                placeholder="e.g. Penicillin"
                className="flex-1"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addAllergy();
                  }
                }}
              />
              <Button type="button" variant="outline" size="sm" onClick={addAllergy}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
            {(formData.allergies || []).length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {(formData.allergies || []).map((a, i) => (
                  <Badge
                    key={`${a}-${i}`}
                    variant="info"
                    className="gap-1 pr-1 font-normal normal-case"
                  >
                    {a}
                    <button
                      type="button"
                      className="rounded p-0.5 hover:bg-muted-foreground/20"
                      onClick={() => removeAllergy(i)}
                      aria-label={`Remove ${a}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
          </div>

          <div className="border border-border p-3 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
                Medications
              </p>
              <Button type="button" variant="outline" size="sm" onClick={addMedRow}>
                <Plus className="h-4 w-4 mr-1" />
                Add row
              </Button>
            </div>
            {medications.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No rows yet. Add at least one medication if the patient is on any —
                this drives the check-in script.
              </p>
            ) : (
              <div className="space-y-3">
                {medications.map((med, index) => (
                  <div
                    key={index}
                    className={cn(
                      "grid gap-2 sm:grid-cols-12 sm:items-end border-b border-border pb-3 last:border-0 last:pb-0"
                    )}
                  >
                    <div className="sm:col-span-4">
                      <label className="text-2xs text-muted-foreground">Name</label>
                      <Input
                        value={med.name}
                        onChange={(e) =>
                          updateMed(index, { name: e.target.value })
                        }
                        placeholder="Drug name"
                        className="mt-0.5"
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <label className="text-2xs text-muted-foreground">Dosage</label>
                      <Input
                        value={med.dosage}
                        onChange={(e) =>
                          updateMed(index, { dosage: e.target.value })
                        }
                        placeholder="e.g. 10mg"
                        className="mt-0.5"
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <label className="text-2xs text-muted-foreground">Frequency</label>
                      <Input
                        value={med.frequency}
                        onChange={(e) =>
                          updateMed(index, { frequency: e.target.value })
                        }
                        placeholder="e.g. daily"
                        className="mt-0.5"
                      />
                    </div>
                    <div className="sm:col-span-1">
                      <label className="text-2xs text-muted-foreground">Start</label>
                      <Input
                        type="date"
                        value={med.start_date?.slice(0, 10) || ""}
                        onChange={(e) =>
                          updateMed(index, { start_date: e.target.value })
                        }
                        className="mt-0.5"
                      />
                    </div>
                    <div className="sm:col-span-1 flex sm:justify-end pb-1">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="text-muted-foreground"
                        onClick={() => removeMedRow(index)}
                        aria-label="Remove medication row"
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {error && <p className="text-sm text-error">{error}</p>}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={loading}>
              Add Patient
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
