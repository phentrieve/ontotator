/**
 * Selection bar of Documents (spec "Selection bar"; documents overview VD4, VD21; owner decision R-3 of
 * 2026-10-26: it shows from one selected text on): "4 texts in 2 cases selected (2 source texts not shown)" (from the
 * selection summary with the current filters), the common next step, the "Show selected" toggle and
 * "Clear selection"; primary "Assign…" (the page's only primary button; it names the work, "Assign review…" or
 * "Assign annotation…", once the summary knows it; issue 129, U3) and "Plan…" (M2 decision M-1: the two
 * translation plan presets live in the plan dialog's quick choice). Every plan save keeps the selection and shows an
 * Undo toast (D22); a save that changes nothing says why instead. The summary sends the selected texts (`rows`); the
 * plan dialog edits whole cases. "Move to front" (issue 339) puts the selected texts first in the project's order,
 * so their tasks already assigned come first in My tasks (issue 488), after an inline confirmation. "More actions ▾" (issue 336, decision 336-C)
 * holds the bulk actions on the texts' tasks, "Reopen…" and "Withdraw open tasks…", and on their final results,
 * "Accept agreeing results…" (texts without a final result; issues 354, 339) and "Change final…" (the newest
 * submission replaces the final result; issue 336 step 2); an entry that does nothing for the selection stays in the
 * menu, unavailable, with its reason. The task actions open `BulkTaskDialog`; after one applies, the toast offers Undo
 * while the texts stay unchanged. The final actions open `BulkFinalDialog`; after "Change final…" the toast offers Undo
 * too (the server restores every text's earlier final result, or none and says which text is in the way). "Start a round…"
 * (issue 336 step 3) gives the submitted annotations a new work round in `BulkTaskDialog`, also without Undo.
 * "Change mode…" (step 4) changes the annotation mode of the texts in `BulkModeDialog`; each text is restored in its card.
 * "Pause texts…" and "Release texts…" (issue 464) pause and release the work on the texts in `BulkPauseDialog`; each
 * is the other's way back, so neither has an Undo.
 * The bar floats at the bottom of the viewport over the content (`useFloatingBar`): its arrival never moves the
 * table; the page reserves its height as bottom padding. Its place in the DOM keeps the focus order.
 */
import { useEffect, useId, useRef, useState } from "react";
import { api, type BulkModeChangeView, type BulkResult, type BulkTaskActionView, type ConsequencesView, type DocumentRowFilters, type RowRefView, type SelectionSummary, type TextPauseActionView, type UndoView } from "../api/client";
import { ErrorNotice } from "../admin/ErrorNotice";
import { errorMessage } from "../admin/errors";
import { plural } from "../app/labels";
import { Button, Checkbox, IconSortDown, InlineConfirm, InlineMessage, MenuButton, type ToastMessage } from "../ui";
import { ACTION_LABELS, appliedText, unavailableReason, type BulkAction } from "./bulkActionModel";
import { BulkFinalDialog } from "./BulkFinalDialog";
import { finalAppliedText, finalUnavailableReason, FINAL_ACTION_LABELS, taskUndoRefusal, type FinalAction, type FinalPreview } from "./bulkFinalModel";
import { BulkModeDialog } from "./BulkModeDialog";
import { modeAppliedText, modeUnavailableReason, MODE_ACTION_LABEL } from "./bulkModeModel";
import { BulkPauseDialog } from "./BulkPauseDialog";
import { pauseActionLabel, pauseAppliedText, pauseUnavailableReason, type PauseAction } from "./bulkPauseModel";
import { BulkTaskDialog } from "./BulkTaskDialog";
import { PLAN_CHANGED_MESSAGE, UNDO_WITHDRAWN_NOTE, undoneToast, WITHDRAW_CHECKBOX, withdrawnSummary } from "./PlanChips";
import { PlanDialog } from "./PlanDialog";
import { finalUndoAction } from "./finalUndo";
import { runPlanUndo } from "./planUndo";
import { useFloatingBar } from "./useFloatingBar";
import { caseOfTextKey, rowRefOf } from "./useTextSelection";

