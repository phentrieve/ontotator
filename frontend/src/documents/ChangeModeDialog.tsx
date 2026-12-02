/**
 * "Change mode…" for a text whose annotation mode is fixed by work: the lead may still switch between
 * "from proposals" and "from scratch", but only after a warning that names whose submitted work is discarded
 * and whose assignment is removed. Nothing is deleted: the work is marked discarded and "Restore…" brings it back
 * while no new annotation work has started.
 */
import { useEffect, useId, useState, type RefObject } from "react";
import { api, ApiError, type DocumentRowView, type ModeChangePreview, type ModeChangeView, type PersonRefView } from "../api/client";
import { errorMessage } from "../admin/errors";
import { plural } from "../app/labels";
import { Button, ConfirmDialog, Dialog, InlineMessage, Textarea } from "../ui";
import { SEEN_HINT, seenPeople } from "./bulkModeModel";
import { MODE_WORDS, shortName } from "./stageLabels";

export type ModeName = "proposals" | "scratch";


/** One line per person: what the change does to their work, submitted work first. */
export interface AffectedPerson {
  name: string;
  submissions: number;
  /** Their live assignment is removed (unsubmitted drafts are kept, not counted). */
  removed: boolean;
  consolidation: boolean;
}

function personKey(person: PersonRefView): string {
  return person.pseudonym;
}

/** Group the preview by person: submitted work (discarded) first, then removed unsubmitted assignments. */
export function affectedPeople(preview: Pick<ModeChangePreview, "submissions" | "assignments">): AffectedPerson[] {
  const people = new Map<string, AffectedPerson>();
  const entry = (person: PersonRefView): AffectedPerson => {
    const key = personKey(person);
    let found = people.get(key);
    if (!found) {
      found = { name: shortName(person), submissions: 0, removed: false, consolidation: false };
      people.set(key, found);
    }
    return found;
  };
  for (const item of preview.submissions) {
    const person = entry(item.author);
    person.submissions += 1;
    if (item.mode === "review") person.consolidation = true;
  }
  for (const item of preview.assignments) {
    const person = entry(item.person);
    person.removed = true;
    if (item.task === "review") person.consolidation = true;
  }
  return [...people.values()].sort((a, b) => (b.submissions > 0 ? 1 : 0) - (a.submissions > 0 ? 1 : 0) || a.name.localeCompare(b.name));
}

/** "Anne Notator: 1 submission is discarded." / "Arne Notator: the unsubmitted assignment is removed." */
export function affectedLine(person: AffectedPerson): string {
  const work = person.consolidation ? "consolidation" : "submission";
  if (person.submissions > 0) {
    return `${person.name}: ${plural(person.submissions, work)} ${person.submissions === 1 ? "is" : "are"} discarded.`;
  }
  return `${person.name}: the unsubmitted ${person.consolidation ? "consolidation" : "assignment"} is removed.`;
}

