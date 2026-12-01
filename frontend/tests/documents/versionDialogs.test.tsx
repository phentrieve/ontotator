/** Issue 341 d: "Accept this version…" (reason required, recorded like the work plan's acceptance). */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError, type AcceptVersionResult, type VariantSummary } from "../../src/api/client";
import { AcceptVersionDialog } from "../../src/documents/VersionDialogs";
import { planRow, stepOf, version, work } from "./fixtures";

const v2 = version({ document_id: "case-0101-de-v2", version: 2, chain_name: "DeepL", origin: "correction", derived_from: "case-0101-de", translation_status: "ready_for_review" });
const row = planRow("case-0101", "de", stepOf("assign_translation_review"), {
  versions: [version({ document_id: "case-0101-de", version: 1, chain_name: "DeepL", origin: "machine_translation", translation_status: "accepted", is_newest_in_chain: false }), v2],
});

beforeEach(() => {
  vi.spyOn(api, "getVariantMetadata").mockResolvedValue({ document_id: "case-0101-de-v2", text_sha256: "sha-v2" } as VariantSummary);
  vi.spyOn(api, "acceptVersion");
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function renderDialog() {
  const props = { row, version: v2, projectKey: "p", onAccepted: vi.fn(), onClose: vi.fn() };
  render(<AcceptVersionDialog {...props} />);
  return { props, dialog: screen.getByRole("dialog", { name: "Accept de v2" }) };
}

it("requires a reason and accepts exactly this version", async () => {
  vi.mocked(api.acceptVersion).mockResolvedValue({ document_id: "case-0101-de-v2", translation_status: "accepted" } as AcceptVersionResult);
  const { props, dialog } = renderDialog();
  // Issue 556: how it is recorded is behind the (?) of Reason; no line under the field. Focus is on the field, not its (?).
  expect(document.activeElement).toBe(within(dialog).getByRole("textbox", { name: /Reason/ }));
  const recorded = "It is recorded as “Accepted: reviewed outside Ontotator”, with your name, the reason and the time: no translation review in Ontotator stands behind this version. Say in the reason how it was checked.";
  expect(within(dialog).getByText(recorded).closest("[hidden]")).not.toBeNull();
  fireEvent.click(within(dialog).getByRole("button", { name: "Help: Reason" }));
  expect(within(dialog).getByText(recorded).closest("[hidden]")).toBeNull();
  expect(dialog.querySelector(".field-hint, .action-reason")).toBeNull();
  const accept = within(dialog).getByRole("button", { name: "Accept v2" });
  expect(accept.getAttribute("aria-disabled")).toBe("true");
  // What is missing is the greyed primary's tooltip and description.
  expect(accept.getAttribute("title")).toBe("Enter a reason.");
  expect(document.getElementById(accept.getAttribute("aria-describedby") ?? "")?.textContent).toBe("Enter a reason.");
  fireEvent.click(accept);
  expect(api.acceptVersion).not.toHaveBeenCalled();
  fireEvent.change(within(dialog).getByRole("textbox", { name: /Reason/ }), { target: { value: " Checked against the DeepL output " } });
  fireEvent.click(accept);
  await waitFor(() => expect(api.acceptVersion).toHaveBeenCalledWith("p", "case-0101-de-v2", { reason: "Checked against the DeepL output", expected_text_sha256: "sha-v2" }));
  await waitFor(() => expect(props.onAccepted).toHaveBeenCalledWith("case-0101 de v2 accepted as reviewed outside Ontotator."));
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(props.onClose).toHaveBeenCalled();
});

it("explains VERSION_NOT_ACCEPTABLE in words", async () => {
  vi.mocked(api.acceptVersion).mockRejectedValueOnce(new ApiError(409, "nope", "VERSION_NOT_ACCEPTABLE", { reason: "review_open" }));
  const { props, dialog } = renderDialog();
  fireEvent.change(within(dialog).getByRole("textbox", { name: /Reason/ }), { target: { value: "Checked" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Accept v2" }));
  expect(await within(dialog).findByText(/A translation review of this version is open/)).toBeTruthy();
  expect(props.onAccepted).not.toHaveBeenCalled();
});

it("blocks immediately without asking for a reason when an open translation review exists on the chain (issue 683)", () => {
  const openReviewRow = planRow("case-0101", "de", stepOf("translation_review_in_progress"), {
    versions: row.versions,
    work: [work({ assignment_id: 9, document_id: "case-0101-de-v2", task: "translation_review", status: "in_progress" })],
  });
  const onClose = vi.fn();
  render(<AcceptVersionDialog row={openReviewRow} version={v2} projectKey="p" onAccepted={vi.fn()} onClose={onClose} />);
  const dialog = screen.getByRole("dialog", { name: "Accept de v2" });
  expect(within(dialog).getByText(/A translation review of this version is open/)).toBeTruthy();
  expect(within(dialog).queryByRole("textbox")).toBeNull();
  fireEvent.click(within(dialog).getAllByRole("button", { name: "Close" }).at(-1)!);
  expect(onClose).toHaveBeenCalled();
});
