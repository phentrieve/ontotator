/**
 * Text card of the Documents page (U3, replaces the row panel): a centered modal card for one text. On top the
 * path Translation, Annotation, Finalization; below, the part of the selected segment with its people and
 * actions. History and Text details open inside the card with Back. ‹ › (J / K) step through the table
 * order; Esc and ✕ close it without changing the selection. Below 700 px it is a full-width sheet.
 */
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { DocumentRowView, NextStepView } from "../../api/client";
import { plural } from "../../app/labels";
import { formatTime, personLabel } from "../../app/submissionLabels";
import type { PanelStage, ProjectDocumentsQuery, Route } from "../../app/router";
import { Button } from "../../ui/Button";
import { Dialog, isTopDialog } from "../../ui/Dialog";
import { HelpButton, HelpText, useHelp } from "../../ui/Help";
import { IconButton } from "../../ui/IconButton";
import { IconChevronLeft, IconChevronRight } from "../../ui/icons";
import { LanguageTag } from "../../ui/LanguageTag";
import { useShortcut } from "../../ui/shortcuts";
import { StagePath } from "../../ui/StagePath";
import { useMediaQuery } from "../../ui/useMediaQuery";
import { BulkPauseDialog } from "../BulkPauseDialog";
import { pauseAppliedText } from "../bulkPauseModel";
import { historyLines } from "../historyLines";
import { leadPauseLine } from "../labels";
import { leadSteps, rowStepLabel } from "../nextStepLabels";
import { isActiveRow } from "../stageLabels";
import { RouteLink, rowKeyOf } from "../RowCells";
import { RowActivity } from "../RowActivity";
import type { TextVersionsTools } from "../TextVersions";
import { useRowSubmissions } from "../useRowSubmissions";
import { AnnotationPart } from "./AnnotationPart";
import { CardFooter, TextDetails } from "./CardFooter";
import { cardSegments, defaultSegment, stepPlace, textViewRoute, type CardView, type SegmentId, type StepPlace, versionWarning } from "./cardModel";
import { FinalizationPart } from "./FinalizationPart";
import { TranslationPart } from "./TranslationPart";
import "./textCard.css";

/** A lead step the card offers (one that no part offers by itself): the step and its button. */
export interface CardStep {
  step: NextStepView;
  button: ReactNode;
}

export interface TextCardProps {
  projectKey: string;
  row: DocumentRowView;
  /** Rows of the current table order, for ‹ ›. */
  rows: readonly DocumentRowView[];
  query: ProjectDocumentsQuery;
  /** From the route (panel_stage); default via defaultSegment. */
  segment?: SegmentId;
  /** From the route (panel_tab). */
  view?: CardView;
  onSegment: (segment: SegmentId) => void;
  onView: (view: CardView) => void;
  /** ‹ › previous/next row of the table order. */
  onStep: (direction: -1 | 1) => void;
  /** Never changes the selection. */
  onClose: () => void;
  onNavigate: (route: Route) => void;
  /** Task review only via Consolidate… (D1). */
  onAssign: (row: DocumentRowView, task: "translation_review" | "annotate") => void;
  onChangePlan: (row: DocumentRowView) => void;
  /** Switches the card to another text of the case (the "Other languages" list). */
  onOpenText?: (row: DocumentRowView) => void;
  /** Reload rows after remove. */
  onChanged: () => void;
  /** A short message after an action of the card (the page shows it as a toast and announces it). */
  onMessage?: (message: string) => void;
  /** The existing DecisionBlock (Compare/Consolidate/Accept result). */
  decision?: ReactNode;
  textVersionTools?: TextVersionsTools;
  /** Lead. */
  canManage: boolean;
  me?: { username: string; pseudonym?: string | null } | null;
  now?: Date;
  /** Route of a problem report (banner, History, Text details). */
  reportRoute: (reportId: string) => Route;
  /** The row's plan chips (Text details). */
  plan?: ReactNode;
  /** Current plan revision of the case (Text details). */
  planRevision?: number;
  /** Admin actions of a stage (Assign a new review…, Change final…), in its part's action row. */
  stageActions?: (stage: PanelStage) => ReactNode;
  /** Focus target when the card closes (asked at close time); default: the element focused on open. */
  returnFocus?: () => HTMLElement | null | undefined;
  /** A notice on top of the card (the page's "Discard your unsaved choice?" before a row switch). */
  notice?: ReactNode;
  /**
   * The row's lead steps that no part of the card offers (text changes, reports, Resolve…); the table row shows one button
   * only. Each sits where it acts (issue 332): "Decide on report…" in the report banner, the others in their part.
   */
  steps?: readonly CardStep[];
  /** The plan control of a step in its section header (Review On / Off, the annotation mode); planned texts only. */
  planControl?: (step: "review" | "annotation") => ReactNode;
}