/** The confirm step of a mode change: loads the preview, names everyone affected, asks for a reason. */
export function ChangeModeDialog({ projectKey, row, mode, revision, onCancel, onChanged, returnFocus }: {
  projectKey: string;
  row: Pick<DocumentRowView, "case_id" | "language">;
  /** The new mode. */
  mode: ModeName;
  /** The case's plan revision the card shows. */
  revision: number;
  onCancel: () => void;
  onChanged: (change: ModeChangeView, revision: number) => void;
  returnFocus?: () => HTMLElement | null | undefined;
}): JSX.Element {
  const id = useId().replace(/:/g, "");
  const [preview, setPreview] = useState<ModeChangePreview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [missingReason, setMissingReason] = useState(false);

  useEffect(() => {
    let live = true;
    api.previewModeChange(projectKey, { case_id: row.case_id, language: row.language, mode })
      .then(found => { if (live) setPreview(found); })
      .catch(failure => { if (live) setLoadError(errorMessage(failure)); });
    return () => { live = false; };
  }, [projectKey, row.case_id, row.language, mode]);

  const confirm = async () => {
    if (!preview || busy) return;
    if (!reason.trim()) { setMissingReason(true); return; }
    setBusy(true);
    setError(null);
    try {
      const result = await api.changeMode(projectKey, {
        case_id: row.case_id, language: row.language, mode, reason: reason.trim(),
        expected_revision: preview.revision ?? revision,
        expected_submission_ids: preview.submissions.map(item => item.submission_id),
      });
      onChanged(result.change, result.revision);
    } catch (failure) {
      // The work changed since the warning: show the new list and ask again.
      if (failure instanceof ApiError && failure.code === "MODE_CHANGE_STALE" && typeof failure.details === "object" && failure.details !== null) {
        setPreview(failure.details as unknown as ModeChangePreview);
      }
      setError(errorMessage(failure));
      setBusy(false);
    }
  };

  const people = preview ? affectedPeople(preview) : [];
  // Issue 602: who has seen this text's tool proposals (only for a change to "from scratch").
  const seen = preview && mode === "scratch" ? seenPeople([preview]) : [];
  const discarded = people.filter(person => person.submissions > 0);
  const from = preview ? MODE_WORDS[preview.from_mode] : null;
  const title = `Annotate ${row.case_id} ${row.language} ${MODE_WORDS[mode]} instead?`;
  const footer = <>
    <Button disabled={busy} onClick={onCancel}>Cancel</Button>
    <Button variant="danger" loading={busy} aria-disabled={preview ? undefined : "true"} onClick={() => { void confirm(); }}>
      {discarded.length ? "Discard work and change mode" : "Change mode"}
    </Button>
  </>;
  return <Dialog open title={title} size="md" onClose={busy ? undefined : onCancel} returnFocus={returnFocus} footer={footer}>
    <div className="mode-change-dialog">
      {!preview && !loadError && <p role="status">Checking the work on this text…</p>}
      {loadError && <InlineMessage tone="error">{loadError}</InlineMessage>}
      {preview && <>
        <p>{`The annotation of this text started ${from}. Annotating it ${MODE_WORDS[mode]} starts the annotation again.`}</p>
        {discarded.length > 0
          ? <p><strong>{`Submitted work of ${plural(discarded.length, "person", "people")} is discarded:`}</strong></p>
          : <p>No submitted work is discarded.</p>}
        {people.length > 0 && <ul aria-label="Affected people" className="mode-change-people">
          {people.map(person => <li key={person.name}>{affectedLine(person)}</li>)}
        </ul>}
        {seen.length > 0 && <div className="mode-change-seen">
          <p><strong>{`${plural(seen.length, "person has", "people have")} seen the tool proposals of this text:`}</strong></p>
          <ul aria-label="Have seen the tool proposals" className="mode-change-people">
            {seen.map(person => <li key={person.name}>{person.name}</li>)}
          </ul>
          <p className="field-hint">{SEEN_HINT}</p>
        </div>}
        <p className="field-hint">Discarded work is kept, not deleted: it no longer counts for progress, consolidation, the final result or exports. You can restore it while no new annotation has started.</p>
        <Textarea id={`${id}-reason`} label="Reason" required maxLength={2000} value={reason}
          error={missingReason && !reason.trim() ? "Give a reason for the change." : undefined}
          onChange={event => { setReason(event.target.value); setMissingReason(false); }} />
      </>}
      {error && <InlineMessage tone="error">{error}</InlineMessage>}
    </div>
  </Dialog>;
}

/** "Restore…": undo a mode change; the discarded work counts again and the removed assignments come back. */
export function RestoreModeDialog({ projectKey, change, revision, onCancel, onRestored }: {
  projectKey: string;
  change: ModeChangeView;
  revision: number;
  onCancel: () => void;
  onRestored: (change: ModeChangeView, revision: number) => void;
}): JSX.Element {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const names = [...new Set(change.submissions.map(item => shortName(item.author)))];
  const restore = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.restoreModeChange(projectKey, change.change_id, revision);
      onRestored(result.change, result.revision);
    } catch (failure) {
      setError(errorMessage(failure));
      setBusy(false);
    }
  };
  return <ConfirmDialog open title="Restore discarded work?" confirmLabel="Restore" busy={busy} onCancel={onCancel} onConfirm={() => { void restore(); }}
    message={<>
      <p>{`The text goes back to annotation ${MODE_WORDS[change.from_mode]}.`}</p>
      {names.length > 0 && <p>{`The work of ${names.join(", ")} counts again.`}</p>}
      {change.revoked_assignment_ids.length > 0 && <p>{`${plural(change.revoked_assignment_ids.length, "removed assignment")} ${change.revoked_assignment_ids.length === 1 ? "comes" : "come"} back.`}</p>}
      {error && <InlineMessage tone="error">{error}</InlineMessage>}
    </>} />;
}

