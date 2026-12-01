/**
 * Bulk actions on final results in the selection bar's "More actions" menu (issue 336 step 2; issues 354 and 339 f;
 * decisions 336-A to 336-C, 354-C): "Accept agreeing results…" for the selected texts without a final result and
 * "Change final…" with the rule "newest submission" for the ones that have one. The previews are grouped by
 * consequence like the task actions (`bulkActionModel`): what becomes final first, then the skipped texts by reason.
 * "Change final…" has an Undo in the message that follows it: the server restores the earlier final result of every
 * text, or of none when a text changed since (`finalUndoneText`, `finalUndoRefusal`). "Accept agreeing results…"
 * has none; its consequences step says so.
 */
import { ApiError, type AcceptAgreeingView, type AcceptSingleView, type BulkChangeFinalUndoView, type BulkChangeFinalView, type BulkUndoResult } from "../api/client";
import { plural } from "../app/labels";
import { textLabel } from "../app/identity";
import { shortPerson, type PreviewGroup } from "./bulkActionModel";

export type FinalAction = "accept" | "accept_single" | "change";
export type FinalPreview =
  | { action: "accept"; data: AcceptAgreeingView }
  | { action: "accept_single"; data: AcceptSingleView }
  | { action: "change"; data: BulkChangeFinalView };

export const FINAL_ACTION_LABELS: Readonly<Record<FinalAction, string>> = {
  accept: "Accept agreeing results…",
  accept_single: "Accept single submissions…",
  change: "Change final…",
};
export const FINAL_TITLES: Readonly<Record<FinalAction, string>> = {
  accept: "Accept agreeing results",
  accept_single: "Accept single submissions",
  change: "Change final",
};

export const SINGLE_UNREVIEWED_WARNING =
  "These submissions are unreviewed: each text has only one annotation and was not checked by a second annotator or a consolidation.";

const textsOf = (items: readonly { case_id: string; language: string }[]): string[] => [...new Set(items.map(item => textLabel(item)))];

/** Why "Accept agreeing results…" leaves a text out: the words after the dot. */
const ACCEPT_SKIPS: Readonly<Record<string, string>> = {
  open_task: "other work on the text is still open",
  not_ready: "nothing submitted on the current version, or an earlier step is open",
  not_in_plan: "annotation is off in the work plan",
  fewer_than_two: "fewer than two submissions to compare",
  consolidation: "has a consolidation: accept it in the text card",
  differ: "the results differ: consolidate or choose in the text card",
};

/** Why "Accept single submissions…" leaves a text out. */
const SINGLE_SKIPS: Readonly<Record<string, string>> = {
  has_final: "already final: use Change final… for them",
  not_in_plan: "annotation is off in the work plan",
  open_report: "has an open problem report: decide it first",
  open_work: "other work on the text is still open or paused",
  nothing_submitted: "nothing submitted on the current version",
  consolidation: "has a consolidation: accept it in the text card",
  several_submissions: "more than one submission: use Accept agreeing results… or compare in the text card",
  own_result: "the only submission is your own: another lead must choose it",
  other_annotator: "submitted by another annotator",
};

/** Why "Change final…" leaves a text as it is. */
const CHANGE_SKIPS: Readonly<Record<string, string>> = {
  no_final: "no final result yet: use Accept agreeing results… or the text card",
  open_task: "other work on the text is still open",
  nothing_submitted: "nothing submitted on the current version",
  already_newest: "the final result already is the newest submission",
  not_newer: "nothing was submitted since the final result was chosen",
  own_result: "the newest submission is your own: another lead must choose it",
  differ: "submissions differ: compare or consolidate first",
};

function skipGroups(skipped: readonly { case_id: string; language: string; reason: string; message: string }[], words: Readonly<Record<string, string>>): PreviewGroup[] {
  const reasons = new Map<string, { case_id: string; language: string; message: string }[]>();
  for (const item of skipped) reasons.set(item.reason, [...(reasons.get(item.reason) ?? []), item]);
  return [...reasons].map(([reason, items]) => ({
    id: `skip-${reason}`, tone: "skip" as const, title: `Skip ${plural(items.length, "text")}`, detail: words[reason] ?? items[0].message, texts: textsOf(items),
  }));
}

/** "Tom Reis 5, R. Roe 4": whose submissions become final, most first. */
function authors(items: BulkChangeFinalView["changes"]): string {
  const counts = new Map<string, number>();
  for (const item of items) {
    const name = item.person ? shortPerson(item.person) : "someone no longer in the project";
    counts.set(name, (counts.get(name) ?? 0) + 1);
  }
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([name, count]) => `${name} ${count}`).join(", ");
}

