import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type CurrentUser, type OwnTechnicalReportView, type TechnicalReportView } from "../src/api/client";
import { lastApiError, resetLastApiError } from "../src/api/lastError";
import { CaseErrorBoundary } from "../src/app/ErrorBoundary";
import { Shell } from "../src/app/Shell";
import { TechnicalReportDialog } from "../src/reports/TechnicalReportDialog";
import { reportFacts, reportText, TECHNICAL_REPORTS_CHANGED, TechnicalReportsPage } from "../src/reports/TechnicalReportsPage";
import { reportContext, TECHNICAL_REPORT_SENT } from "../src/reports/technicalReport";
import { TechnicalReportsSection } from "../src/me/TechnicalReportsSection";

const receipt = { id: 12, reference: "TR-12", created_at: "2026-11-01T10:00:00Z" };
const jsonResponse = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const report = (extra: Partial<TechnicalReportView> = {}): TechnicalReportView => ({
  id: 12, reference: "TR-12", status: "open", description: "The page stays blank.", created_at: "2026-11-01T10:00:00Z",
  reporter: { pseudonym: "ann-0004", display_name: "Ann", is_me: false }, reporter_username: "ann",
  app_version: "0.6.1", app_revision: "cc65cea5558f85384f92c6bfb07a15f5a3fabe2b", route: "#/projects/p/documents", task: null, practice: false,
  user_agent: "TestBrowser/1.0", viewport: "1280x800", last_error_status: 500, last_error_code: "PROJECT_BUSY",
  last_error_at: "2026-11-01T09:59:00Z", crash_message: null, closed_at: null, closed_by: null, ...extra,
});

beforeEach(() => { resetLastApiError(); window.history.replaceState(null, "", "#/projects/p/documents?q=secret"); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); window.history.replaceState(null, "", "/"); });

describe("last API error", () => {
  it("keeps the status, code and time of a refused request in memory", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(503, { code: "PROJECT_BUSY", details: "busy" }));
    await expect(api.listProjects()).rejects.toBeDefined();
    expect(lastApiError()).toMatchObject({ status: 503, code: "PROJECT_BUSY" });
  });

  it("records a lost connection, and a failed report never replaces the error it reports", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(api.listProjects()).rejects.toBeDefined();
    expect(lastApiError()).toMatchObject({ status: 0, code: "NETWORK_ERROR" });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(500, { code: "INTERNAL" }));
    await expect(api.sendTechnicalReport({ request_id: "r", description: "x" })).rejects.toBeDefined();
    expect(lastApiError()).toMatchObject({ status: 0, code: "NETWORK_ERROR" });
  });
});

describe("report context", () => {
  it("adds the screen without its query, the window size and the crash message", () => {
    const context = reportContext("TypeError: x is undefined");
    expect(context.route).toBe("#/projects/p/documents");
    expect(context.viewport).toMatch(/^\d+x\d+$/);
    expect(context.crash_message).toBe("TypeError: x is undefined");
    expect(context.last_api_error).toBeUndefined();
  });
});

