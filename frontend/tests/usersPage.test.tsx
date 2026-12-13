import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, AuthError, type AdminUser, type CodeResponse, type CreatedUser, type CurrentUser } from "../src/api/client";
import { auditActor, auditDetails, auditTarget, fieldLabels, UsersPage } from "../src/admin/UsersPage";
import { formatTime, fullTimestamp } from "../src/app/submissionLabels";

const currentUser: CurrentUser = { username: "root", display_name: "Root", pseudonym: "ann-root", is_system_admin: true, csrf_token: "csrf" };
const root: AdminUser = { id: 1, qualification: null, username: "root", display_name: "Root", email: null, pseudonym: "ann-root", is_system_admin: true, active: true, languages: ["de"], projects: [], setup_pending: false, anonymised: false };
const alex: AdminUser = { ...root, id: 2, username: "alex", display_name: "Alex Smith", email: "alex@example.org", pseudonym: "ann-alex", languages: ["en"], projects: [{ project_key: "study-one", project_name: "Study One", roles: ["lead", "annotator"] }] };
const created: CreatedUser = { user: { ...alex, username: "bea", display_name: "Beatrice", pseudonym: "ann-bea", is_system_admin: false, projects: [] }, code: "new-setup-secret", expires_at: "2026-10-17T12:30:00Z" };
const reset: CodeResponse = { code: "new-reset-secret", expires_at: "2026-10-17T13:30:00Z" };
const deferred = <T,>() => { let resolve!: (value: T) => void; let reject!: (error: unknown) => void; const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; }); return { promise, resolve, reject }; };
const load = () => screen.findByText("Alex Smith");
/** The New user dialog: its fields are in the form, its buttons in the footer (issue 550, U5-08). */
const newForm = () => within(screen.getByRole("dialog", { name: "New user" }));
const editForm = () => within(screen.getByRole("dialog", { name: /^Edit / }));
/** Opens a row's More menu; with `item`, chooses that action. */
const more = (username: string, item?: string) => {
  fireEvent.click(screen.getByRole("button", { name: `More actions for ${username}` }));
  if (item) fireEvent.click(screen.getByRole("menuitem", { name: item }));
};