/** "Tom Reis 5, R. Roe 4": annotator breakdown for Accept single submissions…. */
export function singleAuthors(items: NonNullable<AcceptSingleView["by_annotator"]>): string {
  return items
    .map(item => `${item.person ? shortPerson(item.person) : item.annotator_id || "someone no longer in the project"} ${item.count}`)
    .join(", ");
}

/** Format one guideline version entry: "Guidelines 2.0 (v2)", "Guidelines v1 (older)", or "No guideline version". */
export function formatGuidelineVersion(entry: { version?: number | null; label?: string | null; withdrawn?: boolean; outdated?: boolean }): string {
  const base = entry.version == null
    ? "No guideline version"
    : entry.label
      ? `Guidelines ${entry.label} (v${entry.version})`
      : `Guidelines v${entry.version}`;
  if (entry.withdrawn) return `${base} (withdrawn)`;
  if (entry.outdated) return `${base} (older)`;
  return base;
}

/** "Guidelines 2.0 (v2): 5, Guidelines 1.0 (v1) (withdrawn): 2". */
export function singleGuidelinesText(data: Pick<AcceptSingleView, "by_guideline_version" | "current_guideline_version" | "current_guideline_label">): string {
  const list = data.by_guideline_version ?? [];
  if (!list.length) return "";
  const parts = list.map(entry => `${formatGuidelineVersion(entry)}: ${entry.count}`);
  const hasOlder = list.some(entry => entry.outdated || entry.withdrawn);
  if (hasOlder && data.current_guideline_version != null) {
    const current = data.current_guideline_label
      ? `${data.current_guideline_label} (v${data.current_guideline_version})`
      : `v${data.current_guideline_version}`;
    return `${parts.join(", ")} (current: ${current})`;
  }
  return parts.join(", ");
}

/** The preview's groups: what becomes final first, then the skipped texts by reason, then the texts kept as they are. */
export function finalGroups(preview: FinalPreview): PreviewGroup[] {
  if (preview.action === "accept") {
    const { texts, skipped, already_final: final, already_final_rows: finalRows = [] } = preview.data;
    const groups: PreviewGroup[] = [];
    if (texts.length) groups.push({ id: "accept", tone: "change", title: `Accept the result of ${plural(texts.length, "text")}`, detail: "all annotations agree in full", texts: textsOf(texts) });
    groups.push(...skipGroups(skipped, ACCEPT_SKIPS));
    if (final) groups.push({ id: "keep-final", tone: "keep", title: `Keep ${plural(final, "final result")}`, detail: "already final: use Change final… for them", texts: textsOf(finalRows) });
    return groups;
  }
  if (preview.action === "accept_single") {
    const { accepted, skipped, by_annotator: byAnnotator = [] } = preview.data;
    const groups: PreviewGroup[] = [];
    if (accepted.length) {
      groups.push({
        id: "accept-single",
        tone: "change",
        title: `Accept the only submission of ${plural(accepted.length, "text")}`,
        detail: singleAuthors(byAnnotator),
        texts: textsOf(accepted),
      });
    }
    const alreadyFinal = skipped.filter(item => item.reason === "has_final");
    const otherSkips = skipped.filter(item => item.reason !== "has_final");
    groups.push(...skipGroups(otherSkips, SINGLE_SKIPS));
    if (alreadyFinal.length) {
      groups.push({
        id: "keep-final",
        tone: "keep",
        title: `Keep ${plural(alreadyFinal.length, "final result")}`,
        detail: "already final: use Change final… for them",
        texts: textsOf(alreadyFinal),
      });
    }
    return groups;
  }
  const { changes, skipped } = preview.data;
  const consolidations = changes.filter(item => item.kind === "consolidation");
  const annotations = changes.filter(item => item.kind === "annotation");
  const groups: PreviewGroup[] = [];
  if (consolidations.length) groups.push({ id: "change-consolidation", tone: "change", title: `Use the newest consolidation for ${plural(consolidations.length, "text")}`, detail: authors(consolidations), texts: textsOf(consolidations) });
  if (annotations.length) groups.push({ id: "change-annotation", tone: "change", title: `Use the newest annotation for ${plural(annotations.length, "text")}`, detail: authors(annotations), texts: textsOf(annotations) });
  groups.push(...skipGroups(skipped, CHANGE_SKIPS));
  return groups;
}

/** How many texts the action changes. */
export function finalCount(preview: FinalPreview): number {
  if (preview.action === "accept") return preview.data.texts.length;
  if (preview.action === "accept_single") return preview.data.accept_count;
  return preview.data.changes.length;
}

