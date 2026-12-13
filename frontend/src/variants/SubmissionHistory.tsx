import { currentGuidelineRef, type GuidelineRef } from '../guidelines/versionName';
import { useEffect, useState } from 'react';
import { api, type FinalSelectionSummary, type RowRoundView, type RowSubmissionView, type SubmissionHistorySummary } from '../api/client';
import type { ProjectDocumentsQuery, Route } from '../app/router';
import { ErrorNotice } from '../admin/ErrorNotice';
import { SubmissionsTable } from '../documents/SubmissionsTable';
import { Button, Dialog, InlineMessage } from '../ui';
import { refKey } from './versionState';

export interface SubmissionHistoryProps {
  projectKey: string; caseId: string; documentId: string; language: string;
  /** Version of the current text; labels the own submissions of non-leads. */
  version: number;
  username: string;
  /** Leads read every submission of the row with its Final marker; others only their own submissions. */
  canManage: boolean;
  onNavigate: (route: Route) => void;
  /** Documents query kept on the View links (back link of the case viewer). */
  documents?: ProjectDocumentsQuery;
  /** Originating task kept on the View links so "Back to task" survives opening a historical submission. */
  backToTask?: number;
}

/** Issue 470: a consolidator who is not the lead also sees the submissions they consolidate, which the viewer does not open for them. */
export const OTHERS_INTRO = 'Submitted results for this text version: your own and the submissions you consolidate. Results are read-only. Choose one of your own rounds to open it in the viewer; read the other submissions on the consolidation screen.';

interface HistoryData { rows: RowSubmissionView[]; rounds: RowRoundView[]; final: FinalSelectionSummary | null; parallel: boolean; guidelineCurrent: GuidelineRef | null }

/** A submission from the per-document history (non-leads): the reader's own and, for a consolidator, the submissions of
 *  their round (issue 470); the finding count comes from its detail. `latest`: the newest of its round (null without a round). */
function ownRow(row: SubmissionHistorySummary, version: number, findings: number, latest: boolean | null): RowSubmissionView {
  const correction = row.editorial_correction;
  return {
    submission_id: row.submission_id, document_id: row.document_id, version, chain_name: null, author_label: row.author_label,
    // Issue 547, U4-07: the round number and kind come from the server, by the rule of the lead's table.
    is_me: !!row.is_me, recorded_at: row.created_at, mode: row.mode, kind: row.kind ?? (row.mode === 'review' ? 'consolidation' : row.mode === 'proposal_check' ? 'proposal_check' : 'annotation'),
    round_id: row.round_id ?? null, round_ordinal: row.round_ordinal ?? null, round_state: null, is_latest_in_round: latest, finding_count: findings,
    guideline_version: row.guideline_version ?? null, guideline_label: row.guideline_label ?? null, guideline_withdrawn: row.guideline_withdrawn,
    proposals_seen_before: row.proposals_seen_before ?? null, proposals_seen_at: row.proposals_seen_at ?? null,
    // Issue 688: a lead's editorial correction of this submission.
    editorial_correction: correction ? { ...correction, corrected_by: null } : null,
  };
}

/**
 * The history oldest first (the server lists it newest first; a lead's corrected copies share the time the person
 * submitted, so equal times keep their order), each round's newest submission marked latest.
 */
export function ownRows(summaries: readonly SubmissionHistorySummary[], version: number, findings: readonly number[]): RowSubmissionView[] {
  const oldestFirst = summaries.map((row, index) => ({ row, findings: findings[index] })).reverse();
  const newest = new Map<string, string>();
  for (const { row } of oldestFirst) if (row.round_id) newest.set(row.round_id, row.submission_id);
  return oldestFirst.map(({ row, findings: count }) =>
    ownRow(row, version, count, row.round_id ? newest.get(row.round_id) === row.submission_id : null));
}

/** Version in force for the "(current: v3)" label; a failed read only drops the comparison. */
const currentGuideline = (projectKey: string): Promise<GuidelineRef | null> =>
  api.listGuidelines(projectKey).then(listing => currentGuidelineRef(listing), () => null);

