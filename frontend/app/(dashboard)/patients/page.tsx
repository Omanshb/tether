"use client";

import { useState, useEffect, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import {
  Search,
  Plus,
  Phone,
  ChevronRight,
  Activity,
  Clock,
} from "lucide-react";
import { Header } from "@/components/layout/header";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { api, type Patient } from "@/lib/api";
import {
  formatDate,
  formatRelativeTime,
  cn,
} from "@/lib/utils";
import { AddPatientDialog } from "@/components/patients/add-patient-dialog";
import { InitiateCallDialog } from "@/components/patients/initiate-call-dialog";

const container = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: { staggerChildren: 0.03 },
  },
};

const item = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0 },
};

export default function PatientsPage() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterRisk, setFilterRisk] = useState<string>("all");
  const [filterFrequency, setFilterFrequency] = useState<string>("all");
  const [showAddDialog, setShowAddDialog] = useState(false);
  const [selectedPatientForCall, setSelectedPatientForCall] = useState<Patient | null>(null);

  useEffect(() => {
    loadPatients();
  }, []);

  const loadPatients = async () => {
    setLoading(true);
    const { data } = await api.patients.list();
    if (data) setPatients(data);
    setLoading(false);
  };

  // Filter and search patients
  const filteredPatients = useMemo(() => {
    return patients.filter((patient) => {
      // Search filter
      const searchLower = searchQuery.toLowerCase();
      const matchesSearch =
        !searchQuery ||
        patient.first_name.toLowerCase().includes(searchLower) ||
        patient.last_name.toLowerCase().includes(searchLower) ||
        patient.phone.includes(searchQuery) ||
        patient.conditions.some((c) => c.toLowerCase().includes(searchLower));

      // Risk filter
      const riskScore = patient.risk_score || 0;
      const matchesRisk =
        filterRisk === "all" ||
        (filterRisk === "high" && riskScore >= 70) ||
        (filterRisk === "medium" && riskScore >= 40 && riskScore < 70) ||
        (filterRisk === "low" && riskScore < 40);

      // Frequency filter
      const matchesFrequency =
        filterFrequency === "all" ||
        patient.check_in_frequency === filterFrequency;

      return matchesSearch && matchesRisk && matchesFrequency;
    });
  }, [patients, searchQuery, filterRisk, filterFrequency]);

  const handlePatientAdded = () => {
    setShowAddDialog(false);
    loadPatients();
  };

  if (loading) {
    return (
      <>
        <Header title="Patients" subtitle="Manage your patient roster" />
        <div className="p-6 space-y-4">
          <Skeleton className="h-10 w-full max-w-md" />
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Skeleton key={i} className="h-40" />
            ))}
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <Header title="Patients" subtitle={`${patients.length} active patients`} />

      <div className="p-6 space-y-6">
        {/* Toolbar */}
        <div className="flex flex-col sm:flex-row gap-4 justify-between">
          <div className="flex flex-1 gap-3">
            <Input
              icon={<Search className="h-4 w-4" />}
              placeholder="Search by name, phone, or condition..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="max-w-md"
            />
            <Select value={filterRisk} onValueChange={setFilterRisk}>
              <SelectTrigger className="w-32">
                <SelectValue placeholder="Risk level" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All risks</SelectItem>
                <SelectItem value="high">High risk</SelectItem>
                <SelectItem value="medium">Medium</SelectItem>
                <SelectItem value="low">Low risk</SelectItem>
              </SelectContent>
            </Select>
            <Select value={filterFrequency} onValueChange={setFilterFrequency}>
              <SelectTrigger className="w-32">
                <SelectValue placeholder="Frequency" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                <SelectItem value="daily">Daily</SelectItem>
                <SelectItem value="weekly">Weekly</SelectItem>
                <SelectItem value="biweekly">Biweekly</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button onClick={() => setShowAddDialog(true)}>
            <Plus className="h-4 w-4 mr-2" />
            Add Patient
          </Button>
        </div>

        {/* Patients Grid */}
        {filteredPatients.length === 0 ? (
          <div className="text-center py-12">
            <p className="text-muted-foreground">No patients found</p>
            {searchQuery && (
              <Button
                variant="ghost"
                className="mt-2"
                onClick={() => setSearchQuery("")}
              >
                Clear search
              </Button>
            )}
          </div>
        ) : (
          <motion.div
            variants={container}
            initial="hidden"
            animate="show"
            className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
          >
            <AnimatePresence mode="popLayout">
              {filteredPatients.map((patient) => (
                <motion.div
                  key={patient._id}
                  variants={item}
                  layout
                  exit={{ opacity: 0, scale: 0.95 }}
                >
                  <PatientCard
                    patient={patient}
                    onCallClick={() => setSelectedPatientForCall(patient)}
                  />
                </motion.div>
              ))}
            </AnimatePresence>
          </motion.div>
        )}
      </div>

      {/* Dialogs */}
      <AddPatientDialog
        open={showAddDialog}
        onClose={() => setShowAddDialog(false)}
        onSuccess={handlePatientAdded}
      />

      <InitiateCallDialog
        patient={selectedPatientForCall}
        onClose={() => setSelectedPatientForCall(null)}
      />
    </>
  );
}