describe("Report a technical problem", () => {
  it("sends the description with the context and shows the reference", async () => {
    const send = vi.spyOn(api, "sendTechnicalReport").mockResolvedValue(receipt);
    const onClose = vi.fn();
    render(<TechnicalReportDialog onClose={onClose} />);
    const input = userEvent.setup();
    expect(screen.getByText(/Your task is not paused/)).toBeDefined();
    await input.click(screen.getByRole("button", { name: "Send report" }));
    expect(screen.getByText("Describe what happened.")).toBeDefined();
    expect(send).not.toHaveBeenCalled();
    await input.type(screen.getByLabelText("What happened? (required)"), "  The list does not load. ");
    await input.click(screen.getByRole("button", { name: "Send report" }));
    expect(await screen.findByText("Sent as TR-12.")).toBeDefined();
    // Issue 269: the receipt links to Profile › My technical reports.
    expect(screen.getByRole("link", { name: "See my reports" }).getAttribute("href")).toBe("#/me?section=technical-reports");
    const body = send.mock.calls[0][0];
    expect(body.description).toBe("The list does not load.");
    expect(body.context?.route).toBe("#/projects/p/documents");
    expect(body.request_id).toBeTruthy();
    await input.click(screen.getAllByRole("button", { name: "Close" }).at(-1)!);
    expect(onClose).toHaveBeenCalled();
  });

  it("explains a refused report and keeps the text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(429, { code: "TECHNICAL_REPORT_LIMIT", details: "raw" }));
    render(<TechnicalReportDialog onClose={vi.fn()} />);
    const input = userEvent.setup();
    await input.type(screen.getByLabelText("What happened? (required)"), "Again");
    await input.click(screen.getByRole("button", { name: "Send report" }));
    expect(await screen.findByText("You sent many reports in the last hour. Try again later.")).toBeDefined();
    expect((screen.getByLabelText("What happened? (required)") as HTMLTextAreaElement).value).toBe("Again");
  });

  it("is offered on the crash screen with the error message as context", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const send = vi.spyOn(api, "sendTechnicalReport").mockResolvedValue(receipt);
    const Broken = (): JSX.Element => { throw new TypeError("Cannot read properties of undefined"); };
    render(<CaseErrorBoundary onBackToDashboard={vi.fn()}><Broken /></CaseErrorBoundary>);
    const input = userEvent.setup();
    await input.click(screen.getByRole("button", { name: "Report a technical problem…" }));
    const dialog = screen.getByRole("dialog", { name: "Report a technical problem" });
    expect(within(dialog).getByText("Error message: TypeError: Cannot read properties of undefined")).toBeDefined();
    // The user's text stays empty: the error goes into the context only.
    expect((within(dialog).getByLabelText("What happened? (required)") as HTMLTextAreaElement).value).toBe("");
    await input.type(within(dialog).getByLabelText("What happened? (required)"), "Opened a task");
    await input.click(within(dialog).getByRole("button", { name: "Send report" }));
    await screen.findByText("Sent as TR-12.");
    // The app around the crash screen is broken: no link into it.
    expect(screen.queryByRole("link", { name: "See my reports" })).toBeNull();
    expect(send.mock.calls[0][0].context?.crash_message).toBe("TypeError: Cannot read properties of undefined");
    expect(send.mock.calls[0][0].description).toBe("Opened a task");
  });
});

describe("My reports link in the dialog (issue 269)", () => {
  it("closes the dialog on the way to Profile, but not over typed text", async () => {
    const close = vi.fn();
    render(<TechnicalReportDialog onClose={close} />);
    const input = userEvent.setup();
    const link = screen.getByRole("link", { name: "My reports" });
    expect(link.getAttribute("href")).toBe("#/me?section=technical-reports");
    await input.type(screen.getByLabelText("What happened? (required)"), "Half a sentence");
    await input.click(link);
    expect(close).not.toHaveBeenCalled();
    expect(screen.getByText("Send or cancel this report first.")).toBeDefined();
    expect(window.location.hash).toBe("#/projects/p/documents?q=secret");
    await input.clear(screen.getByLabelText("What happened? (required)"));
    await input.click(link);
    expect(close).toHaveBeenCalledTimes(1);
    expect(window.location.hash).toBe("#/me?section=technical-reports");
  });
});