/** The case's other texts on this page: each switches the card; texts outside the plan say so and offer "Add to plan…". */
function OtherLanguages({ row, rows, canManage, onOpenText, onChangePlan }: Pick<TextCardProps, "row" | "rows" | "canManage" | "onChangePlan"> & { onOpenText: (row: DocumentRowView) => void }): JSX.Element | null {
  const others = rows.filter(entry => entry.case_id === row.case_id && entry.language !== row.language);
  if (!others.length) return null;
  return <div className="text-card-languages">
    <span id="text-card-languages-label" className="text-card-plan-label">Other languages</span>
    <ul className="text-card-language-list" aria-labelledby="text-card-languages-label">
      {others.map(entry => <li key={entry.language} className="text-card-language">
        <Button size="sm" aria-label={`Show ${entry.case_id} ${entry.language}`} onClick={() => onOpenText(entry)}>
          <LanguageTag code={entry.language} />{entry.is_source && <span className="text-card-muted">source</span>}
        </Button>
        {!isActiveRow(entry) && <><span className="text-card-muted">not in plan</span>
          {canManage && <Button size="sm" aria-label={`Add to plan…, ${entry.case_id} ${entry.language}`} onClick={() => onChangePlan(entry)}>Add to plan…</Button>}</>}
      </li>)}
    </ul>
  </div>;
}

type RowQuestion = NonNullable<DocumentRowView["questions"]>[number];

/**
 * The notice of the row's open questions to the lead (issue 597): "Open question to the lead: <question>", who asked
 * and whether it pauses their task. A question that pauses carries the row's step "Answer question…"; one that does
 * not is no decision, and the notice links to it on Questions with the same words.
 */
export function questionNotice(questions: readonly RowQuestion[], now = new Date()): { title: string; text: string } {
  const pausing = questions.filter(question => question.active_hold_count > 0).length;
  if (questions.length === 1) {
    const [question] = questions;
    const asker = personLabel(question.reporter_label, !!question.reporter?.is_me, question.reporter);
    return {
      title: `Open question to the lead: ${question.title}`,
      text: `Asked by ${asker}, ${formatTime(question.created_at, { now })}. ${pausing ? "Their task is paused until you answer." : "Their task stays open."}`,
    };
  }
  return {
    title: `${questions.length} open questions to the lead`,
    text: pausing ? `${plural(pausing, "task")} paused until you answer.` : "Their tasks stay open.",
  };
}

/** What a lead's pause holds (the (?) of the "Paused by lead" banner). */
export const PAUSE_HELP = "Open tasks cannot be saved, also tasks assigned now. Submitted work and the final result are untouched.";

