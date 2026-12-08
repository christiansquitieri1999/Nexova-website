"use client";

import { useState, type FormEvent } from "react";
import {
  type CandidateNote,
} from "@/types/records";
import {
  createCandidateNote,
  deleteCandidateNote,
  getCandidateNotesFromApi,
} from "@/lib/record-actions";
import { ErrorAlert } from "@/components/ui/error-alert";
import { buildHumanErrorMap } from "@/lib/human-error";

type Props = {
  candidateId: string;
  initialNotes: CandidateNote[];
  notesError: boolean;
};

const toHumanError = buildHumanErrorMap({
  "Could not add note": "We could not save your note. Please try again.",
  "Could not delete note": "We could not delete the note. Please try again.",
}, "Something unexpected happened. Please try again or contact support.");

function formatDate(value: unknown) {
  if (typeof value !== "string" || value.length === 0) return "Not provided";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString().slice(0, 10);
}

export default function NotesSection({ candidateId, initialNotes, notesError }: Props) {
  const [notes, setNotes] = useState(initialNotes);
  const [noteText, setNoteText] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [deletingNoteId, setDeletingNoteId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [noteLoadFailed, setNoteLoadFailed] = useState(notesError);

  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = noteText.trim();
    if (!content || noteBusy) return;

    setError("");
    setNotice("");
    setNoteBusy(true);
    try {
      const note = await createCandidateNote(candidateId, content);
      if (note) {
        setNotes((current) => [note, ...current]);
      } else {
        setNotes(await getCandidateNotesFromApi(candidateId));
      }
      setNoteText("");
      setNoteLoadFailed(false);
      setNotice("Note added.");
    } catch (requestError) {
      const raw = requestError instanceof Error ? requestError.message : "";
      setError(raw ? toHumanError(raw) : "Could not add note. Please try again.");
    } finally {
      setNoteBusy(false);
    }
  }

  async function removeNote(note: CandidateNote) {
    if (!window.confirm("Delete this note? This action cannot be undone.")) return;

    setError("");
    setNotice("");
    setNoteBusy(true);
    setDeletingNoteId(String(note.id));
    try {
      await deleteCandidateNote(candidateId, String(note.id));
      setNotes((current) => current.filter((item) => item.id !== note.id));
      setNotice("Note deleted.");
    } catch (requestError) {
      const raw = requestError instanceof Error ? requestError.message : "";
      setError(raw ? toHumanError(raw) : "Could not delete note. Please try again.");
    } finally {
      setNoteBusy(false);
      setDeletingNoteId(null);
    }
  }

  return (
    <section aria-labelledby="notes-heading" className="border-t border-zinc-200 pt-7">
      <div className="mb-5 flex items-baseline justify-between gap-4">
        <h2 id="notes-heading" className="text-xl font-semibold text-zinc-950">Notes</h2>
        <span className="text-sm text-zinc-500">{notes.length} {notes.length === 1 ? "note" : "notes"}</span>
      </div>

      {error && <ErrorAlert message={error} />}
      {notice && (
        <div role="status" className="mb-5 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      {noteLoadFailed ? (
        <ErrorAlert
          message="We could not load the notes for this professional."
          onRetry={async () => {
            setNoteLoadFailed(false);
            try {
              const freshNotes = await getCandidateNotesFromApi(candidateId);
              setNotes(freshNotes);
            } catch {
              setNoteLoadFailed(true);
            }
          }}
          homeHref={`/candidates/${encodeURIComponent(candidateId)}`}
          homeLabel="Back to profile"
        />
      ) : notes.length === 0 ? (
        <p className="mb-5 rounded-lg border border-zinc-200 bg-white p-5 text-sm text-zinc-600">No notes yet.</p>
      ) : (
        <ul className="mb-6 divide-y divide-zinc-200 rounded-lg border border-zinc-200 bg-white">
          {notes.map((note) => (
            <li key={String(note.id)} className="flex items-start justify-between gap-4 p-5">
              <div className="min-w-0">
                <p className="whitespace-pre-wrap break-words text-sm text-zinc-800">{note.content}</p>
                <time className="mt-2 block text-xs text-zinc-500" dateTime={note.created_at}>{formatDate(note.created_at)}</time>
              </div>
              <button
                type="button"
                aria-label={deletingNoteId === String(note.id) ? "Deleting note" : "Delete note"}
                disabled={noteBusy}
                onClick={() => void removeNote(note)}
                className="shrink-0 rounded-md p-2 text-red-700 hover:bg-red-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-600/30 disabled:opacity-50"
              >
                {deletingNoteId === String(note.id) ? "Deleting…" : (
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-4" aria-hidden="true">
                    <path d="M3 6h18" /><path d="M8 6V4h8v2" /><path d="m19 6-1 14H6L5 6" /><path d="M10 11v5" /><path d="M14 11v5" />
                  </svg>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={addNote} className="space-y-3 rounded-lg border border-zinc-200 bg-white p-5">
        <label htmlFor="new-note" className="block text-sm font-medium text-zinc-800">Add a note</label>
        <textarea
          id="new-note"
          value={noteText}
          onChange={(event) => setNoteText(event.target.value)}
          rows={3}
          maxLength={4000}
          required
          className="w-full resize-y rounded-md border border-zinc-300 px-3 py-2 text-sm text-zinc-900 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/20"
        />
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={noteBusy || noteText.trim().length === 0}
            className="rounded-md bg-emerald-800 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {noteBusy && deletingNoteId === null ? "Saving…" : "Add note"}
          </button>
        </div>
      </form>
    </section>
  );
}