describe("Profile › My technical reports (issue 269)", () => {
  const own = (extra: Partial<OwnTechnicalReportView> = {}): OwnTechnicalReportView => ({
    id: 12, reference: "TR-12", status: "open", description: "Export hangs at 90 %", created_at: "2026-11-12T10:00:00Z", ...extra,
  });

  it("lists the own reports with their status and reloads after a report was sent", async () => {
    const list = vi.spyOn(api, "listMyTechnicalReports").mockResolvedValue([
      own(), own({ id: 7, reference: "TR-7", status: "done", description: "Tree does not load", created_at: "2026-11-02T10:00:00Z" }),
    ]);
    render(<TechnicalReportsSection />);
    const table = await screen.findByRole("table", { name: "My technical reports" });
    const rows = within(table).getAllByRole("row");
    expect(within(rows[0]).getAllByRole("columnheader").map(cell => cell.textContent)).toEqual(["Ref.", "Sent", "What happened", "Status"]);
    expect(rows[1].textContent).toContain("TR-12");
    expect(rows[1].textContent).toContain("Export hangs at 90 %");
    expect(within(rows[1]).getByText("Open")).toBeDefined();
    expect(within(rows[2]).getByText("Done")).toBeDefined();
    act(() => { window.dispatchEvent(new Event(TECHNICAL_REPORT_SENT)); });
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
  });

  it("offers older reports when the page is full and appends them without duplicates", async () => {
    const page = Array.from({ length: 100 }, (_, index) => own({ id: 200 - index, reference: `TR-${200 - index}` }));
    const list = vi.spyOn(api, "listMyTechnicalReports").mockResolvedValueOnce(page)
      .mockResolvedValueOnce([own({ id: 101, reference: "TR-101" }), own({ id: 100, reference: "TR-100" }), own({ id: 99, reference: "TR-99" })]);
    render(<TechnicalReportsSection />);
    expect(await screen.findByText("Showing your newest 100 reports.")).toBeDefined();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show older reports" }));
    await screen.findByText("TR-99");
    expect(list).toHaveBeenLastCalledWith(100);
    expect(screen.getAllByText("TR-101")).toHaveLength(1);
    expect(within(screen.getByRole("table", { name: "My technical reports" })).getAllByRole("row")).toHaveLength(103);
    expect(screen.queryByRole("button", { name: "Show older reports" })).toBeNull();
  });

  it("requests one page and scrolls into view when the dialog's link is followed on the same address", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => jsonResponse(200, []));
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    try {
      render(<><TechnicalReportsSection /><TechnicalReportDialog onClose={vi.fn()} /></>);
      await screen.findByText("You have not reported a technical problem.");
      expect(String(fetchSpy.mock.calls[0][0])).toContain("/api/v1/me/technical-reports?limit=100&offset=0");
      expect(scroll).not.toHaveBeenCalled();
      await userEvent.setup().click(screen.getByRole("link", { name: "My reports" }));
      expect(scroll).toHaveBeenCalledWith({ block: "start" });
      expect(scroll.mock.contexts[0]).toBe(screen.getByRole("region", { name: "My technical reports" }));
    } finally { delete (Element.prototype as Partial<Element>).scrollIntoView; }
  });

  it("folds a long text behind its first line and says when there is nothing", async () => {
    vi.spyOn(api, "listMyTechnicalReports").mockResolvedValueOnce([own({ description: "First line\nSecond line" })]);
    render(<TechnicalReportsSection />);
    const summary = await screen.findByText("First line");
    expect(summary.tagName).toBe("SUMMARY");
    cleanup();
    vi.spyOn(api, "listMyTechnicalReports").mockResolvedValueOnce([]);
    render(<TechnicalReportsSection />);
    expect(await screen.findByText("You have not reported a technical problem.")).toBeDefined();
  });
});

describe("closing the report dialog", () => {
  it("keeps typed text on Esc; Cancel still closes", async () => {
    const close = vi.fn();
    render(<TechnicalReportDialog onClose={close} />);
    const input = userEvent.setup();
    await input.keyboard("{Escape}");
    expect(close).toHaveBeenCalledTimes(1);
    await input.type(screen.getByLabelText("What happened? (required)"), "Half a sentence");
    await input.keyboard("{Escape}");
    expect(close).toHaveBeenCalledTimes(1);
    await input.click(screen.getByRole("button", { name: "Cancel" }));
    expect(close).toHaveBeenCalledTimes(2);
  });
});

