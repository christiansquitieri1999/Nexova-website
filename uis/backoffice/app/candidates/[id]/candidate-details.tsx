"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  STATUS_LABELS,
  STAGE_LABELS,
  type CandidateNote,
  type CandidateRecord,
  type CandidateStatus,
  type CandidateStage,
} from "@/types/records";
import {
  patchCandidate,
} from "@/lib/record-actions";
import { ErrorAlert } from "@/components/ui/error-alert";
import { buildHumanErrorMap } from "@/lib/human-error";

const NotesSection = dynamic(() => import("./notes-section"), {
  loading: () => (
    <section aria-labelledby="notes-heading" className="border-t border-zinc-200 pt-7">
      <div className="mb-5 flex items-baseline justify-between gap-4">
        <h2 id="notes-heading" className="text-xl font-semibold text-zinc-950">Notes</h2>
        <span className="text-sm text-zinc-500">…</span>
      </div>
      <div className="animate-pulse space-y-4">
        <div className="h-24 rounded-lg bg-zinc-100" />
        <div className="h-32 rounded-lg bg-zinc-100" />
      </div>
    </section>
  ),
});

type Props = {
  candidate: CandidateRecord;
  initialNotes: CandidateNote[];
  notesError: boolean;
};

const STATUS_OPTIONS: CandidateStatus[] = [
  "received",
  "in_progress",
  "selected",
  "discarded",
];
const STAGE_OPTIONS: CandidateStage[] = [
  "pending",
  "review",
  "personal_interview",
  "technical_interview",
  "offer_presented",
];

const toHumanError = buildHumanErrorMap({
  "Could not update this professional profile": "Something went wrong while updating the profile. Please try again.",
}, "Something unexpected happened. Please try again or contact support.");

function formatDate(value: unknown) {
  if (typeof value !== "string" || value.length === 0) return "Not provided";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString().slice(0, 10);
}

function ExternalValue({ value }: { value: unknown }) {
  if (typeof value !== "string" || value.trim() === "") {
    return <span className="text-zinc-400">Not provided</span>;
  }

  return (
    <a
      href={value}
      target="_blank"
      rel="noreferrer"
      className="break-all font-medium text-emerald-800 underline decoration-emerald-300 underline-offset-2 hover:text-emerald-950"
    >
      Open link
    </a>
  );
}

export default function CandidateDetails({
  candidate: initialCandidate,
  initialNotes,
  notesError,
}: Props) {
  const router = useRouter();
  const [candidate, setCandidate] = useState(initialCandidate);
  const [savingField, setSavingField] = useState<"status" | "stage" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function updateField(field: "status" | "stage", value: string) {
    setError("");
    setNotice("");
    setSavingField(field);
    try {
      const payload = field === "status"
        ? { status: value as CandidateStatus }
        : { stage: value as CandidateStage };
      await patchCandidate(candidate.id, payload);
      if (field === "status") {
        const statusValue = value as CandidateStatus;
        setCandidate((current) => ({ ...current, status: statusValue }));
        setNotice(`Status updated to ${STATUS_LABELS[statusValue]}.`);
      } else {
        const stageValue = value as CandidateStage;
        setCandidate((current) => ({ ...current, stage: stageValue }));
        setNotice(`Process stage updated to ${STAGE_LABELS[stageValue]}.`);
      }
      router.refresh();
    } catch (requestError) {
          const raw = requestError instanceof Error ? requestError.message : "";
          setError(raw ? toHumanError(raw) : "Could not update this professional profile. Please try again.");
    } finally {
      setSavingField(null);
    }
  }

  const status = candidate.status;
  const stage = candidate.stage;

  return (
    <div className="space-y-8">
      <section>
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-emerald-700">Nexova People &amp; Talent</p>
            <h1 className="text-3xl font-semibold text-zinc-950">
              {candidate.full_name}
            </h1>
          </div>
          <Link
            href={`/candidates/${encodeURIComponent(String(candidate.id))}/edit`}
            className="shrink-0 rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700/40"
          >
            Edit
          </Link>
        </div>

        {error && <ErrorAlert message={error} />}
        {notice && (
          <div role="status" className="mt-5 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
            {notice}
          </div>
        )}
        {savingField && (
          <p role="status" className="mt-3 text-sm text-zinc-600">
            Updating {savingField === "status" ? "status" : "process stage"}…
          </p>
        )}

        <dl className="mt-8 grid gap-px overflow-hidden rounded-lg border border-zinc-200 bg-zinc-200 sm:grid-cols-2">
          <DetailField label="Full name" value={candidate.full_name} />
          <DetailField label="Email" value={candidate.email} email />
          <DetailField label="Phone" value={candidate.phone} phone />
          <DetailField label="Position applied for" value={candidate.position} />
          <div className="min-w-0 bg-white px-5 py-4">
            <dt className="text-xs font-semibold uppercase text-zinc-500">LinkedIn</dt>
            <dd className="mt-2 text-sm"><ExternalValue value={candidate.linkedin_url} /></dd>
          </div>
          <div className="min-w-0 bg-white px-5 py-4">
            <dt className="text-xs font-semibold uppercase text-zinc-500">CV</dt>
            <dd className="mt-2 text-sm"><ExternalValue value={candidate.cv_url} /></dd>
          </div>
          <DetailField label="Years of experience" value={candidate.experience_years} />
          <div className="min-w-0 bg-white px-5 py-4">
            <dt className="text-xs font-semibold uppercase text-zinc-500">Status</dt>
            <dd className="mt-2">
              <select
                aria-label="Update professional status"
                value={status}
                disabled={savingField !== null}
                onChange={(event) => void updateField("status", event.target.value)}
                className="w-full max-w-xs rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20 disabled:opacity-60"
              >
                {STATUS_OPTIONS.map((option) => <option key={option} value={option}>{STATUS_LABELS[option]}</option>)}
              </select>
            </dd>
          </div>
          <div className="min-w-0 bg-white px-5 py-4">
            <dt className="text-xs font-semibold uppercase text-zinc-500">Current stage</dt>
            <dd className="mt-2">
              <select
                aria-label="Update professional process stage"
                value={stage}
                disabled={savingField !== null}
                onChange={(event) => void updateField("stage", event.target.value)}
                className="w-full max-w-xs rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20 disabled:opacity-60"
              >
                {STAGE_OPTIONS.map((option) => <option key={option} value={option}>{STAGE_LABELS[option]}</option>)}
              </select>
            </dd>
          </div>
          <DetailField label="Application date" value={formatDate(candidate.applied_at)} />
        </dl>
      </section>

      <NotesSection candidateId={String(candidate.id)} initialNotes={initialNotes} notesError={notesError} />
    </div>
  );
}

function DetailField({
  label,
  value,
  email = false,
  phone = false,
}: {
  label: string;
  value: unknown;
  email?: boolean;
  phone?: boolean;
}) {
  const text = value === null || value === undefined || value === "" ? "Not provided" : String(value);
  return (
    <div className="min-w-0 bg-white px-5 py-4">
      <dt className="text-xs font-semibold uppercase text-zinc-500">{label}</dt>
      <dd className="mt-2 break-words text-sm text-zinc-900">
        {email && text !== "Not provided" ? <a href={`mailto:${text}`} className="text-emerald-800 hover:underline">{text}</a>
          : phone && text !== "Not provided" ? <a href={`tel:${text}`} className="text-emerald-800 hover:underline">{text}</a>
            : text}
      </dd>
    </div>
  );
}