async function loadLead(projectKey: string, caseId: string, language: string): Promise<HistoryData> {
  const [data, page, guidelineCurrent] = await Promise.all([api.getRowSubmissions(projectKey, caseId, language), api.listDocumentRows(projectKey, { case: caseId, language }), currentGuideline(projectKey)]);
  const row = page.groups.flatMap(group => group.rows).find(item => item.case_id === caseId && item.language === language);
  return { rows: data.submissions, rounds: data.rounds, final: row?.final ?? null, parallel: row?.parallel_roots ?? false, guidelineCurrent };
}

async function loadOwn(projectKey: string, documentId: string, version: number): Promise<HistoryData> {
  const guidelineCurrent = currentGuideline(projectKey);
  const summaries = (await api.listSubmissionHistory(projectKey, documentId)).filter(row => row.document_id === documentId);
  const details = await Promise.all(summaries.map(row => api.getSubmissionHistory(projectKey, documentId, row.submission_id)));
  return { rows: ownRows(summaries, version, details.map(detail => detail.annotations.length)), rounds: [], final: null, parallel: false, guidelineCurrent: await guidelineCurrent };
}

/**
 * Read-only submission history of the case viewer: the Documents submissions table without
 * selection or consolidation actions. View opens a submission in the viewer.
 * Identity keys discard protected data immediately on account, document or role replacement.
 */
export function SubmissionHistory({ projectKey, caseId, documentId, language, version, username, canManage, onNavigate, documents, backToTask }: SubmissionHistoryProps): JSX.Element {
  const identity = JSON.stringify([projectKey, caseId, documentId, language, version, username, canManage]);
  const [opened, setOpened] = useState<string | null>(null);
  const open = opened === identity;
  const [retry, setRetry] = useState(0);
  const requestIdentity = JSON.stringify([identity, retry]);
  const [history, setHistory] = useState<{ identity: string; data?: HistoryData; error?: unknown } | null>(null);
  const current = open && history?.identity === requestIdentity ? history : null;
  useEffect(() => {
    if (!open) return;
    let active = true;
    (canManage ? loadLead(projectKey, caseId, language) : loadOwn(projectKey, documentId, version)).then(
      data => { if (active) setHistory({ identity: requestIdentity, data }); },
      error => { if (active) setHistory({ identity: requestIdentity, error }); },
    );
    return () => { active = false; };
  }, [open, requestIdentity]);
  // Issue 470: a non-lead opens only their own submissions in the viewer; another person's row is text, not a link.
  const viewRoute = (row: RowSubmissionView): Route | null => !canManage && !row.is_me ? null : {
    name: 'projectCase', key: projectKey, caseId, variant: row.document_id,
    annotations: refKey({ kind: canManage ? 'submission' : 'own', id: row.submission_id }),
    ...(backToTask !== undefined ? { task: backToTask } : {}),
    ...(documents ? { documents } : {}),
  };
  const others = !canManage && !!current?.data?.rows.some(row => !row.is_me);
  const close = () => setOpened(null);
  return <>
    <Button size="sm" onClick={() => { setRetry(value => value + 1); setOpened(identity); }}>Submissions</Button>
    <Dialog open={open} title="Submission history" size="lg" onClose={close} footer={<Button onClick={close}>Close</Button>}>
      <p>{canManage ? 'Submitted results of this text in all versions. Results are read-only; choose a round to open it in the viewer.'
        : others ? OTHERS_INTRO
        : 'Your submitted results for this text version. Results are read-only; choose a round to open it in the viewer.'}</p>
      {current?.error ? <><ErrorNotice error={current.error} /><Button onClick={() => setRetry(value => value + 1)}>Retry submissions</Button></>
        : !current?.data ? <InlineMessage tone="info">Loading submissions...</InlineMessage>
        : <SubmissionsTable rows={current.data.rows} rounds={current.data.rounds} final={current.data.final} parallel={current.data.parallel}
          showFinalColumn={canManage} language={language} caseId={caseId} viewRoute={viewRoute} label="Submission history" guidelineCurrent={current.data.guidelineCurrent}
          onNavigate={route => { close(); onNavigate(route); }} />}
    </Dialog>
  </>;
}
