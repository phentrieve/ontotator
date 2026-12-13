import { useEffect, useRef, useState } from "react";
import { api, type TechnicalReportStatus, type TechnicalReportView } from "../api/client";
import { ErrorNotice } from "../admin/ErrorNotice";
import { taskLabels } from "../app/labels";
import { formatTime } from "../app/submissionLabels";
import { personLabel, taskText } from "../app/identity";
import { annotationTaskName } from "../editor/modes";
import { Button, EmptyState, InlineMessage, Select, StatusBadge, Toolbar } from "../ui";
import "./reports.css";

/** Sent after a report changed status: the navigation's open count reloads. */
export const TECHNICAL_REPORTS_CHANGED = "ontotator:technical-reports-changed";

type Filter = TechnicalReportStatus | "all";
const FILTERS: { value: Filter; label: string }[] = [
  { value: "open", label: "Open" }, { value: "done", label: "Done" }, { value: "all", label: "All" },
];
const STATUS_LABEL: Record<TechnicalReportStatus, string> = { open: "Open", done: "Done" };

/** The context rows of a report, in the order an administrator reads them. */
export function reportFacts(report: TechnicalReportView): [string, string][] {
  const task = report.task;
  const facts: [string, string][] = [
    ["Sent", formatTime(report.created_at)],
    ["By", `${personLabel(report.reporter)}, ${report.reporter_username}`],
    ...(task ? [
      ["Task", task.task === "annotate" ? annotationTaskName(task.annotation_mode) : taskLabels[task.task]],
      ["Project", task.project_key],
      ["Text", taskText(task)],
    ] satisfies [string, string][] : []),
    // A practice project is private: no project or text, and only the reporter opens the address.
    ...(report.practice ? [["Task", "A practice task (invented text; only the reporter can open it)"]] satisfies [string, string][] : []),
    ["App version", report.app_revision ? `${report.app_version} (commit ${report.app_revision.slice(0, 7)})` : report.app_version],
  ];
  if (report.route) facts.push(["Screen", report.route]);
  if (report.user_agent) facts.push(["Browser", report.user_agent]);
  if (report.viewport) facts.push(["Window size", report.viewport]);
  if (report.last_error_status !== null || report.last_error_code) {
    const what = [report.last_error_code, report.last_error_status ? `HTTP ${report.last_error_status}` : "no answer"].filter(Boolean).join(", ");
    facts.push(["Last error", report.last_error_at ? `${what}, ${formatTime(report.last_error_at)}` : what]);
  }
  if (report.crash_message) facts.push(["Error message", report.crash_message]);
  if (report.closed_at) facts.push(["Done", `${formatTime(report.closed_at)}${report.closed_by ? `, ${report.closed_by}` : ""}`]);
  return facts;
}

/** Plain text of a report, to paste into an issue by hand. */
export function reportText(report: TechnicalReportView): string {
  return [`${report.reference} (${STATUS_LABEL[report.status]})`, "", report.description, "",
    ...reportFacts(report).map(([label, value]) => `${label}: ${value}`)].join("\n");
}

const PAGE_SIZE = 200;