beforeEach(() => {
  vi.spyOn(api, "adminListUsers").mockResolvedValue([root, alex]);
  vi.spyOn(api, "adminCreateUser").mockResolvedValue(created);
  vi.spyOn(api, "adminIssueResetCode").mockResolvedValue(reset);
  vi.spyOn(api, "adminUpdateUser").mockResolvedValue(alex);
  vi.spyOn(api, "listProjects").mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function fillCreate() {
  fireEvent.click(screen.getByRole("button", { name: "New user…" }));
  fireEvent.change(newForm().getByLabelText("Username (required)"), { target: { value: "bea" } });
  fireEvent.change(newForm().getByLabelText("Display name (required)"), { target: { value: "Bea" } });
}

describe("users administration", () => {
  it("lists server fields and filters by username or display name", async () => {
    render(<UsersPage currentUser={currentUser} />); await load();
    const table = within(screen.getByRole("table", { name: "Users" }));
    expect(table.getByText("ann-alex")).toBeTruthy(); expect(table.getByText("1 project").tagName).toBe("SUMMARY"); expect(table.getByText("Study One").closest("details")?.open).toBe(false);
    expect(table.getByText("Study One").closest("li")?.textContent).toBe("Study One Lead Annotator"); expect(table.getAllByText(/^(Lead|Annotator)$/).every(node => node.closest(".status-pill"))).toBe(true);
    expect(table.getByText("en")).toBeTruthy();
    expect(screen.queryByRole("form", { name: "New user" })).toBeNull(); expect(screen.getByRole("group", { name: "Users actions" }).textContent).toContain("New user…");
    fireEvent.change(screen.getByLabelText("Filter users"), { target: { value: "SMITH" } }); expect(table.queryByText("Root")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter users"), { target: { value: "ann-alex" } }); expect(table.getByText("Alex Smith")).toBeTruthy(); expect(table.queryByText("Root")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter users"), { target: { value: "root" } }); expect(table.queryByText("Alex Smith")).toBeNull();
  });

  it("keeps Cancel and Create user in the dialog footer, in view while the fields scroll (issue 550, U5-08)", async () => {
    render(<UsersPage currentUser={currentUser} />); await load();
    fireEvent.click(screen.getByRole("button", { name: "New user…" }));
    const dialog = screen.getByRole("dialog", { name: "New user" });
    for (const name of ["Cancel", "Create user"]) {
      const button = within(dialog).getByRole("button", { name });
      expect(button.closest(".modal-actions")?.parentElement).toBe(dialog);
      expect(button.closest(".ui-dialog-body")).toBeNull();
    }
  });

  it("creates a user and keeps the setup code transient until acknowledged close", async () => {
    const leave = { current: null as (() => Promise<boolean>) | null };
    render(<UsersPage currentUser={currentUser} routeLeaveRef={leave} />); await load(); await fillCreate();
    fireEvent.click(newForm().getByRole("button", { name: "Create user" }));
    const dialog = await screen.findByRole("dialog", { name: "Setup code for bea" });
    expect(within(dialog).getByText(created.code)).toBeTruthy();
    expect(api.adminCreateUser).toHaveBeenCalledWith({ username: "bea", display_name: "Bea", email: null, qualification: null, languages: [], system_admin: false, projects: [] });
    expect(await leave.current?.()).toBe(false);
    expect((within(dialog.querySelector(".modal-actions") as HTMLElement).getByRole("button", { name: "Close" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.setup().click(within(dialog).getByLabelText("I have handed over or stored the code"));
    await userEvent.setup().click(within(dialog.querySelector(".modal-actions") as HTMLElement).getByRole("button", { name: "Close" }));
    expect(screen.queryByText(created.code)).toBeNull(); expect(await leave.current?.()).toBe(true);
    expect(screen.getByText("Beatrice")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Refresh users" })); await load(); expect(screen.queryByText(created.code)).toBeNull();
  });

  it("issues a reset code for the selected actual username only after confirmation", async () => {
    render(<UsersPage currentUser={currentUser} />); await load();
    more("alex", "Reset code");
    let confirm = screen.getByRole("dialog", { name: "Issue a new reset code for Alex Smith?" });
    // Review finding A: the code ends the sessions and revokes the tokens at once (accounts.issue_reset_code).
    expect(confirm.textContent).toBe("Issue a new reset code for Alex Smith?Any unused code stops working. This logs the person out everywhere and revokes their API tokens. The current password keeps working until the new code is used.CancelReset code");
    fireEvent.click(within(confirm).getByRole("button", { name: "Cancel" })); expect(api.adminIssueResetCode).not.toHaveBeenCalled();
    more("alex", "Reset code");
    confirm = screen.getByRole("dialog", { name: "Issue a new reset code for Alex Smith?" });
    fireEvent.click(within(confirm).getByRole("button", { name: "Reset code" }));
    const dialog = await screen.findByRole("dialog", { name: "Reset code for alex" });
    expect(within(dialog).getByText(reset.code)).toBeTruthy(); expect(api.adminIssueResetCode).toHaveBeenCalledWith("alex");
  });

  it("offers a new setup code to a user whose setup is pending", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([root, { ...alex, setup_pending: true }]);
    render(<UsersPage currentUser={currentUser} />); await load();
    more("alex", "New setup code");
    const confirm = screen.getByRole("dialog", { name: "Issue a new setup code for Alex Smith?" });
    // No session to end before a password exists; tokens made for the person on the server are revoked.
    expect(confirm.textContent).toContain("The current setup code stops working. Any API tokens of the person are revoked.");
    expect(confirm.textContent).not.toContain("logs the person out");
    fireEvent.click(within(confirm).getByRole("button", { name: "New setup code" }));
    const dialog = await screen.findByRole("dialog", { name: "Setup code for alex" });
    expect(dialog.textContent).toContain("Your Ontotator account is ready.");
  });

  it("confirms deactivation, cancels safely and updates from the real response", async () => {
    vi.mocked(api.adminUpdateUser).mockResolvedValue({ ...alex, active: false });
    render(<UsersPage currentUser={currentUser} />); await load();
    more("alex", "Deactivate…");
    let dialog = screen.getByRole("dialog", { name: "Deactivate alex" });
    expect(within(dialog).getByText("This logs the user out everywhere and revokes their API tokens.")).toBeTruthy();
    expect(api.adminUpdateUser).not.toHaveBeenCalled(); fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    more("alex", "Deactivate…"); dialog = screen.getByRole("dialog", { name: "Deactivate alex" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));
    await waitFor(() => expect(api.adminUpdateUser).toHaveBeenCalledWith("alex", { active: false }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    // The result is announced and its row marked (#47 A-14).
    expect(screen.getByRole("status").textContent).toContain("alex is deactivated.");
    expect(screen.getByText("Alex Smith").closest("tr")!.className).toContain("users-row--changed");
    more("alex"); expect(screen.getByRole("menuitem", { name: "Activate" })).toBeTruthy();
  });

  it("activates an inactive user without a deactivation confirmation", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([root, { ...alex, active: false }]); vi.mocked(api.adminUpdateUser).mockResolvedValue(alex);
    render(<UsersPage currentUser={currentUser} />); await load(); more("alex", "Activate");
    await waitFor(() => expect(api.adminUpdateUser).toHaveBeenCalledWith("alex", { active: true }));
    await waitFor(() => expect(within(screen.getByRole("table", { name: "Users" })).queryByText("No")).toBeNull());
  });

  it("offers no self-deactivation and disables the own administrator checkbox with an explanation", async () => {
    render(<UsersPage currentUser={currentUser} />); await load();
    more("root"); expect(screen.queryByRole("menuitem", { name: "Deactivate…" })).toBeNull(); expect(screen.getByRole("menuitem", { name: "History" })).toBeTruthy();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: "Edit root" }));
    const admin = editForm().getByLabelText("System administrator") as HTMLInputElement;
    expect(admin.disabled).toBe(true); expect(admin.title).toContain("own administrator");
  });

  it("sends one compound changed-only patch after one administrator-change confirmation", async () => {
    vi.mocked(api.adminUpdateUser).mockResolvedValue({ ...alex, display_name: "Server name", email: null, languages: [], is_system_admin: false });
    render(<UsersPage currentUser={currentUser} />); await load(); fireEvent.click(screen.getByRole("button", { name: "Edit alex" }));
    fireEvent.change(editForm().getByLabelText("Display name (required)"), { target: { value: "Edited name" } });
    fireEvent.change(editForm().getByLabelText("E-mail"), { target: { value: "" } });
    fireEvent.click(editForm().getByRole("button", { name: "Remove en" })); fireEvent.click(editForm().getByLabelText("System administrator"));
    fireEvent.click(editForm().getByRole("button", { name: "Save changes" }));
    const confirm = screen.getByRole("dialog", { name: "Change administrator role" }); expect(api.adminUpdateUser).not.toHaveBeenCalled();
    expect(confirm.textContent).toContain("revokes their system tokens and their project tokens for projects they do not lead");
    fireEvent.click(within(confirm).getByRole("button", { name: "Save changes" }));
    await screen.findByText("Server name"); expect(api.adminUpdateUser).toHaveBeenCalledOnce();
    expect(api.adminUpdateUser).toHaveBeenCalledWith("alex", { display_name: "Edited name", email: null, languages: [], is_system_admin: false });
  });

  it("says that granting the administrator role keeps the API tokens (#305)", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([root, { ...alex, is_system_admin: false }]);
    render(<UsersPage currentUser={currentUser} />); await load(); fireEvent.click(screen.getByRole("button", { name: "Edit alex" }));
    fireEvent.click(editForm().getByLabelText("System administrator"));
    fireEvent.click(editForm().getByRole("button", { name: "Save changes" }));
    const confirm = screen.getByRole("dialog", { name: "Change administrator role" });
    expect(confirm.textContent).toContain("This logs the user out everywhere. Their API tokens keep working.");
  });

  it("sends only edited fields and closes an unchanged edit without an API write", async () => {
    render(<UsersPage currentUser={currentUser} />); await load(); fireEvent.click(screen.getByRole("button", { name: "Edit alex" }));
    fireEvent.click(editForm().getByRole("button", { name: "Save changes" })); expect(api.adminUpdateUser).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Edit alex" })); fireEvent.change(editForm().getByLabelText("Display name (required)"), { target: { value: "Alex Jones" } });
    fireEvent.click(editForm().getByRole("button", { name: "Save changes" })); await screen.findByRole("button", { name: "Edit alex" });
    expect(api.adminUpdateUser).toHaveBeenCalledWith("alex", { display_name: "Alex Jones" });
  });

  it("keeps create input after a server refusal and allows correction", async () => {
    vi.mocked(api.adminCreateUser).mockRejectedValue(new ApiError(422, "Already used", "USERNAME_TAKEN"));
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate(); fireEvent.click(newForm().getByRole("button", { name: "Create user" }));
    await screen.findByText("This username is already taken. Choose another username.");
    const username = newForm().getByLabelText("Username (required)") as HTMLInputElement;
    expect(username.value).toBe("bea");
    // The refusal sits at its field, not in a notice below the form.
    expect(username.getAttribute("aria-invalid")).toBe("true"); expect(username.getAttribute("aria-describedby")).toContain("new-username-error");
    expect(document.activeElement).toBe(username); expect(screen.getAllByText("This username is already taken. Choose another username.")).toHaveLength(1);
  });

  it("returns focus to Create user after a refusal that is not about a field (#18)", async () => {
    vi.mocked(api.adminCreateUser).mockRejectedValue(new ApiError(500, "Server down", "INTERNAL"));
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate(); fireEvent.click(newForm().getByRole("button", { name: "Create user" }));
    await waitFor(() => expect(document.activeElement).toBe(newForm().getByRole("button", { name: "Create user" })));
  });

  it("keeps edits after session expiry without adding another login dialog", async () => {
    vi.mocked(api.adminUpdateUser).mockRejectedValue(new AuthError("Ended", undefined, "NOT_AUTHENTICATED", 401));
    render(<UsersPage currentUser={currentUser} />); await load(); fireEvent.click(screen.getByRole("button", { name: "Edit alex" }));
    fireEvent.change(editForm().getByLabelText("Display name (required)"), { target: { value: "Unsaved name" } }); fireEvent.click(editForm().getByRole("button", { name: "Save changes" }));
    await screen.findByText("Your session has ended. Please log in again.");
    expect((editForm().getByLabelText("Display name (required)") as HTMLInputElement).value).toBe("Unsaved name"); expect(screen.getAllByRole("dialog")).toHaveLength(1);
  });

  it("retains native language validation and submits normalized selected languages", async () => {
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate();
    const language = newForm().getByLabelText("Languages") as HTMLInputElement;
    fireEvent.change(language, { target: { value: "invalid" } });
    act(() => (screen.getByRole("form", { name: "New user" }) as HTMLFormElement).requestSubmit()); expect(api.adminCreateUser).not.toHaveBeenCalled();
    fireEvent.change(language, { target: { value: "DE" } }); fireEvent.keyDown(language, { key: "Enter" });
    fireEvent.click(newForm().getByRole("button", { name: "Create user" })); await screen.findByRole("dialog", { name: "Setup code for bea" });
    expect(api.adminCreateUser).toHaveBeenCalledWith(expect.objectContaining({ languages: ["de"] }));
  });

  it("blocks duplicate create actions while pending and ignores a reply after unmount", async () => {
    const pending = deferred<CreatedUser>(); vi.mocked(api.adminCreateUser).mockReturnValue(pending.promise);
    const view = render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate();
    fireEvent.click(newForm().getByRole("button", { name: "Create user" })); fireEvent.click(newForm().getByRole("button", { name: "Create user" })); expect(api.adminCreateUser).toHaveBeenCalledOnce();
    view.unmount(); await act(async () => pending.resolve(created)); expect(screen.queryByText(created.code)).toBeNull();
  });

  it("retries list failure and ignores stale StrictMode loads", async () => {
    const old = deferred<AdminUser[]>(); vi.mocked(api.adminListUsers).mockReturnValueOnce(old.promise).mockRejectedValueOnce(new Error("Offline"));
    render(<StrictMode><UsersPage currentUser={currentUser} /></StrictMode>); await screen.findByText("Offline");
    fireEvent.click(screen.getByRole("button", { name: "Refresh users" })); await load();
    await act(async () => old.resolve([{ ...root, display_name: "Stale account" }])); expect(screen.queryByText("Stale account")).toBeNull();
  });

  it("does not clear a newer route guard owned by another page during cleanup", async () => {
    const leave = { current: null as (() => Promise<boolean>) | null }; const other = async () => false;
    const view = render(<UsersPage currentUser={currentUser} routeLeaveRef={leave} />); await load(); leave.current = other; view.unmount(); expect(leave.current).toBe(other);
  });

  it.each(["create", "reset"])("blocks route leave during pending %s issuance and releases it after refusal", async operation => {
    const pending = deferred<CreatedUser>();
    if (operation === "create") vi.mocked(api.adminCreateUser).mockReturnValue(pending.promise);
    else vi.mocked(api.adminIssueResetCode).mockReturnValue(pending.promise);
    const leave = { current: null as (() => Promise<boolean>) | null };
    render(<UsersPage currentUser={currentUser} routeLeaveRef={leave} />); await load();
    if (operation === "create") { await fillCreate(); fireEvent.click(newForm().getByRole("button", { name: "Create user" })); }
    else { more("alex", "Reset code"); fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reset code" })); }
    expect(await leave.current?.()).toBe(false);
    await act(async () => pending.reject(new Error("Issuance failed")));
    await screen.findByText("Issuance failed"); expect(await leave.current?.()).toBe(true);
  });
});

describe("users page access", () => {
  it("shows only an explanation to someone who is not a system administrator", () => {
    render(<UsersPage currentUser={{ ...currentUser, is_system_admin: false }} />);
    expect(screen.getByText(/Only system administrators can see and manage user accounts/)).toBeDefined();
    expect(screen.queryByRole("form", { name: "New user" })).toBeNull();
    expect(screen.queryByLabelText("Filter users")).toBeNull();
    expect(api.adminListUsers).not.toHaveBeenCalled();
  });

  it("drops the create form when the server refuses the user list", async () => {
    vi.mocked(api.adminListUsers).mockRejectedValue(new ApiError(403, "Only a system administrator may do this.", "NOT_ALLOWED"));
    render(<UsersPage currentUser={currentUser} />);
    await screen.findByText(/Only system administrators can see and manage user accounts/);
    expect(screen.queryByRole("form", { name: "New user" })).toBeNull();
  });
});

describe("account status, projects at creation, history and erasure", () => {
  const project = { project_key: "study-one", name: "Study One", description: null, roles: [], allowed_modes: [], document_count: 0, can_manage: true } as unknown as import("../src/api/client").ProjectSummary;

  it("shows setup pending and last login, and disables reset for a deactivated user", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([{ ...root, last_login_at: "2026-10-20T08:00:00Z" }, { ...alex, active: false, setup_pending: true }]);
    render(<UsersPage currentUser={currentUser} />); await load();
    const table = within(screen.getByRole("table", { name: "Users" }));
    expect(table.getByRole("columnheader", { name: /Setup/ })).toBeTruthy();
    expect(table.getByText("Pending")).toBeTruthy();
    expect(table.getByText("Never")).toBeTruthy();
    const login = table.getByText(formatTime("2026-10-20T08:00:00Z"));
    expect(login.getAttribute("title")).toBe(fullTimestamp("2026-10-20T08:00:00Z"));
    more("alex");
    expect(screen.queryByRole("menuitem", { name: "New setup code" })).toBeNull();
    expect(screen.getByRole("menuitem", { name: "Activate" }).getAttribute("aria-describedby")).toBeTruthy();
    expect(screen.getByText("Needed before a new code can be issued.")).toBeTruthy();
  });

  it("tells same-named projects apart by their key in Add to projects (issue 472)", async () => {
    vi.mocked(api.listProjects).mockResolvedValue([project, { ...project, project_key: "study-one-2026" }, { ...project, project_key: "other", name: "Other study" }]);
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate();
    expect(await screen.findByRole("checkbox", { name: "Study One (study-one): Annotator" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Study One (study-one-2026)" }).textContent).toContain("Study One (study-one-2026)");
    // A name used once stays as it is.
    expect(screen.getByRole("checkbox", { name: "Other study: Annotator" })).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Study One (study-one-2026): Annotator" }));
    fireEvent.click(newForm().getByRole("button", { name: "Create user" }));
    await screen.findByRole("dialog", { name: "Setup code for bea" });
    expect(api.adminCreateUser).toHaveBeenCalledWith(expect.objectContaining({ projects: [{ project_key: "study-one-2026", roles: ["annotator"] }] }));
  });

  it("adds the new user to the chosen projects with roles", async () => {
    vi.mocked(api.listProjects).mockResolvedValue([project]);
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate();
    fireEvent.click(await screen.findByRole("checkbox", { name: "Study One: Consolidator" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Study One: Annotator" }));
    fireEvent.click(newForm().getByRole("button", { name: "Create user" }));
    await screen.findByRole("dialog", { name: "Setup code for bea" });
    expect(api.adminCreateUser).toHaveBeenCalledWith(expect.objectContaining({ projects: [{ project_key: "study-one", roles: ["adjudicator", "annotator"] }] }));
  });

  it("filters the New user project grid from nine projects on and keeps ticked projects in view", async () => {
    const many = Array.from({ length: 9 }, (_, index) => ({ ...project, project_key: `p${index}`, name: `Project ${index}` }));
    vi.mocked(api.listProjects).mockResolvedValue(many);
    render(<UsersPage currentUser={currentUser} />); await load(); await fillCreate();
    fireEvent.click(await screen.findByRole("checkbox", { name: "Project 0: Lead" }));
    fireEvent.change(newForm().getByLabelText("Find project"), { target: { value: "project 5" } });
    expect(newForm().getAllByRole("group").map(group => group.getAttribute("aria-label")).filter(name => name?.startsWith("Project "))).toEqual(["Project 0", "Project 5"]);
    expect(newForm().getByText("Project 5").getAttribute("title")).toBe("Project 5");
  });

  it("highlights a row on click and clears it on a second click; buttons do not select", async () => {
    render(<UsersPage currentUser={currentUser} />); await load();
    const row = screen.getByText("alex").closest("tr")!;
    fireEvent.click(row.querySelector("td")!);
    expect(row.getAttribute("aria-selected")).toBe("true");
    fireEvent.click(row.querySelector("td")!);
    expect(row.getAttribute("aria-selected")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: "Edit alex" }));
    expect(row.getAttribute("aria-selected")).toBe("false");
  });

  it("shows a user's history in words", async () => {
    vi.spyOn(api, "adminUserAudit").mockResolvedValue([
      { at: "2026-10-20T08:00:00Z", actor: "user:root", action: "project.member_add", target_type: "user", target_id: "alex", project_key: "study-one", details: { username: "alex", roles: ["adjudicator"] } },
      { at: "2026-10-19T08:00:00Z", actor: "cli:ops", action: "user.create", target_type: "user", target_id: "alex", project_key: null, details: { pseudonym: "ann-alex", system_admin: false } },
      { at: "2026-10-18T08:00:00Z", actor: "user:alex", action: "assignment.create", target_type: "assignment", target_id: "115", project_key: "study-one", details: { task: "annotate" } },
      { at: "2026-10-17T08:00:00Z", actor: "user:root", action: "problem.resolve", target_type: "problem_report", target_id: "9", project_key: "study-one", details: { user_id: 2, reason: null } },
      { at: "2026-10-16T08:00:00Z", actor: "user:alex", action: "text.pause", target_type: "text", target_id: "case-1 en", project_key: "study-one", details: { case_id: "case-1", language: "en", reason: "Checked", assignment_ids: [3], via: "bulk_pause_texts" } },
      { at: "2026-10-15T08:00:00Z", actor: "user:alex", action: "text.release", target_type: "text", target_id: "case-1 en", project_key: "study-one", details: { case_id: "case-1", language: "en", reason: null, paused_reason: "Checked", assignment_ids: [], via: "bulk_release_texts" } },
    ]);
    render(<UsersPage currentUser={currentUser} />); await load();
    more("alex", "History");
    const dialog = await screen.findByRole("dialog", { name: "History of alex" });
    await within(dialog).findByText("Roles added");
    expect(within(dialog).getByText("Consolidator")).toBeTruthy();
    expect(within(dialog).getByText("Account created")).toBeTruthy();
    expect(within(dialog).getByText("Command line (ops)")).toBeTruthy();
    expect(within(dialog).getByText("Task assigned")).toBeTruthy();
    expect(within(dialog).getByText("Assignment 115")).toBeTruthy();
    expect(within(dialog).getByText("Task: Annotation")).toBeTruthy();
    expect(within(dialog).getByText("Problem resolved")).toBeTruthy();
    expect(within(dialog).getByText("User: Alex Smith")).toBeTruthy();
    // Issue 576, F4: a lead's pause and release, not "Text.pause".
    expect(within(dialog).getByText("Text paused")).toBeTruthy();
    expect(within(dialog).getByText("Text released")).toBeTruthy();
    expect(within(dialog).queryByText(/Text\.pause|bulk_pause_texts/)).toBeNull();
    expect(within(dialog).getByText(formatTime("2026-10-18T08:00:00Z"))).toBeTruthy();
    expect(api.adminUserAudit).toHaveBeenCalledWith("alex");
  });

  it("anonymises a deactivated user only after the username is typed", async () => {
    const erased = { ...alex, username: "anonymised-7", display_name: "Anonymised user", email: null, active: false, anonymised: true, languages: [] };
    vi.mocked(api.adminListUsers).mockResolvedValue([root, { ...alex, active: false }]);
    vi.spyOn(api, "adminAnonymiseUser").mockResolvedValue(erased);
    render(<UsersPage currentUser={currentUser} />); await load();
    more("root"); expect(screen.queryByRole("menuitem", { name: "Anonymise…" })).toBeNull(); fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    more("alex", "Anonymise…");
    const dialog = screen.getByRole("dialog", { name: "Anonymise alex" });
    expect(dialog.textContent).toContain("cannot be undone");
    const confirm = within(dialog).getByRole("button", { name: "Anonymise permanently" }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(within(dialog).getByLabelText(/Type alex to confirm/), { target: { value: "alex" } });
    expect(confirm.disabled).toBe(false);
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.adminAnonymiseUser).toHaveBeenCalledWith("alex", "alex");
    const table = within(screen.getByRole("table", { name: "Users" }));
    expect(table.getByText("anonymised-7")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("alex is now anonymised-7.");
    expect(table.getByText("anonymised-7").closest("tr")!.className).toContain("users-row--changed");
    expect(table.queryByText("Alex Smith")).toBeNull();
    expect(table.getByText("Anonymised")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Edit anonymised-7" })).toBeNull();
    // Focus returns to the renamed row, not to <body> (#18).
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "History of anonymised-7" }));
  });

  it("words audit details", () => {
    const base = { at: "", actor: "", action: "", target_type: "user", target_id: "x", project_key: null };
    expect(auditDetails({ ...base, details: { active: false } })).toBe("Deactivated");
    expect(auditDetails({ ...base, details: { fields: ["email", "display_name"] } })).toBe("E-mail, Display name");
    expect(auditDetails({ ...base, details: {} })).toBe("");
    expect(auditDetails({ ...base, details: { purpose: "setup" } })).toBe("Setup code");
    expect(auditDetails({ ...base, details: { task: "annotate", user_id: 4, document_id: "case-1", ok: true } })).toBe("Task: Annotation; User 4; Document id: case-1; Ok: yes");
    expect(auditDetails({ ...base, details: { user_id: 4, reason: null, note: "" } }, new Map([[4, "Alex Smith"]]))).toBe("User: Alex Smith");
    expect(auditDetails({ ...base, details: { counts: { texts: 3, variants: 0 }, sources: [{ name: "a.csv" }], plan_sha256: "ab" } }))
      .toBe("Counts: Texts: 3, Variants: 0; Sources: (Name: a.csv); Plan sha256: ab");
    // A move to the newest translations names its files, not the kept conditions (issue 254).
    expect(auditDetails({ ...base, action: "project.translations_refresh", details: { added: ["hp-es.babelon.tsv"], replaced: [], removed: [], files_before: [{ filename: "hp-de.babelon.tsv" }], superseded_search_conditions: [{ condition_id: "a" }] } }))
      .toBe("Added: hp-es.babelon.tsv");
    // API tokens (issue 305): kind, scopes and a formatted expiry; the name goes to Whom, the owner only if someone else acted.
    const created = { ...base, actor: "user:root", action: "api_token.create", target_type: "api_token", target_id: "6", details: { name: "nightly", kind: "personal", owner: "lena", scopes: ["read", "project-admin"], expires_at: "2027-02-03T11:54:22.241326+00:00" } };
    expect(auditDetails(created)).toBe(`Personal token; Scopes: Read, Project administration; Expires: ${formatTime("2027-02-03T11:54:22.241326+00:00")}; Owner: lena`);
    expect(auditDetails({ ...created, actor: "user:lena", action: "api_token.revoke", details: { name: "nightly", kind: "personal", owner: "lena" } })).toBe("Personal token");
    expect(auditTarget(created)).toBe("API token “nightly”");
    expect(auditTarget({ ...created, details: {} })).toBe("API token 6");
    expect(auditDetails({ ...base, details: { name: "N", api_token: { id: 6, name: "nightly" } } })).toBe("Name: N; Via API token: nightly");
    expect(auditDetails({ ...base, details: { ends_at: "2027-02-03T11:54:22Z" } })).toBe(`Ends at: ${formatTime("2027-02-03T11:54:22Z")}`);
  });

  it("names a typo fix by its reason, the changed passages and the new version, not its raw fields (issue 629)", () => {
    const base = { at: "", actor: "user:lead", action: "translation.editorial_correction", target_type: "document", target_id: "case-1-de-v3", project_key: "p" };
    const details = {
      document_id: "case-1-de-v3", previous_document_id: "case-1-de-v2", case_id: "case-1", language: "de", version: 3, translation_status: "accepted",
      text_sha256: "a".repeat(64), previous_text_sha256: "b".repeat(64), correction_id: "c-1", reason: "Typo in the diagnosis",
      inserted_characters: 1, deleted_characters: 0, number_changes: [], tasks_following: 1, tasks_staying: [{ assignment_id: 4, reason: "opened" }], annotations_carried: 2,
      diff: [{ old_start: 2529, old_end: 2529, new_start: 2529, new_end: 2530, old_text: "", new_text: "a" }, { old_start: 10, old_end: 16, new_start: 10, new_end: 16, old_text: "Ataxie", new_text: "Ataxia" }],
    };
    const text = auditDetails({ ...base, details });
    expect(text).toBe("Reason: Typo in the diagnosis; Changed: added “a”, “Ataxie” → “Ataxia”; New version: v3; 1 task followed the new version; "
      + "1 task stayed on the old version; 2 annotations moved to v3");
    expect(text).not.toMatch(/sha256|New end|Diff/);
    const long = "x".repeat(100);
    const many = [1, 2, 3, 4, 5].map(n => ({ old_text: `a${n}`, new_text: `b${n}` }));
    expect(auditDetails({ ...base, details: { reason: " ", version: 2, diff: [{ old_text: long, new_text: "" }], tasks_following: 0, tasks_staying: [], annotations_carried: 0 } }))
      .toBe(`Changed: removed “${"x".repeat(28)}…${"x".repeat(28)}”; New version: v2`);
    expect(auditDetails({ ...base, details: { version: 2, diff: many } })).toBe("Changed: “a1” → “b1”, “a2” → “b2”, “a3” → “b3” and 2 more passages; New version: v2");
  });

  it("names a lead's pause and release in plain words, with the way it was made (issue 576, F4)", () => {
    const base = { at: "", actor: "user:lead", target_type: "text", target_id: "L3CASE-002 en", project_key: "p" };
    const pause = { ...base, action: "text.pause", details: { case_id: "L3CASE-002", language: "en", reason: "Clinic is checking", assignment_ids: [10, 11], via: "bulk_pause_texts" } };
    expect(auditDetails(pause)).toBe("Reason: Clinic is checking; 2 tasks paused; Via: More actions › Pause texts…");
    expect(auditDetails({ ...pause, action: "text.release", details: { ...pause.details, reason: null, paused_reason: "Clinic is checking", still_paused_assignment_ids: [11], via: "bulk_release_texts" } }))
      .toBe("Reason of the pause: Clinic is checking; 1 task released; 1 task still paused by a problem report; Via: More actions › Release texts…");
    expect(auditTarget(pause)).toBe("Text L3CASE-002 en");
    // Other changes made through More actions name it too; an unknown way reads as words.
    expect(auditDetails({ ...base, action: "round.create", details: { kind: "carry_forward", via: "bulk_start_round" } })).toBe("Kind: carry_forward; Via: More actions › Start a round…");
    expect(auditDetails({ ...base, action: "x.y", details: { via: "bulk_something_new" } })).toBe("Via: Bulk something new");
  });

  it("says which languages were added and removed (#467)", () => {
    const base = { at: "", actor: "", action: "user.languages", target_type: "user", target_id: "x", project_key: null };
    expect(auditDetails({ ...base, details: { before: ["de", "es"], after: ["de", "fr"] } })).toBe("Added: fr. Removed: es.");
    expect(auditDetails({ ...base, details: { before: [], after: ["de", "fr"] } })).toBe("Added: de, fr.");
    expect(auditDetails({ ...base, details: { before: ["de"], after: [] } })).toBe("Removed: de.");
    expect(auditDetails({ ...base, details: { before: ["de"], after: ["de"] } })).toBe("No change.");
    // Events from before the languages were recorded stay empty.
    expect(auditDetails({ ...base, details: {} })).toBe("");
  });

  it("names changed settings as the settings page does, with the values where they were recorded (#472)", () => {
    const base = { at: "", actor: "", action: "project.update", target_type: "project", target_id: "study-one", project_key: "study-one" };
    // Events from before the values were recorded: the names only.
    expect(auditDetails({ ...base, details: { fields: ["blind_consolidation", "record_working_time"], annotation_policy_revision: 1 } }))
      .toBe("Hide annotator names during consolidation, Record working time");
    expect(auditDetails({ ...base, details: { fields: ["allow_spanless_findings", "require_spanless_note"] } })).toBe("Findings that point to no text passage");
    expect(auditDetails({ ...base, details: { fields: ["pins", "creation_defaults"] } })).toBe("Ontology version, Prefilled values");
    expect(auditDetails({ ...base, details: { fields: ["added_later"] } })).toBe("Added later");
    expect(auditDetails({ ...base, details: {
      fields: ["annotations_per_text", "blind_consolidation", "description", "import_plan", "languages", "name", "tool_proposal_mode"],
      changes: {
        annotations_per_text: { before: 1, after: 3 }, blind_consolidation: { before: false, after: true },
        import_plan: { before: "review_and_annotate_translations", after: "nothing" }, languages: { before: [], after: ["de", "fr"] },
        name: { before: "Study", after: "Study One" }, tool_proposal_mode: { before: "proposals", after: "scratch" },
      },
    } })).toBe("Annotators per text: 1 → 3; Hide annotator names during consolidation: off → on; Description; "
      + "New imports: Plan review and annotation for every translation → Plan nothing; I plan texts on Documents; Languages of the texts: any language → de, fr; "
      + "Name: Study → Study One; Texts with tool proposals: Annotators work from the proposals → Annotators start from scratch");
    // The two fields behind one choice show as that choice.
    expect(auditDetails({ ...base, details: { fields: ["require_spanless_note"], changes: { allow_spanless_findings: { before: true, after: true }, require_spanless_note: { before: true, after: false } } } }))
      .toBe("Findings that point to no text passage: Allowed with a reason → Allowed, reason optional");
    expect(auditDetails({ ...base, details: { fields: ["allow_spanless_findings", "require_spanless_note"], changes: { allow_spanless_findings: { before: true, after: false }, require_spanless_note: { before: false, after: false } } } }))
      .toBe("Findings that point to no text passage: Allowed, reason optional → Not allowed");
  });

  it("uses the labels of the settings and profile screens for changed fields", () => {
    const sources = ["src/admin/projectFields.tsx", "src/admin/ProjectSettingsPage.tsx", "src/me/ProfilePage.tsx"].map(file => readFileSync(resolve(process.cwd(), file), "utf8")).join("\n");
    for (const label of new Set(Object.values(fieldLabels))) {
      expect([`label="${label}"`, `title="${label}"`, `>${label}<`, `>${label}{`].some(text => sources.includes(text)), label).toBe(true);
    }
  });

  it("words audit actors", () => {
    expect(auditActor("user:lena")).toBe("lena");
    expect(auditActor("cli:operator")).toBe("Command line (operator)");
    expect(auditActor("system:bootstrap")).toBe("System");
    expect(auditActor("odd")).toBe("odd");
  });
});

describe("users table with many accounts", () => {
  const manyUsers = (count: number) => Array.from({ length: count }, (_, index): AdminUser =>
    ({ ...alex, id: 100 + index, username: `person-${String(index).padStart(3, "0")}`, display_name: `Person ${index}` }));
  // CSS queries: role queries over a large table are slow in jsdom.
  const bodyRows = () => document.querySelectorAll("table tbody tr.users-row");
  const button = (text: string) => [...document.querySelectorAll("button")].find(item => item.textContent === text);

  it("shows the first 100 accounts until Show all, so New user opens at once with many accounts", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([root, ...manyUsers(249)]);
    render(<UsersPage currentUser={currentUser} />);
    await screen.findByText("Person 98");
    expect(bodyRows()).toHaveLength(100);
    expect(document.querySelector(".users-more")?.textContent).toBe("The first 100 of 250 users are shown. Type into Filter users to find someone.Show all 250");
    // Issue 550, U5-02: below the table, outside the area that scrolls sideways on a phone.
    expect(document.querySelector(".users-more")?.closest(".data-table-scroll")).toBeNull();
    expect(screen.queryByText("Person 99")).toBeNull();
    // Filtering searches all accounts, not only the shown ones.
    fireEvent.change(document.querySelector("#users-filter")!, { target: { value: "person" } });
    expect(bodyRows()).toHaveLength(100);
    expect(document.querySelector(".users-more")?.textContent).toContain("The first 100 of 249 users are shown.");
    fireEvent.change(document.querySelector("#users-filter")!, { target: { value: "person-24" } });
    expect([...bodyRows()].map(row => row.firstElementChild?.textContent)).toEqual(Array.from({ length: 9 }, (_, index) => `person-24${index}`));
    expect(document.querySelector(".users-more")).toBeNull();
    fireEvent.change(document.querySelector("#users-filter")!, { target: { value: "" } });
    // The page is blocked while New user is open, the button too.
    fireEvent.click(button("New user…")!);
    expect(button("Show all 250")?.disabled).toBe(true);
    fireEvent.click(button("Cancel")!);
    fireEvent.click(button("Show all 250")!);
    expect(bodyRows()).toHaveLength(250);
    expect(document.querySelector(".users-more")).toBeNull();
  });

  it("keeps an account created on the page in view beyond the first 100", async () => {
    vi.mocked(api.adminListUsers).mockResolvedValue([root, ...manyUsers(149)]);
    render(<UsersPage currentUser={currentUser} />);
    await screen.findByText("Person 98");
    await fillCreate();
    fireEvent.click(button("Create user")!);
    const dialog = await screen.findByRole("dialog", { name: "Setup code for bea" });
    fireEvent.click(within(dialog).getByLabelText("I have handed over or stored the code"));
    fireEvent.click(within(dialog.querySelector(".modal-actions") as HTMLElement).getByRole("button", { name: "Close" }));
    expect([...bodyRows()].map(row => row.firstElementChild?.textContent).slice(-2)).toEqual(["person-098", "bea"]);
    expect(document.querySelector(".users-more")?.textContent).toContain("of 151 users");
  });
});