export interface SelectionBarProps {
  projectKey: string;
  /** Selected texts `"{case}:{language}"`. */
  keys: ReadonlySet<string>;
  /** The current Documents filters; "({k} texts not shown)" counts selected texts without a matching row. */
  filters: DocumentRowFilters;
  /** The list shows only the selected texts (issue 210). */
  showSelected?: boolean;
  onToggleShowSelected?: () => void;
  /** Changes whenever the rows reload, so the summary follows plan and assignment changes. */
  refresh?: unknown;
  /** Below 700 px (cards layout): compact actions that start on their own line. */
  narrow?: boolean;
  /** "Selection is limited to 2000 cases. Selected the first 2000." after a capped selection. */
  limitNote?: string | null;
  onClear: () => void;
  onAssign: () => void;
  showToast: (toast: Omit<ToastMessage, "id">) => void;
  /** The page's one polite live region. */
  onAnnounce: (message: string) => void;
  /** A plan save or undo changed rows: refetch them. */
  onChanged: () => void;
  /** Plan revisions returned by a save or undo (chips use them for their next save). */
  onRevisions?: (revisions: Record<string, number>) => void;
  /** After an Undo: selects the texts of the tasks the undone change withdrew (the toast's action, issue 339). */
  onSelectTexts?: (keys: readonly string[]) => void;
}

/** One checked text already shows the bar (owner decision R-3, 2026-10-26). */
const MIN_TEXTS = 1;

/** Delay before the selection summary is requested (Shift+Arrow can change the selection quickly). */
export const SUMMARY_DELAY_MS = 150;

const ASSIGN_STEP: Readonly<Record<string, string>> = {
  translation_review: "Assign translation review",
  annotate: "Assign annotation",
};

/**
 * "next step: Assign translation review (de)"; a mixed selection names every step, one language list per task:
 * "next steps: Assign annotation (en, es)" (issue 195; the assign dialog takes one language at a time).
 */
export function nextStepsText(steps: readonly { task: string; language: string }[]): string {
  const byTask = new Map<string, string[]>();
  for (const step of steps) byTask.set(step.task, [...(byTask.get(step.task) ?? []), step.language]);
  const parts = [...byTask].map(([task, languages]) => `${ASSIGN_STEP[task] ?? task} (${[...new Set(languages)].join(", ")})`);
  return `${steps.length > 1 ? "next steps" : "next step"}: ${parts.join("; ")}`;
}

const ASSIGN_BUTTON: Readonly<Record<string, string>> = { translation_review: "review", annotate: "annotation" };

/**
 * The primary button names what gets assigned (issue 129, U3): "Assign review…", "Assign annotation…" or both
 * ("Assign review or annotation…"); "Assign…" while the summary loads or when nothing can be assigned.
 */
export function assignButtonText(summary: Pick<SelectionSummary, "steps"> | null): string {
  const tasks = new Set((summary?.steps ?? []).map(step => step.task).filter(task => task in ASSIGN_BUTTON));
  const words = Object.keys(ASSIGN_BUTTON).filter(task => tasks.has(task)).map(task => ASSIGN_BUTTON[task]);
  return words.length ? `Assign ${words.join(" or ")}…` : "Assign…";
}

/** " (2 source texts not shown)": what the filters hide of the selection, however many of them are source texts. */
export function hiddenText({ not_shown: total = 0, not_shown_sources: sources = 0 }: Pick<SelectionSummary, "not_shown" | "not_shown_sources">): string {
  return ` (${plural(total, sources === total ? "source text" : "text")} not shown)`;
}

export const MOVE_TO_FRONT = "Move to front";

/** The confirm button of the inline confirmation, unlike the bar's trigger: "Move 2 texts to the front". */
export function moveTextsText(texts: number): string {
  return `Move ${plural(texts, "text")} to the front`;
}

/** "2 texts moved to the front of the queue." */
export function movedText(moved: number): string {
  return `${plural(moved, "text")} moved to the front of the queue.`;
}

/** Why a plan save changed nothing: presets skip source texts (`skipped_rows`), the rest already had the plan. */
export function nothingChangedText(result: BulkResult, selected: number): string {
  const skipped = result.skipped_rows?.length ?? 0;
  if (skipped && skipped >= selected) return "Nothing changed: the selected texts are source texts; these plan actions apply to translations only.";
  if (skipped) return `Nothing changed: ${plural(skipped, "selected text")} ${skipped === 1 ? "is a source text" : "are source texts"}, the others already have this plan.`;
  return "Nothing changed: the selected texts already have this plan.";
}

/** Every task kind, started tasks included, counts only: what the menu asks to know whether an entry can act at all. */
const BROAD = { tasks: ["annotate", "translation_review", "review"] as ("annotate" | "translation_review" | "review")[], preview: true, summary_only: true };