/** Banners above the path: open problem reports (with "Decide on report…"), open questions to the lead (with "Answer question…") and findings flagged "guidelines unclear" (X5). Each is a notice with its title and a button row. */
function Banners({ row, projectKey, query, reportRoute, onNavigate, steps, questionSteps, canManage, onChanged, onMessage, now }: Pick<TextCardProps, "row" | "projectKey" | "query" | "reportRoute" | "onNavigate" | "canManage" | "onChanged" | "onMessage" | "now"> & { steps: readonly CardStep[]; questionSteps: readonly CardStep[] }): JSX.Element | null {
  const id = useId();
  const pauseHelp = useHelp();
  const [releasing, setReleasing] = useState(false);
  const open = (row.problem_reports ?? []).filter(report => report.state === "open");
  // Issue 597: the one that pauses first, so the link names the question that holds the text up.
  const questions = (row.questions ?? []).filter(question => question.state === "open")
    .sort((a, b) => Number(b.active_hold_count > 0) - Number(a.active_hold_count > 0));
  const flagged = row.flagged_unclear ?? 0;
  const pause = row.lead_pause;
  if (!open.length && !questions.length && flagged <= 0 && !pause) return null;
  const notice = questions.length ? questionNotice(questions, now) : null;
  const name = `${row.case_id} ${row.language}`;
  const roundId = row.flagged_round_id;
  return <div className="text-card-banners">
    {/* Issue 464: who paused the text, when and why; "Release…" opens the bulk dialog for this text. */}
    {pause && <div className="text-card-banner" role="group" aria-labelledby={`${id}-pause`}>
      {/* What a pause holds is on demand behind the (?) (issue 556, rule 7), not a second paragraph above Release…. */}
      <p className="text-card-banner-title"><span id={`${id}-pause`}>Paused by lead</span> <HelpButton help={pauseHelp} topic="Paused by lead" /></p>
      <HelpText help={pauseHelp}><p>{PAUSE_HELP}</p></HelpText>
      <p className="text-card-banner-text">{leadPauseLine(pause)}</p>
      {canManage && <div className="text-card-actions"><Button size="sm" aria-label={`Release…, ${name}`} onClick={() => setReleasing(true)}>Release…</Button></div>}
      {releasing && <BulkPauseDialog projectKey={projectKey} action="release" rows={[{ case_id: row.case_id, language: row.language }]}
        onClose={() => setReleasing(false)} // The same message as the bulk action ("Released 1 text."), so the lead sees that it worked (review 2, F7 a).
        onApplied={result => { setReleasing(false); onMessage?.(pauseAppliedText(result)); onChanged(); }} />}
    </div>}
    {open.length > 0 && <div className="text-card-banner" role="group" aria-labelledby={`${id}-report`}>
      <p id={`${id}-report`} className="text-card-banner-title">{plural(open.length, "open problem report")}{open.length === 1 && `: ${open[0].title}`}</p>
      <div className="text-card-actions">
        <RouteLink route={reportRoute(open[0].report_id)} className="btn btn-secondary btn-sm" onNavigate={onNavigate} aria-label={`Open problem report, ${open[0].title}`}>Open</RouteLink>
        {steps.map(({ step, button }, index) => <span key={`${step.code}-${index}`} className="text-card-step">{button}</span>)}
      </div>
    </div>}
    {notice && <div className="text-card-banner" role="group" aria-labelledby={`${id}-question`}>
      <p id={`${id}-question`} className="text-card-banner-title">{notice.title}</p>
      <p className="text-card-banner-text text-card-muted">{notice.text}</p>
      <div className="text-card-actions">
        {questionSteps.length ? questionSteps.map(({ step, button }, index) => <span key={`${step.code}-${index}`} className="text-card-step">{button}</span>)
          : <RouteLink route={{ name: "projectQuestions", key: projectKey, question: questions[0].report_id }} className="btn btn-secondary btn-sm" onNavigate={onNavigate}
            aria-label={`Answer question…, ${questions[0].title}`}>Answer question…</RouteLink>}
      </div>
    </div>}
    {flagged > 0 && <div className="text-card-banner" role="group" aria-labelledby={`${id}-flagged`}>
      <p id={`${id}-flagged`} className="text-card-banner-title">{`${flagged === 1 ? "1 finding" : `${flagged} findings`} flagged: guidelines unclear`}</p>
      {roundId && <div className="text-card-actions"><RouteLink route={{ name: "projectConsolidation", key: projectKey, roundId, ...(row.flagged_group_id ? { group: row.flagged_group_id } : {}),
        ...(Object.keys(query).length ? { documents: query } : {}) }} className="btn btn-secondary btn-sm" onNavigate={onNavigate} aria-label={`Open flagged finding, ${name}`}>Open</RouteLink></div>}
    </div>}
  </div>;
}

/** The lead's steps of one part (issue 332): "Next step: Resolve rejected translation" and their buttons, at the top of the part. */
export function PartSteps({ steps, row }: { steps: readonly CardStep[]; row: Pick<DocumentRowView, "versions"> }): JSX.Element | null {
  const id = useId();
  if (!steps.length) return null;
  const labels = [...new Set(steps.map(({ step }) => rowStepLabel(step, row)))];
  return <div className="text-card-next text-card-steps" role="group" aria-labelledby={id}>
    <p id={id} className="text-card-next-label"><strong>{labels.length > 1 ? "Next steps:" : "Next step:"}</strong> {labels.join(", ")}</p>
    <div className="text-card-actions">{steps.map(({ step, button }, index) => <span key={`${step.code}-${index}`} className="text-card-step">{button}</span>)}</div>
  </div>;
}

/**
 * Where focus goes when a card action's opener is gone (issue 690: Remove… of the last person, Reassign… re-keys the
 * row, Assign review… replaces the next step, Upload a corrected text… refreshes the versions): the part's next step,
 * else the current part on the path, else the card itself.
 */