/** Administration › Technical reports: what users reported, open or done. */
export function TechnicalReportsPage(): JSX.Element {
  const [filter, setFilter] = useState<Filter>("open");
  const [page, setPage] = useState<{ items: TechnicalReportView[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadError, setLoadError] = useState<unknown>();
  const [actionError, setActionError] = useState<unknown>();
  const [busy, setBusy] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Bumped by "Refresh reports"; a change of filter or refresh loads the list again.
  const [refresh, setRefresh] = useState(0);
  const generation = useRef(0);

  useEffect(() => {
    let active = true;
    const epoch = ++generation.current;
    setLoading(true); setLoadingMore(false); setLoadError(undefined);
    const status = filter === "all" ? undefined : filter;
    api.adminListTechnicalReportsPage(status, { limit: PAGE_SIZE, offset: 0 }).then(
      result => {
        if (!active || epoch !== generation.current) return;
        setPage({ items: result.items, total: result.total ?? result.items.length });
        // Keep the shell's open-reports badge in sync after loading and after "Refresh reports" (issue 727).
        window.dispatchEvent(new Event(TECHNICAL_REPORTS_CHANGED));
      },
      error => { if (active && epoch === generation.current) setLoadError(error); },
    ).finally(() => { if (active && epoch === generation.current) setLoading(false); });
    return () => { active = false; };
  }, [filter, refresh]);

  const loadMore = async () => {
    if (!page || loading || loadingMore) return;
    const epoch = generation.current;
    setLoadingMore(true); setActionError(undefined);
    const status = filter === "all" ? undefined : filter;
    try {
      const next = await api.adminListTechnicalReportsPage(status, { limit: PAGE_SIZE, offset: page.items.length });
      if (epoch !== generation.current) return;
      setPage(current => {
        if (!current) return { items: next.items, total: next.total ?? next.items.length };
        const merged = [...current.items, ...next.items.filter(item => !current.items.some(seen => seen.id === item.id))];
        const total = next.items.length < PAGE_SIZE ? merged.length : (next.total ?? Math.max(current.total, merged.length));
        return { items: merged, total };
      });
    } catch (error) {
      if (epoch === generation.current) setActionError(error);
    } finally {
      if (epoch === generation.current) setLoadingMore(false);
    }
  };

  const setStatus = async (report: TechnicalReportView, status: TechnicalReportStatus) => {
    if (busy !== null) return;
    const epoch = generation.current;
    setBusy(report.id); setActionError(undefined); setNotice(null);
    try {
      const updated = await api.adminSetTechnicalReportStatus(report.id, status);
      if (epoch !== generation.current) return;
      setNotice(status === "done" ? `${updated.reference} is marked as done.` : `${updated.reference} is open again.`);
      // The report leaves a filtered list; "All" shows it with its new status.
      setPage(current => {
        if (!current) return current;
        const items = filter === "all"
          ? current.items.map(item => item.id === updated.id ? updated : item)
          : current.items.filter(item => item.id !== updated.id);
        const total = filter === "all" ? current.total : Math.max(items.length, current.total - 1);
        return { items, total };
      });
      window.dispatchEvent(new Event(TECHNICAL_REPORTS_CHANGED));
    } catch (error) {
      if (epoch === generation.current) setActionError(error);
    } finally {
      if (epoch === generation.current) setBusy(null);
    }
  };

  const copy = async (report: TechnicalReportView) => {
    setActionError(undefined); setNotice(null);
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard access is unavailable.");
      await navigator.clipboard.writeText(reportText(report));
      setNotice(`Copied ${report.reference}.`);
    } catch (error) {
      setActionError(error);
    }
  };

  const reports = page?.items ?? null;
  const total = page?.total ?? null;
  const hasMore = !!reports && total !== null && reports.length < total;
  return <div className="density-compact">
    <section className="detail-section">
      <h1>Technical reports</h1>
      <p>Users report errors, screens that do not load, crashes and general feedback here. Reports stay inside Ontotator. To open an issue, copy a report by hand and leave out clinical content.</p>
      <Toolbar label="Report filters" className="technical-report-filters">
        <Select id="technical-report-filter" label="Show" value={filter} onChange={event => { setNotice(null); setFilter(event.target.value as Filter); }}>
          {FILTERS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </Select>
        <Button disabled={loading} onClick={() => { setNotice(null); setRefresh(value => value + 1); }}>Refresh reports</Button>
      </Toolbar>
      {loading && <InlineMessage tone="info">Loading reports…</InlineMessage>}
      {loadError !== undefined && <ErrorNotice error={loadError} />}
      {actionError !== undefined && <ErrorNotice error={actionError} />}
      {notice && <InlineMessage tone="success">{notice}</InlineMessage>}
      {reports && reports.length === 0 && <EmptyState title={filter === "open" ? "No open reports." : filter === "done" ? "No reports marked as done." : "No reports yet."} />}
      {reports && reports.length > 0 && <>
        <ul className="technical-report-list" aria-label="Technical reports">
          {reports.map(report => <li key={report.id}>
            <article className="technical-report-card" aria-labelledby={`technical-report-${report.id}`}>
              <h2 id={`technical-report-${report.id}`}>
                <span>{report.reference}</span>
                <span className="visually-hidden">{" · "}</span>
                <StatusBadge tone={report.status === "open" ? "warning" : "success"}>{STATUS_LABEL[report.status]}</StatusBadge>
              </h2>
              <p className="technical-report-description">{report.description}</p>
              <dl className="technical-report-facts">{reportFacts(report).map(([label, value]) => <div key={label}>
                <dt>{label}</dt><dd>{value}</dd>
              </div>)}</dl>
              <Toolbar label={`Actions for ${report.reference}`}>
                {report.status === "open"
                  ? <Button variant="primary" size="sm" disabled={busy !== null} onClick={() => { void setStatus(report, "done"); }}>Mark as done</Button>
                  : <Button size="sm" disabled={busy !== null} onClick={() => { void setStatus(report, "open"); }}>Reopen</Button>}
                <Button size="sm" onClick={() => { void copy(report); }}>Copy report</Button>
              </Toolbar>
            </article>
          </li>)}
        </ul>
        {hasMore && <div className="data-table-more">
          <span>The first {reports.length} of {total} reports are shown.</span>{" "}
          <Button size="sm" loading={loadingMore} disabled={loading} onClick={() => { void loadMore(); }}>Load more</Button>
        </div>}
      </>}
    </section>
  </div>;
}