const BLOCKED: Record<string, string> = {
  ANNOTATION_MODE_LOCKED: "New annotation work has started, so the discarded work cannot be restored.",
  MODE_CHANGE_NOT_LATEST: "A later mode change is in place.",
};

/**
 * Under the card's annotation plan: the latest unrestored mode change of the text, whose work it discarded and
 * "Restore…" (or why not). Loads only when the row says work was discarded or a change is unrestored (one that only
 * removed unsubmitted assignments discards no submission), or shows `recentChange` right after confirming Change mode…
 * so focus can move straight to Restore… / the notice without waiting for a reload (issue 683). A change that only
 * removed assignments shows while it can be restored: there is no discarded work to explain otherwise.
 */
export function ModeChangeNotice({ projectKey, row, revision, onChanged, now = new Date(), recentChange = null, onRestored, noticeRef, restoreRef }: {
  projectKey: string;
  row: Pick<DocumentRowView, "case_id" | "language" | "annotation_mode">;
  revision: number;
  onChanged: () => void;
  now?: Date;
  recentChange?: ModeChangeView | null;
  onRestored?: () => void;
  noticeRef?: RefObject<HTMLDivElement>;
  restoreRef?: RefObject<HTMLButtonElement>;
}): JSX.Element | null {
  const discardedCount = row.annotation_mode?.discarded_count ?? 0;
  const unrestored = discardedCount > 0 || !!row.annotation_mode?.mode_change;
  const [change, setChange] = useState<ModeChangeView | null>(null);
  const [restoring, setRestoring] = useState(false);
  useEffect(() => {
    if (!unrestored) { setChange(null); return; }
    let live = true;
    api.listModeChanges(projectKey, row.case_id, row.language)
      .then(found => { if (live) setChange(found.changes.find(item => item.restored_at == null) ?? null); })
      .catch(() => { if (live) setChange(null); });
    return () => { live = false; };
  }, [projectKey, row.case_id, row.language, discardedCount, unrestored]);
  const shown = change ?? recentChange;
  if (!shown || (shown.submissions.length === 0 && !shown.restorable)) return null;
  const names = [...new Set(shown.submissions.map(item => shortName(item.author)))];
  const day = new Date(shown.changed_at);
  const when = day.getFullYear() === now.getFullYear()
    ? day.toLocaleDateString("en-GB", { day: "numeric", month: "short" })
    : day.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const removed = shown.revoked_assignment_ids.length;
  const lost = names.length ? `; discarded work of ${names.join(", ")}` : removed ? `; removed ${plural(removed, "unsubmitted assignment")}` : "";
  const blocked = shown.restore_blocked ? BLOCKED[shown.restore_blocked] ?? errorMessage(new ApiError(409, shown.restore_blocked, shown.restore_blocked)) : null;
  return <div ref={noticeRef} tabIndex={-1} className="text-card-mode-change">
    <p className="text-card-muted">{`Mode changed on ${when}: now annotated ${MODE_WORDS[shown.to_mode]}${lost}.`}</p>
    {blocked ? <p className="text-card-muted">{blocked}</p>
      : shown.restorable && <Button ref={restoreRef} size="sm" onClick={() => setRestoring(true)}>Restore…</Button>}
    {restoring && <RestoreModeDialog projectKey={projectKey} change={shown} revision={revision} onCancel={() => setRestoring(false)}
      onRestored={() => { setRestoring(false); setChange(null); onRestored?.(); onChanged(); }} />}
  </div>;
}