export function cardFocusTarget(card: HTMLElement): HTMLElement {
  return card.querySelector<HTMLElement>(".text-card-body .text-card-next :is(button, a[href])")
    ?? card.querySelector<HTMLElement>('.text-card-body [aria-current="step"]')
    ?? card;
}

export function TextCard(props: TextCardProps): JSX.Element {
  const { projectKey, row, query, view = "path", onSegment, onView, onStep, onClose, onNavigate, canManage, now = new Date() } = props;
  const sheet = useMediaQuery("(max-width: 699px)");
  const segments = cardSegments(row, now);
  // Each lead step sits where it acts (issue 332); the card opens on the part of the row's first lead step.
  const steps = props.steps ?? [];
  const placed = (place: StepPlace) => steps.filter(entry => stepPlace(row, entry.step) === place);
  const first = leadSteps(row)[0];
  const firstPlace = first && steps.some(({ step }) => step.code === first.code && step.assignment_id === first.assignment_id && step.document_id === first.document_id)
    ? stepPlace(row, first) : null;
  const segment = props.segment ?? defaultSegment(segments, firstPlace === "report" || firstPlace === "question" ? null : firstPlace);
  const submissions = useRowSubmissions(projectKey, row.case_id, row.language, true);
  const list = submissions.data?.submissions ?? null;

  // A refreshed rows page with new activity on the row reloads its submissions. A pause or its release is no work on
  // the text and leaves the activity time alone, but adds a History line: it reloads them too, as does an addition to
  // the reason of a correction request (issue 483).
  const additions = row.work.reduce((count, item) => count + (item.correction_request?.additions?.length ?? 0), 0);
  const activity = `${row.last_activity_at ?? ""}|${row.lead_pause?.paused_at ?? ""}|${additions}`;
  const seenActivity = useRef(activity);
  const { reload } = submissions;
  useEffect(() => {
    if (seenActivity.current === activity) return;
    seenActivity.current = activity;
    reload();
  }, [activity, reload]);

  // Only while the card is the topmost dialog (not under "Remove assignment?" or the assign dialog).
  const nav = useRef<HTMLDivElement>(null);
  useShortcut(["j", "k"], event => {
    const card = nav.current?.closest<HTMLElement>('[role="dialog"]');
    if (!card || !isTopDialog(card)) return false;
    onStep(event.key.toLowerCase() === "j" ? 1 : -1);
  },
    { scope: "dialog", group: "Documents", description: "Next / previous text in the text card" });

  // Issue 690: the refreshed row can drop the button that had focus (its dialog is closed by then); focus stays in
  // the card instead of falling to the page. A last resort: it waits for the focus moves of the actions themselves
  // (a plan chip's, a removal's next person), which run in a timeout of their own.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const card = nav.current?.closest<HTMLElement>('[role="dialog"]');
      const active = document.activeElement;
      if (!card || !isTopDialog(card) || (active && active !== document.body)) return;
      cardFocusTarget(card).focus();
    }, 50);
    return () => window.clearTimeout(timer);
  }, [row]);

  // Issue 690: History, Details and Back start at the top of the card's scrolling body, with their heading and Back.
  const shownView = useRef(view);
  useLayoutEffect(() => {
    if (shownView.current === view) return;
    shownView.current = view;
    const scroller = nav.current?.closest<HTMLElement>(".ui-dialog-body");
    if (scroller) scroller.scrollTop = 0;
  }, [view]);

  const warning = versionWarning(row);
  // Texts outside the plan get "Add to plan…" (the dialog), planned ones edit each step in place.
  const plannable = canManage && isActiveRow(row);
  const heading = <span className="text-card-heading">
    {row.case_id} <LanguageTag code={row.language} />{warning && <>{" "}<span className="text-card-version">{warning}</span></>}
  </span>;
  // "Open text": the text view, with the proposals layer shown when the text has tool proposals.
  const proposals = row.proposal_count ?? row.annotation_mode?.proposal_count ?? 0;
  const openText = <RouteLink route={textViewRoute(projectKey, row.case_id, row.open.document_id, query, proposals > 0 ? { show: "proposals" } : {})} onNavigate={onNavigate}
    className="btn btn-secondary btn-sm text-card-open-text" aria-label={`Open text, ${row.case_id} ${row.language}`}>Open text</RouteLink>;
  // History and Details name themselves with a level-3 heading next to Back (issue 335).
  const viewHead = (title: string) => <div className="text-card-view-head">
    <Button size="sm" onClick={() => onView("path")}>Back</Button>
    <h3 className="text-card-view-title">{title}</h3>
  </div>;

  let body: ReactNode;
  if (view === "history") {
    body = <div className="text-card-view">
      {viewHead("History")}
      <RowActivity row={row} projectKey={projectKey} submissions={list} changes={submissions.data?.changes} reportRoute={props.reportRoute} onNavigate={onNavigate} me={props.me?.pseudonym ?? null} now={now} />
    </div>;
  } else if (view === "details") {
    body = <div className="text-card-view">
      {viewHead("Details")}
      <TextDetails row={row} data={submissions.data} plan={props.plan} planRevision={props.planRevision} reportRoute={props.reportRoute} onRoute={onNavigate} members={props.textVersionTools?.members} now={now} />
    </div>;
  } else {
    // Row-keyed parts drop their busy/error state on ‹ ›; the finalization part is not keyed, so the decision
    // block's "saved, next" message survives its automatic move to the next row.
    const languages = props.onOpenText ? <OtherLanguages row={row} rows={props.rows} canManage={canManage} onOpenText={props.onOpenText} onChangePlan={props.onChangePlan} /> : null;
    const partProps = (place: SegmentId, stage: PanelStage) => ({ steps: <PartSteps steps={placed(place)} row={row} />, actions: props.stageActions?.(stage) });
    body = <>
      {/* The sheet's "Open text" shares its line with Other languages (issue 332). */}
      {sheet && <div className="text-card-topline">{openText}{languages}</div>}
      <Banners {...props} steps={placed("report")} questionSteps={placed("question")} />
      {!sheet && languages}
      <StagePath segments={segments} current={segment} onSelect={id => onSegment(id as SegmentId)} />
      {!isActiveRow(row) && <div className="text-card-not-planned">
        <p>This text is not worked on.</p>
        {canManage && <Button variant="primary" size="sm" onClick={() => props.onChangePlan(row)}>Add to plan…</Button>}
      </div>}
      {segment === "translation" && <TranslationPart key={rowKeyOf(row)} row={row} projectKey={projectKey} query={query} canManage={canManage}
        onAssign={props.onAssign} onNavigate={onNavigate} onChanged={props.onChanged} textVersionTools={props.textVersionTools} now={now}
        planControl={plannable ? props.planControl?.("review") : undefined} {...partProps("translation", "review")} />}
      {segment === "annotation" && <AnnotationPart key={rowKeyOf(row)} row={row} projectKey={projectKey} query={query} submissions={list} changes={submissions.data?.changes} canManage={canManage}
        onAssign={props.onAssign} onNavigate={onNavigate} onChanged={props.onChanged} tools={props.textVersionTools} now={now}
        planControl={plannable ? props.planControl?.("annotation") : undefined} {...partProps("annotation", "annotation")} />}
      {segment === "finalization" && <FinalizationPart row={row} projectKey={projectKey} query={query} decision={props.decision} onNavigate={onNavigate} now={now}
        canManage={canManage} tools={props.textVersionTools} onChanged={props.onChanged} {...partProps("finalization", "final")} />}
    </>;
  }

  // The sheet's header has room for ‹ › only: "Open text" leads the body there (on the path beside Other languages).
  body = <>{props.notice}{sheet && view !== "path" && <div className="text-card-topline">{openText}</div>}{body}</>;
  return <Dialog open title={`${row.case_id} ${row.language}`} heading={heading} variant="center" size="lg" closeOnBackdrop onClose={onClose} returnFocus={props.returnFocus}
    className={sheet ? "text-card text-card--sheet" : "text-card"}>
    <div ref={nav} className="text-card-nav">
      {!sheet && openText}
      <IconButton label="Previous text" icon={<IconChevronLeft />} variant="quiet" size="sm" aria-keyshortcuts="K" onClick={() => onStep(-1)} />
      <IconButton label="Next text" icon={<IconChevronRight />} variant="quiet" size="sm" aria-keyshortcuts="J" onClick={() => onStep(1)} />
    </div>
    <div className="text-card-body">{body}</div>
    {view === "path" && <CardFooter historyCount={list ? historyLines(row, list, { now, changes: submissions.data?.changes }).length : null}
      onHistory={() => onView("history")} onDetails={() => onView("details")} />}
  </Dialog>;
}