function PatientCard({
  patient,
  onCallClick,
}: {
  patient: Patient;
  onCallClick: () => void;
}) {
  const riskScore = patient.risk_score || 0;
  const riskColor =
    riskScore >= 70 ? "error" : riskScore >= 40 ? "warning" : "success";

  return (
    <Card className="card-hover group">
      <CardContent className="p-0">
        {/* Header */}
        <div className="p-4 border-b border-border">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div
                className={cn(
                  "h-10 w-10 flex items-center justify-center border text-sm font-medium",
                  riskColor === "error"
                    ? "border-error/30 text-error"
                    : riskColor === "warning"
                    ? "border-warning/30 text-warning"
                    : "border-border text-muted-foreground"
                )}
              >
                {patient.first_name[0]}
                {patient.last_name[0]}
              </div>
              <div>
                <Link href={`/patients/${patient._id}`}>
                  <h3 className="text-sm font-medium hover:text-accent transition-colors">
                    {patient.first_name} {patient.last_name}
                  </h3>
                </Link>
                <p className="text-2xs text-muted-foreground mono">
                  {patient.phone}
                </p>
              </div>
            </div>
            <div className="text-right">
              <p
                className={cn(
                  "text-lg font-light",
                  riskColor === "error"
                    ? "text-error"
                    : riskColor === "warning"
                    ? "text-warning"
                    : "text-success"
                )}
              >
                {riskScore}
              </p>
              <p className="text-2xs text-muted-foreground">risk</p>
            </div>
          </div>
        </div>

        {/* Body */}
        <div className="p-4 space-y-3">
          {/* Conditions */}
          {patient.conditions.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {patient.conditions.slice(0, 3).map((condition) => (
                <Badge key={condition} variant="default">
                  {condition}
                </Badge>
              ))}
              {patient.conditions.length > 3 && (
                <Badge variant="default">+{patient.conditions.length - 3}</Badge>
              )}
            </div>
          )}

          {/* Stats */}
          <div className="grid grid-cols-2 gap-3 text-2xs">
            <div className="flex items-center gap-2 text-muted-foreground">
              <Activity className="h-3 w-3" />
              <span>
                Pain: {patient.latest_pain_level || "N/A"}/10
              </span>
            </div>
            <div className="flex items-center gap-2 text-muted-foreground">
              <Clock className="h-3 w-3" />
              <span className="capitalize">{patient.check_in_frequency}</span>
            </div>
          </div>

          {/* Last call */}
          {patient.last_call_date && (
            <p className="text-2xs text-muted-foreground">
              Last call: {formatRelativeTime(patient.last_call_date)}
            </p>
          )}
        </div>

        {/* Actions */}
        <div className="flex border-t border-border">
          <button
            onClick={onCallClick}
            className="flex-1 flex items-center justify-center gap-2 py-3 text-xs text-muted-foreground hover:text-accent hover:bg-muted/30 transition-colors border-r border-border"
          >
            <Phone className="h-3 w-3" />
            Call Now
          </button>
          <Link
            href={`/patients/${patient._id}`}
            className="flex-1 flex items-center justify-center gap-2 py-3 text-xs text-muted-foreground hover:text-foreground hover:bg-muted/30 transition-colors"
          >
            View Profile
            <ChevronRight className="h-3 w-3" />
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
