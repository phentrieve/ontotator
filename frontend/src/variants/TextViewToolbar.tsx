import type { MouseEvent, ReactNode } from 'react';
import { routeHref, type ProjectDocumentsQuery, type Route } from '../app/router';
import { LanguageTag } from '../ui';
import { onSpaceActivate } from '../ui/spaceActivates';

export interface TextViewToolbarProps {
  projectKey: string; caseId: string; language: string;
  documents?: ProjectDocumentsQuery;
  /** The task the reader came from (e.g. Versions in the editor): offers "Back to task". */
  backToTask?: number;
  onNavigate: (route: Route) => void;
  /** The reader leads the project: the text card is on the Documents page, which only leads open (issue 470). Default true. */
  canManage?: boolean;
  /** Version and Show selects, Compare and further actions, in reading order. */
  children: ReactNode;
}

/** The text view's one toolbar (spec §4): Back to task or Documents, case id with language, the selects, Compare, Text card (Documents and Text card for leads only). */
export function TextViewToolbar({ projectKey, caseId, language, documents, backToTask, onNavigate, canManage = true, children }: TextViewToolbarProps): JSX.Element {
  const link = (route: Route, text: ReactNode, className = 'btn btn-secondary btn-sm') => <a className={className} href={routeHref(route)} onKeyDown={onSpaceActivate} onClick={(event: MouseEvent) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); onNavigate(route);
  }}>{text}</a>;
  return <div className="case-toolbar text-view-toolbar" role="group" aria-label="Text view">
    {/* Issue 547, U4-07: Documents is for leads only, so the way back there is too, like the Text card. */}
    {backToTask !== undefined
      ? link({ name: 'task', assignmentId: backToTask }, <><span aria-hidden="true">‹ </span>Back to task</>, 'btn btn-quiet btn-sm')
      : canManage && link({ name: 'projectDocuments', key: projectKey, ...documents }, <><span aria-hidden="true">‹ </span>Documents</>, 'btn btn-quiet btn-sm')}
    <h1 className="case-title">{caseId}</h1>
    <LanguageTag code={language} />
    {children}
    {canManage && link({ name: 'projectDocuments', key: projectKey, ...documents, panel: `${caseId}:${language}` }, 'Text card')}
  </div>;
}
