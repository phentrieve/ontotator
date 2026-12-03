import type { AnnotationSnapshot, Draft } from "../api/client";
import { isReviewLike } from "./modes";

const identity = (ref: { annotation_id: string; version: string }) => JSON.stringify([ref.annotation_id, ref.version]);
const snapshotKey = (snapshot: AnnotationSnapshot) => identity({ annotation_id: snapshot.annotation.annotation_id, version: snapshot.version });

/**
 * A lead's corrected copy of a proposal (#688): the draft annotation under the proposal's own id with another
 * version. A reopened task restores it as the proposal's copy (issue 707); under a confirmed or unresolved decision it is
 * that decision's result in place of the proposal.
 */
export function correctedCopyOf(draft: Pick<Draft, "annotations">, target: { annotation_id: string; version: string }) {
  return (draft.annotations ?? []).find(a => a.annotation.annotation_id === target.annotation_id && a.version !== target.version);
}

/**
 * Results relevant to completion, including unresolved proposals with reviewer flags. Confirm decides a
 * proposal's defaulted values: its result has no `axes_defaulted` (the server's `axis_not_chosen` skips it too;
 * the export keeps the defaults). A lead's corrected copy stands for its confirmed or unresolved proposal.
 */
export function resultSnapshots(draft: Draft, proposals: AnnotationSnapshot[]): AnnotationSnapshot[] {
  const annotations = draft.annotations ?? [];
  if (!isReviewLike(draft.key.mode)) return unique(annotations);
  const decisions = draft.decisions ?? [];
  const activeTargets = draft.targets?.targets ?? [];
  const kept = decisions.filter(d => d.outcome === "confirmed" || d.outcome === "uncertain");
  const results = annotations.filter(s => {
    const sourceRefs = s.annotation.provenance.source_refs ?? [];
    const linkedTargets = activeTargets.filter(t => sourceRefs.includes(`${t.annotation_id}:${t.version}`));
    if (kept.some(d => d.target.annotation_id === s.annotation.annotation_id && d.target.version !== s.version)) return false;
    return linkedTargets.length === 0 || decisions.some(d =>
      d.outcome === "changed" && d.replacement && identity(d.replacement) === snapshotKey(s) &&
      linkedTargets.some(t => identity(t) === identity(d.target)));
  });
  const byRef = new Map(proposals.map(s => [snapshotKey(s), s]));
  for (const decision of kept) {
    const target = correctedCopyOf(draft, decision.target) ?? byRef.get(identity(decision.target));
    if (target) results.push(decision.outcome === "confirmed" && target.annotation.axes_defaulted?.length
      ? { ...target, annotation: { ...target.annotation, axes_defaulted: [] } } : target);
  }
  return unique(results);
}

function unique(snapshots: AnnotationSnapshot[]): AnnotationSnapshot[] {
  return [...new Map(snapshots.map(s => [snapshotKey(s), s])).values()];
}

/** Counts annotations rather than individual defaulted axes. */
export function defaultedResults(snapshots: AnnotationSnapshot[]): AnnotationSnapshot[] {
  return unique(snapshots.filter(s => (s.annotation.axes_defaulted ?? []).length > 0));
}