describe("navigation", () => {
  const user: CurrentUser = { username: "root", display_name: "Root", pseudonym: "adm-1", is_system_admin: true, csrf_token: "t" };

  it("offers the report to everyone and the open count to administrators", async () => {
    vi.spyOn(api, "listMyTasks").mockReturnValue(new Promise(() => {}));
    vi.spyOn(api, "adminTechnicalReportSummary").mockResolvedValue({ open: 2, done: 0, total: 2 });
    const { rerender } = render(<Shell user={user} projects={[]} route={{ name: "tasks" }} onNavigate={vi.fn()} onLogout={vi.fn()}>Page</Shell>);
    // On the work pages the gear carries the count; in Administration its sidebar entry does.
    const gear = await screen.findByRole("link", { name: "Administration, 2 open technical reports" });
    expect(gear.querySelector(".shell-admin-count")?.textContent).toBe("2");
    expect(screen.queryByRole("link", { name: /^Technical reports/ })).toBeNull();
    rerender(<Shell user={user} projects={[]} route={{ name: "adminUsers" }} onNavigate={vi.fn()} onLogout={vi.fn()}>Page</Shell>);
    expect((await screen.findByRole("link", { name: "Technical reports, 2 open" })).textContent).toBe("Technical reports (2)");
    await userEvent.setup().click(screen.getByRole("button", { name: /^User menu/ }));
    await userEvent.setup().click(screen.getByRole("menuitem", { name: "Technical problem…" }));
    expect(screen.getByRole("dialog", { name: "Report a technical problem" })).toBeDefined();
  });

  it("asks no count for other users", async () => {
    vi.spyOn(api, "listMyTasks").mockReturnValue(new Promise(() => {}));
    const summary = vi.spyOn(api, "adminTechnicalReportSummary");
    render(<Shell user={{ ...user, is_system_admin: false }} projects={[]} route={{ name: "tasks" }} onNavigate={vi.fn()} onLogout={vi.fn()}>Page</Shell>);
    expect(screen.queryByRole("link", { name: /Technical reports|Administration/ })).toBeNull();
    await userEvent.setup().click(screen.getByRole("button", { name: /^User menu/ }));
    expect(screen.getByRole("menuitem", { name: "Technical problem…" })).toBeDefined();
    expect(summary).not.toHaveBeenCalled();
  });
});