/** The summary line's label: "Will become final:" (mockup 354-C) / "Will change:". */
export function finalSummaryLabel(action: FinalAction): string {
  return action === "change" ? "Will change:" : "Will become final:";
}

/** "38 texts" / "the final result of 8 texts", or why nothing changes; `selected` texts, one gets the singular (issue 585). */
export function finalSummaryText(preview: FinalPreview, selected: number): string {
  const count = finalCount(preview);
  const one = selected === 1;
  if (preview.action === "accept") return count ? plural(count, "text")
    : one ? "The selected text has no annotations that agree in full." : "No selected text has annotations that agree in full.";
  if (preview.action === "accept_single") return count ? plural(count, "text")
    : one ? "The selected text has no single ready submission." : "No selected text has a single ready submission.";
  return count ? `the final result of ${plural(count, "text")}`
    : one ? "The selected text has no newer submission than its final result." : "No selected text has a newer submission than its final result.";
}

/** The dialog's action button: "Accept 38 results", "Accept 5 single submissions", "Change 8 final results". */
export function finalApplyLabel(action: FinalAction, count: number): string {
  if (action === "accept") return `Accept ${plural(count, "result")}`;
  if (action === "accept_single") return `Accept ${plural(count, "single submission")}`;
  return `Change ${plural(count, "final result")}`;
}

/** The consequences step: what the action does and how to go back. */
export function finalConsequences(preview: FinalPreview): string[] {
  const count = finalCount(preview);
  if (preview.action === "accept") return [
    `${plural(count, "text")} ${count === 1 ? "gets" : "get"} a final result: the earliest of the agreeing submissions you may accept.`,
    "Each text is recorded in its history like a single Accept result.",
    "This cannot be undone here; use Withdraw final… or Change final… in a text card.",
  ];
  if (preview.action === "accept_single") {
    const byAnnotator = singleAuthors(preview.data.by_annotator ?? []);
    const byGuideline = singleGuidelinesText(preview.data);
    const breakdown = [
      byAnnotator && `Annotators: ${byAnnotator}.`,
      byGuideline && `Guideline versions: ${byGuideline}.`,
    ].filter(Boolean).join(" ");
    return [
      `${plural(count, "text")} ${count === 1 ? "gets" : "get"} its only submission as final result, without a second annotation or consolidation.`,
      ...(breakdown ? [breakdown] : []),
      "Each text is recorded in its history like a single Accept result.",
      "Undo in the message takes these final results back while nothing else changed on the texts.",
    ];
  }
  return [
    `${plural(count, "text")} ${count === 1 ? "gets" : "get"} the newest submission as final result. The earlier final result stays in each text's history.`,
    "Warnings acknowledged for the earlier final results do not carry over. Final exports already made stay as they are.",
    "Undo in the message brings the earlier final results back while nothing else changed on the texts.",
  ];
}

/**
 * "The earlier final results of 8 texts are back.", or for an undone Accept single submissions…
 * "The final results of 8 texts were taken back.", and for final exports made between the change and its Undo
 * " 1 final export made meanwhile stays as it is, with the changed results." (one message: it wraps on a phone).
 * `name`: the one text of a change made in the text card ("The earlier final result of EN100022 en is back.").
 */
export function finalUndoneText(
  view: Pick<BulkChangeFinalUndoView, "restore_count" | "exports_since"> & { restores?: BulkChangeFinalUndoView["restores"] },
  name?: string,
  cleared?: boolean,
): string {
  const { restore_count: count, exports_since: exports } = view;
  const takenBack = cleared ?? Boolean(view.restores?.length && view.restores.every(item => item.submission_id == null));
  if (takenBack) {
    const back = `The final ${count === 1 ? "result" : "results"} of ${name ?? plural(count, "text")} ${count === 1 ? "was" : "were"} taken back.`;
    return exports ? `${back} ${plural(exports, "final export")} made meanwhile ${exports === 1 ? "stays as it is" : "stay as they are"}, with the accepted results.` : back;
  }
  const back = `The earlier final ${count === 1 ? "result" : "results"} of ${name ?? plural(count, "text")} ${count === 1 ? "is" : "are"} back.`;
  return exports ? `${back} ${plural(exports, "final export")} made meanwhile ${exports === 1 ? "stays as it is" : "stay as they are"}, with the changed results.` : back;
}

/**
 * What changed on a text since the action, so that the Undo cannot run: the first five block the Undo of a changed
 * final result and of a bulk Reopen or Withdraw; the last three only the latter (issue 469).
 */