type Undo = { kind: "conflict"; undo: UndoView; consequences: ConsequencesView; withdrawn: readonly RowRefView[] } | { kind: "changed" };

export function SelectionBar({
  projectKey, keys, filters, showSelected = false, onToggleShowSelected, refresh, narrow = false, limitNote, onClear, onAssign, showToast, onAnnounce, onChanged, onRevisions, onSelectTexts,
}: SelectionBarProps): JSX.Element | null {
  const id = useId().replace(/:/g, "");
  const latest = useRef({ showToast, onAnnounce, onChanged, onRevisions, onSelectTexts });
  latest.current = { showToast, onAnnounce, onChanged, onRevisions, onSelectTexts };
  const alive = useRef(true);
  const frontButton = useRef<HTMLButtonElement>(null);
  const section = useRef<HTMLElement>(null);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const rows: RowRefView[] = [...keys].map(rowRefOf);
  const caseIds = [...new Set([...keys].map(caseOfTextKey))];
  const idsKey = JSON.stringify([...keys]);
  const filtersKey = JSON.stringify(filters);
  const [summary, setSummary] = useState<{ key: string; value: SelectionSummary } | null>(null);
  useEffect(() => {
    if (rows.length < MIN_TEXTS) return;
    let active = true;
    const key = idsKey + filtersKey;
    const timer = window.setTimeout(() => {
      api.selectionSummary(projectKey, { rows }, filters).then(value => { if (active) setSummary({ key, value }); }, () => { if (active) setSummary(null); });
    }, SUMMARY_DELAY_MS);
    return () => { active = false; window.clearTimeout(timer); };
    // The keys stand for the selection and the filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectKey, idsKey, filtersKey, refresh]);
  const current = summary?.key === idsKey + filtersKey ? summary.value : null;

  /** Per bulk action, its broadest preview for the selection: an entry without changes is unavailable (336-C). */
  const [reach, setReach] = useState<{ key: string; reopen: BulkTaskActionView | null; withdraw: BulkTaskActionView | null; start_round: BulkTaskActionView | null; scratch: BulkModeChangeView | null; proposals: BulkModeChangeView | null; accept: FinalPreview | null; accept_single: FinalPreview | null; change: FinalPreview | null; pause: TextPauseActionView | null; release: TextPauseActionView | null } | null>(null);
  const [bulk, setBulk] = useState<BulkAction | null>(null);
  const [finalAction, setFinalAction] = useState<FinalAction | null>(null);
  const [modeChange, setModeChange] = useState(false);
  const [pauseAction, setPauseAction] = useState<PauseAction | null>(null);
  useEffect(() => {
    if (rows.length < MIN_TEXTS) return;
    let active = true;
    const key = idsKey;
    // A newer selection aborts the requests of the older one.
    const abort = new AbortController();
    const timer = window.setTimeout(() => {
      const quiet = <T,>(request: Promise<T>) => request.catch(() => null);
      void Promise.all([
        quiet(api.bulkReopen(projectKey, { rows, ...BROAD }, abort.signal)),
        quiet(api.bulkWithdraw(projectKey, { rows, ...BROAD, include_started: true }, abort.signal)),
        quiet(api.acceptAgreeing(projectKey, { rows, preview: true }, abort.signal).then((data): FinalPreview => ({ action: "accept", data }))),
        quiet(api.acceptSingle(projectKey, { rows, preview: true, summary_only: true }, abort.signal).then((data): FinalPreview => ({ action: "accept_single", data }))),
        quiet(api.bulkChangeFinal(projectKey, { rows, preview: true, summary_only: true }, abort.signal).then((data): FinalPreview => ({ action: "change", data }))),
        // Continuing reaches every task a restart reaches.
        quiet(api.bulkStartRound(projectKey, { rows, kind: "carry_forward", preview: true, summary_only: true }, abort.signal)),
        // One preview per mode: the entry acts when either changes a text.
        quiet(api.bulkChangeMode(projectKey, { rows, mode: "scratch", preview: true, summary_only: true }, abort.signal)),
        quiet(api.bulkChangeMode(projectKey, { rows, mode: "proposals", preview: true, summary_only: true }, abort.signal)),
        quiet(api.pauseTexts(projectKey, "pause", { rows, preview: true, summary_only: true }, abort.signal)),
        quiet(api.pauseTexts(projectKey, "release", { rows, preview: true, summary_only: true }, abort.signal)),
      ]).then(([reopen, withdraw, accept, accept_single, change, start_round, scratch, proposals, pause, release]) => { if (active) setReach({ key, reopen, withdraw, start_round, scratch, proposals, accept, accept_single, change, pause, release }); });
    }, SUMMARY_DELAY_MS);
    return () => { active = false; window.clearTimeout(timer); abort.abort(); };
    // The key stands for the selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectKey, idsKey, refresh]);
  const reachable = reach?.key === idsKey ? reach : null;

  const [error, setError] = useState<unknown>();
  const [plan, setPlan] = useState<string[] | null>(null);
  const [undoState, setUndoState] = useState<Undo | null>(null);
  const [undoBusy, setUndoBusy] = useState(false);
  const [understood, setUnderstood] = useState(false);
  const [front, setFront] = useState(false);
  const [frontBusy, setFrontBusy] = useState(false);
  /** "Nothing changed: …" for the selection it was saved for. */
  const [nothing, setNothing] = useState<{ key: string; text: string } | null>(null);

  /** `withdrawn`: the tasks the undone change withdrew; once undone, the toast offers their texts. */
  const undo = (payload: UndoView, confirm: boolean, withdrawn: readonly RowRefView[] = []) => {
    setUndoBusy(true);
    latest.current.onAnnounce("Saving…");
    runPlanUndo(projectKey, payload, { confirm }).then(outcome => {
      if (!alive.current) return;
      if (outcome.kind === "done") {
        setUndoState(null);
        latest.current.onRevisions?.(outcome.revisions);
        latest.current.onAnnounce("Plan change undone.");
        const offer = undoneToast(withdrawn, latest.current.onSelectTexts);
        if (offer) latest.current.showToast(offer);
      } else if (outcome.kind === "needs_confirm") {
        latest.current.onAnnounce("");
        setUnderstood(false);
        setUndoState({ kind: "conflict", undo: payload, consequences: outcome.consequences, withdrawn });
        return;
      } else {
        latest.current.onAnnounce(PLAN_CHANGED_MESSAGE);
        latest.current.onRevisions?.(Object.fromEntries(outcome.cases.map(item => [item.case_id, item.revision])));
        setUndoState({ kind: "changed" });
      }
      latest.current.onChanged();
    }, (failure: unknown) => {
      if (!alive.current) return;
      latest.current.onAnnounce("");
      setError(failure);
    }).finally(() => { if (alive.current) setUndoBusy(false); });
  };

  /** After any plan save: Undo toast, refetch, the selection stays. */
  const saved = (result: BulkResult, message: string) => {
    setError(undefined); setUndoState(null); setNothing(null);
    if (!result.changed_rows || !result.undo.rows.length) {
      const text = nothingChangedText(result, rows.length);
      setNothing({ key: idsKey, text });
      latest.current.onAnnounce(text);
      return;
    }
    latest.current.onRevisions?.(result.revisions);
    latest.current.onAnnounce(message);
    latest.current.showToast({
      message,
      actionLabel: "Undo",
      undo: true,
      onAction: () => undo(result.undo, false, result.withdrawn),
      ...(result.withdrawn.length ? { note: UNDO_WITHDRAWN_NOTE } : {}),
    });
    latest.current.onChanged();
  };

  /** After a bulk action: the toast with Undo (while the texts stay unchanged), refetch, the selection stays. */
  const bulkApplied = (result: BulkTaskActionView) => {
    setBulk(null);
    const message = appliedText(result);
    latest.current.onAnnounce(message);
    const undoToken = result.undo;
    latest.current.showToast({
      message,
      ...(undoToken ? {
        actionLabel: "Undo",
        undo: true,
        returnFocus: moreActionsButton,
        onAction: () => {
          latest.current.onAnnounce("Saving…");
          api.bulkUndo(projectKey, undoToken.id).then(() => {
            const done = result.action !== "withdraw" ? "The reopened tasks are submitted again." : "The withdrawn tasks are back.";
            latest.current.onAnnounce(done);
            latest.current.showToast({ message: done });
            latest.current.onChanged();
          }, (failure: unknown) => {
            // All or nothing: the refusal names the first text that changed since (issue 469).
            const text = taskUndoRefusal(failure) ?? errorMessage(failure);
            latest.current.onAnnounce(text);
            latest.current.showToast({ message: text, persist: true });
          });
        },
      } : {}),
    });
    latest.current.onChanged();
  };

  /** The "More actions" menu button: where focus goes when the Undo of a bulk action closes its message. */
  const moreActionsButton = (): HTMLElement | null => section.current?.querySelector<HTMLElement>('button[aria-haspopup="menu"]') ?? null;

  /** After a bulk action on final results: the message (with Undo after "Change final…" and "Accept single submissions…"), refetch, the selection stays. */
  const finalApplied = (result: FinalPreview) => {
    setFinalAction(null);
    const message = finalAppliedText(result);
    latest.current.onAnnounce(message);
    const undoToken = result.action === "change" || result.action === "accept_single" ? result.data.undo : null;
    latest.current.showToast({
      message,
      ...(undoToken ? {
        actionLabel: "Undo",
        undo: true,
        // The Undo works once within an hour and has no other way back in the interface: the message stays until it
        // is closed or used, and focus then goes back to "More actions" (acceptance of main dada6b5c).
        persist: true,
        returnFocus: moreActionsButton,
        onAction: finalUndoAction(projectKey, undoToken.id, {
          onAnnounce: message => latest.current.onAnnounce(message),
          showToast: next => latest.current.showToast(next),
          onChanged: () => latest.current.onChanged(),
        }, result.action === "accept_single" ? { cleared: true } : undefined),
      } : {}),
    });
    latest.current.onChanged();
  };

  /** After a bulk mode change: the message (no Undo; each text is restored in its card), refetch, the selection stays. */
  const modeApplied = (result: BulkModeChangeView) => {
    setModeChange(false);
    const message = modeAppliedText(result);
    latest.current.onAnnounce(message);
    latest.current.showToast({ message });
    latest.current.onChanged();
  };

  /** After a pause or release: the message (no Undo; the other action is the way back), refetch, the selection stays. */
  const pauseApplied = (result: TextPauseActionView) => {
    setPauseAction(null);
    const message = pauseAppliedText(result);
    latest.current.onAnnounce(message);
    latest.current.showToast({ message });
    latest.current.onChanged();
  };

  const moveToFront = () => {
    setFrontBusy(true); setError(undefined);
    api.moveToFront(projectKey, rows).then(result => {
      if (!alive.current) return;
      setFront(false);
      const message = movedText(result.moved);
      latest.current.onAnnounce(message);
      latest.current.showToast({ message });
      latest.current.onChanged();
    }, (failure: unknown) => { if (alive.current) setError(failure); })
      .finally(() => { if (alive.current) setFrontBusy(false); });
  };

  const visible = keys.size >= MIN_TEXTS || undoState !== null;
  useFloatingBar(section, visible);
  if (!visible && !plan && !bulk && !finalAction && !modeChange && !pauseAction) return null;
  const modeReason = modeUnavailableReason([reachable?.scratch, reachable?.proposals], rows.length);
  const withdrawing = undoState?.kind === "conflict" && undoState.consequences.withdrawn.length > 0;

  return <>
    {visible && <section ref={section} className={["selection-bar", narrow && "selection-bar--narrow"].filter(Boolean).join(" ")} aria-label="Selection">
      {keys.size >= MIN_TEXTS && <div className="selection-bar-line">
        <p className="selection-bar-summary">
          <strong>{`${plural(keys.size, "text")} in ${plural(caseIds.length, "case")} selected`}</strong>
          {current && (current.not_shown ?? 0) > 0 && <span className="selection-bar-hidden">{hiddenText(current)}</span>}
          {current?.common && <span className="selection-bar-step">, {nextStepsText(current.steps.length ? current.steps : [current.common])}</span>}
        </p>
        <div className="selection-bar-actions">
          <Button variant="primary" onClick={onAssign}>{assignButtonText(current)}</Button>
          <Button onClick={() => setPlan(caseIds)}>Plan…</Button>
          <MenuButton size="md" label="More actions" buttonLabel="More actions" content={<>More actions<IconSortDown aria-hidden="true" /></>}
            items={[
              ...(["reopen", "withdraw"] as const).map(action => {
                const reason = unavailableReason(action, reachable?.[action]);
                return { id: action, label: ACTION_LABELS[action], disabled: reason !== null, ...(reason ? { description: reason } : {}), onSelect: () => setBulk(action) };
              }),
              ...(["accept", "accept_single", "change"] as const).map((action, index) => {
                const reason = finalUnavailableReason(reachable?.[action], rows.length);
                return { id: action, label: FINAL_ACTION_LABELS[action], separator: index === 0, disabled: reason !== null, ...(reason ? { description: reason } : {}), onSelect: () => setFinalAction(action) };
              }),
              ...(["start_round"] as const).map(action => {
                const reason = unavailableReason(action, reachable?.[action]);
                return { id: action, label: ACTION_LABELS[action], separator: true, disabled: reason !== null, ...(reason ? { description: reason } : {}), onSelect: () => setBulk(action) };
              }),
              { id: "change_mode", label: MODE_ACTION_LABEL, disabled: modeReason !== null, ...(modeReason ? { description: modeReason } : {}), onSelect: () => setModeChange(true) },
              ...(["pause", "release"] as const).map((action, index) => {
                const reason = pauseUnavailableReason(action, reachable?.[action], rows.length);
                return { id: `${action}_texts`, label: pauseActionLabel(action, rows.length), separator: index === 0, disabled: reason !== null, ...(reason ? { description: reason } : {}), onSelect: () => setPauseAction(action) };
              }),
            ]} />
          <Button ref={frontButton} aria-expanded={front} onClick={() => setFront(value => !value)}>{MOVE_TO_FRONT}</Button>
          <Button aria-pressed={showSelected} onClick={onToggleShowSelected}>Show selected</Button>
          <Button onClick={onClear}>Clear selection</Button>
        </div>
      </div>}
      {limitNote && keys.size >= MIN_TEXTS && <p className="selection-bar-limit">{limitNote}</p>}
      {front && keys.size >= MIN_TEXTS && <div className="selection-bar-undo">
        <InlineConfirm title="Move to the front of the queue" busy={frontBusy} confirmLabel={moveTextsText(keys.size)}
          message={<p>{`Tasks already assigned on the ${plural(keys.size, "selected text")} come first in My tasks. Tasks you assign later follow the order of assignment. The texts' order under Import order changes with it.`}</p>}
          onCancel={() => { setFront(false); frontButton.current?.focus(); }} onConfirm={moveToFront} />
      </div>}
      {error !== undefined && <div className="selection-bar-error"><ErrorNotice error={error} /></div>}
      {nothing?.key === idsKey && keys.size >= MIN_TEXTS && <InlineMessage tone="info">{nothing.text}</InlineMessage>}
      {undoState?.kind === "changed" && <InlineMessage tone="info">{PLAN_CHANGED_MESSAGE}</InlineMessage>}
      {undoState?.kind === "conflict" && <div className="selection-bar-undo">
        <InlineConfirm title="Undo the plan change" busy={undoBusy} confirmLabel="Undo anyway"
          confirmUnavailable={withdrawing && !understood ? { reason: "Confirm that the open tasks are withdrawn." } : null}
          message={<p>Since your change, work was assigned: {withdrawnSummary(undoState.consequences)} would be withdrawn.</p>}
          onCancel={() => setUndoState(null)} onConfirm={() => undo(undoState.undo, true, undoState.withdrawn)}>
          {withdrawing && <Checkbox id={`${id}-understood`} label={WITHDRAW_CHECKBOX} checked={understood} onChange={event => setUnderstood(event.target.checked)} />}
        </InlineConfirm>
      </div>}
    </section>}
    {finalAction && <BulkFinalDialog projectKey={projectKey} action={finalAction} rows={rows} onClose={() => setFinalAction(null)} onApplied={finalApplied} />}
    {modeChange && <BulkModeDialog projectKey={projectKey} rows={rows} onClose={() => setModeChange(false)} onApplied={modeApplied}
      reach={reachable?.scratch && reachable.proposals ? { scratch: reachable.scratch.change_count, proposals: reachable.proposals.change_count } : undefined} />}
    {pauseAction && <BulkPauseDialog projectKey={projectKey} action={pauseAction} rows={rows} onClose={() => setPauseAction(null)} onApplied={pauseApplied} />}
    {bulk && <BulkTaskDialog projectKey={projectKey} action={bulk} rows={rows} onClose={() => setBulk(null)} onApplied={bulkApplied} />}
    {plan && <PlanDialog projectKey={projectKey} caseIds={plan} rows={rows} onClose={() => setPlan(null)}
      onSaved={(result, message) => { setPlan(null); saved(result, message); }} />}
  </>;
}