describe("Technical reports page", () => {
  it("lists open reports with their context and marks one as done", async () => {
    const list = vi.spyOn(api, "adminListTechnicalReportsPage").mockResolvedValue({ items: [report()], total: 1 });
    const set = vi.spyOn(api, "adminSetTechnicalReportStatus").mockResolvedValue(report({ status: "done", closed_at: "2026-11-01T11:00:00Z", closed_by: "root" }));
    const changed = vi.fn();
    window.addEventListener(TECHNICAL_REPORTS_CHANGED, changed);
    try {
      render(<TechnicalReportsPage />);
      const card = await screen.findByRole("article", { name: "TR-12 · Open" });
      expect(list).toHaveBeenCalledWith("open", { limit: 200, offset: 0 });
      expect(changed).toHaveBeenCalledTimes(1);
      expect(within(card).getByText("The page stays blank.")).toBeDefined();
      expect(within(card).getByText("Ann (ann-0004), ann")).toBeDefined();
      expect(within(card).getByText("TestBrowser/1.0")).toBeDefined();
      await userEvent.setup().click(within(card).getByRole("button", { name: "Mark as done" }));
      expect(set).toHaveBeenCalledWith(12, "done");
      expect(await screen.findByText("TR-12 is marked as done.")).toBeDefined();
      expect(screen.queryByRole("article")).toBeNull();
      expect(changed).toHaveBeenCalledTimes(2);
    } finally {
      window.removeEventListener(TECHNICAL_REPORTS_CHANGED, changed);
    }
  });

  it("filters done reports and reopens one", async () => {
    const list = vi.spyOn(api, "adminListTechnicalReportsPage").mockResolvedValue({ items: [], total: 0 });
    render(<TechnicalReportsPage />);
    expect(await screen.findByText("No open reports.")).toBeDefined();
    list.mockResolvedValue({ items: [report({ status: "done", closed_at: "2026-11-01T11:00:00Z", closed_by: "root" })], total: 1 });
    const set = vi.spyOn(api, "adminSetTechnicalReportStatus").mockResolvedValue(report());
    const input = userEvent.setup();
    await input.selectOptions(screen.getByLabelText("Show"), "done");
    await waitFor(() => expect(list).toHaveBeenLastCalledWith("done", { limit: 200, offset: 0 }));
    const card = await screen.findByRole("article", { name: "TR-12 · Done" });
    await input.click(within(card).getByRole("button", { name: "Reopen" }));
    expect(set).toHaveBeenCalledWith(12, "open");
  });

  it("names the kind of task, its project and text", () => {
    const task = { task: "annotate", annotation_mode: "proposals", project_key: "neuro", document_id: "d1", case_id: "case-7", external_id: "e1", language: "de", version: 2, origin: "correction" } as const;
    const rows = (extra: Partial<NonNullable<TechnicalReportView["task"]>>) => reportFacts(report({ task: { ...task, ...extra } }));
    expect(rows({}).slice(1, 6).map(([label]) => label)).toEqual(["By", "Task", "Project", "Text", "App version"]);
    expect(Object.fromEntries(rows({}))).toMatchObject({ Task: "Annotation, from proposals", Project: "neuro", Text: "case-7 de v2 corrected" });
    expect(Object.fromEntries(rows({ task: "translation_review", annotation_mode: null })).Task).toBe("Translation review");
    expect(Object.fromEntries(rows({ task: "review", annotation_mode: null })).Task).toBe("Consolidation");
    expect(reportFacts(report()).map(([label]) => label)).not.toContain("Task");
  });

  it("marks a report from a practice task without naming its project or text", () => {
    const facts = reportFacts(report({ route: "#/tasks/41", practice: true }));
    const labels = facts.map(([label]) => label);
    expect(labels).not.toContain("Project");
    expect(labels).not.toContain("Text");
    expect(Object.fromEntries(facts).Task).toMatch(/^A practice task/);
  });

  it("copies a report as plain text for an issue", () => {
    const text = reportText(report({ crash_message: "boom" }));
    expect(text.startsWith("TR-12 (Open)\n\nThe page stays blank.\n")).toBe(true);
    expect(text).toContain("Last error: PROJECT_BUSY, HTTP 500");
    expect(text).toContain("Error message: boom");
    expect(reportFacts(report({ last_error_status: null, last_error_code: null })).map(([label]) => label)).not.toContain("Last error");
  });

  it("announces when more reports exist, loads the next page, and ignores stale load-more after filter change", async () => {
    let resolveLoadMore!: (value: { items: TechnicalReportView[]; total: number | null }) => void;
    const list = vi.spyOn(api, "adminListTechnicalReportsPage")
      .mockResolvedValueOnce({ items: [report({ id: 12, reference: "TR-12" })], total: 2 })
      .mockResolvedValueOnce({ items: [report({ id: 11, reference: "TR-11" })], total: 2 });
    render(<TechnicalReportsPage />);
    expect(await screen.findByText("The first 1 of 2 reports are shown.")).toBeDefined();
    const input = userEvent.setup();
    await input.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() => expect(list).toHaveBeenLastCalledWith("open", { limit: 200, offset: 1 }));
    expect(await screen.findByRole("article", { name: "TR-11 · Open" })).toBeDefined();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();

    // Filter switch while a Load more request is in flight drops the stale open-filter page.
    list
      .mockResolvedValueOnce({ items: [report({ id: 10, reference: "TR-10" })], total: 2 })
      .mockImplementationOnce(() => new Promise(resolve => { resolveLoadMore = resolve; }))
      .mockResolvedValueOnce({ items: [report({ id: 9, reference: "TR-9", status: "done" })], total: 1 });
    await input.click(screen.getByRole("button", { name: "Refresh reports" }));
    await screen.findByText("The first 1 of 2 reports are shown.");
    await input.click(screen.getByRole("button", { name: "Load more" }));
    await input.selectOptions(screen.getByLabelText("Show"), "done");
    await screen.findByRole("article", { name: "TR-9 · Done" });
    await act(async () => { resolveLoadMore({ items: [report({ id: 8, reference: "TR-8" })], total: 2 }); });
    expect(screen.queryByRole("article", { name: "TR-8 · Open" })).toBeNull();
  });
});