const UNDO_BLOCKS: Readonly<Record<string, string>> = {
  final: "its final result was changed, confirmed again or withdrawn",
  versions: "a version of the text was added, discarded or restored",
  plan: "its work plan changed",
  tasks: "a task was assigned, reopened, withdrawn or paused, or got a new round",
  submissions: "something was submitted or discarded",
  drafts: "work on a task was saved",
  not_in_plan: "the text no longer plans the task, or its version was discarded",
  person_unavailable: "a person of a task is no longer an active member with this role",
};

interface UndoBlock { case_id: string; language: string; reason: string; message: string }

/** "Undo is not possible: 2 of 8 texts changed since (EN100023 en: its work plan changed; and 1 more text). Nothing was undone." */
function undoRefusalText(blocked: readonly UndoBlock[], texts: number): string | null {
  const first = blocked[0];
  if (!first) return null;
  const more = blocked.length - 1;
  const why = `${textLabel(first)}: ${UNDO_BLOCKS[first.reason] ?? first.message}${more ? `; and ${plural(more, "more text")}` : ""}`;
  return `Undo is not possible: ${blocked.length} of ${plural(texts, "text")} changed since (${why}). Nothing was undone.`;
}

/** The answer a refused Undo carries (`details.preview`); null for any other failure. */
function refusedUndoView<T>(error: unknown): T | null {
  if (!(error instanceof ApiError) || error.code !== "BULK_UNDO_STALE" || typeof error.details !== "object" || error.details === null) return null;
  return (error.details.preview as T | undefined) ?? null;
}

/**
 * A refused Undo names the first text in its way: "Undo is not possible: 2 of 8 texts changed since (EN100023 en: its
 * final result was changed, confirmed again or withdrawn; and 1 more text). Nothing was undone."; null for any other failure.
 */
export function finalUndoRefusal(error: unknown): string | null {
  const view = refusedUndoView<BulkChangeFinalUndoView>(error);
  return view?.blocked ? undoRefusalText(view.blocked, view.texts) : null;
}

/**
 * The same for the Undo of a bulk Reopen or Withdraw (issue 469): "Undo is not possible: 1 of 7 texts changed since
 * (EN100022 en: a task was assigned, reopened, withdrawn or paused, or got a new round). Nothing was undone."; null
 * when the refusal names no text (an expired or used Undo).
 */
export function taskUndoRefusal(error: unknown): string | null {
  const view = refusedUndoView<BulkUndoResult>(error);
  return view?.blocked_texts ? undoRefusalText(view.blocked_texts, view.texts ?? view.blocked_texts.length) : null;
}

/** "Accepted the results of 38 texts." / "Accepted the only submissions of 5 texts." / "Changed the final result of 8 texts." */
export function finalAppliedText(preview: FinalPreview): string {
  const count = finalCount(preview);
  if (preview.action === "accept") return `Accepted the ${count === 1 ? "result" : "results"} of ${plural(count, "text")}.`;
  if (preview.action === "accept_single") return `Accepted the only ${count === 1 ? "submission" : "submissions"} of ${plural(count, "text")}.`;
  return `Changed the final result of ${plural(count, "text")}.`;
}

/**
 * A menu entry that does nothing for the selection gives its reason (decision 336-C); null when it acts or is unknown.
 * `count` is the number of selected texts: one text gets the singular (issue 585).
 */
export function finalUnavailableReason(preview: FinalPreview | null | undefined, count: number): string | null {
  if (!preview) return null;
  const one = count === 1;
  if (preview.action === "accept") {
    const { texts, skipped, already_final: final } = preview.data;
    if (texts.length) return null;
    if (final && !skipped.length) return `The selected ${one ? "text already has" : "texts already have"} a final result: use Change final….`;
    return one ? "The selected text has no annotations that agree in full." : "No selected text has annotations that agree in full.";
  }
  if (preview.action === "accept_single") {
    const { accept_count: accepts, skipped_count: skipped, skipped_by_reason: reasons } = preview.data;
    if (accepts) return null;
    if (skipped && (reasons.has_final ?? 0) >= skipped) return `The selected ${one ? "text already has" : "texts already have"} a final result: use Change final….`;
    return one ? "The selected text has no single ready submission." : "No selected text has a single ready submission.";
  }
  const { change_count: changes, skipped_count: skipped, skipped_by_reason: reasons } = preview.data;
  if (changes) return null;
  if (skipped && (reasons.no_final ?? 0) >= skipped) return `The selected ${one ? "text has" : "texts have"} no final result yet.`;
  return one ? "The selected text has no newer submission than its final result." : "No selected text has a newer submission than its final result.";
}
