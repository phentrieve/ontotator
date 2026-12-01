import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api, type ProblemReportView } from "../../src/api/client";
import { taskQuestionNotice } from "../../src/questions/labels";
import { TaskQuestionNotice } from "../../src/questions/TaskQuestionNotice";
import type { TaskQuestions } from "../../src/questions/useTaskQuestions";
import { report } from "../problems/fixtures";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

// Issue 597: the task's notice of the asker's questions to the lead.
const question = (over: Partial<ProblemReportView> = {}): ProblemReportView => report({
  kind: "question", reason: "Is the short form meant?", pauses: false, held_assignment_ids: [], holds: [], task: "translation_review", ...over,
});
const answered = (over: Partial<ProblemReportView> = {}) => question({ state: "resolved", answer: "Yes.", answered_at: "2026-11-20T10:00:00Z", answered: true, ...over });
const state = (questions: ProblemReportView[]): TaskQuestions => ({ questions, error: undefined, reload: vi.fn(async () => undefined), put: vi.fn() });
const same = (text: string) => text;

it("names an unread answer first, then open questions that do not pause, else nothing", () => {
  expect(taskQuestionNotice([question(), answered({ report_id: "a-1" })], same))
    .toEqual({ kind: "answered", text: "The lead answered your question “Is the short form meant?”.", reportId: "a-1" });
  expect(taskQuestionNotice([answered({ report_id: "a-1" }), answered({ report_id: "a-2" })], same)?.text).toBe("The lead answered 2 of your questions.");
  expect(taskQuestionNotice([question({ report_id: "q-1" })], same))
    .toEqual({ kind: "open", text: "Your question “Is the short form meant?” waits for the lead's answer. You can keep working.", reportId: "q-1" });
  expect(taskQuestionNotice([question(), question()], same)?.text).toBe("2 of your questions wait for the lead's answer. You can keep working.");
  // A read answer and a question that pauses the task (the paused banner says it) give no notice.
  const pausing = question({ holds: [{ hold_id: "h", assignment_id: 1, active: true } as NonNullable<ProblemReportView["holds"]>[number]], assignment_id: 1 });
  expect(taskQuestionNotice([answered({ answered: false }), pausing], same)).toBeNull();
  expect(taskQuestionNotice([], same)).toBeNull();
});

it("Show the answer brings the questions into view and reads the answer", async () => {
  const seen = answered({ report_id: "a-1", answered: false });
  const mark = vi.spyOn(api, "markProblemReportSeen").mockResolvedValue(seen);
  const onShow = vi.fn();
  const value = state([answered({ report_id: "a-1" })]);
  render(<TaskQuestionNotice state={value} onShow={onShow} />);
  expect(screen.getByRole("status").textContent).toContain("The lead answered your question “Is the short form meant?”.");
  fireEvent.click(screen.getByRole("button", { name: "Show the answer" }));
  expect(onShow).toHaveBeenCalled();
  expect(mark).toHaveBeenCalledWith("a-1");
  await waitFor(() => expect(value.put).toHaveBeenCalledWith(seen));
});

it("closing an open question's notice reads nothing", () => {
  const mark = vi.spyOn(api, "markProblemReportSeen");
  render(<TaskQuestionNotice state={state([question({ report_id: "q-1" })])} onShow={vi.fn()} />);
  expect(screen.queryByRole("button", { name: "Show the answer" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Dismiss message" }));
  expect(screen.queryByRole("status")).toBeNull();
  expect(mark).not.toHaveBeenCalled();
});

it("suppresses the open-question 'You can keep working' notice while the task is held, keeping unread answers (issue 683)", () => {
  expect(taskQuestionNotice([question({ report_id: "q-1" })], same, { held: true })).toBeNull();
  expect(taskQuestionNotice([answered({ report_id: "a-1" }), question({ report_id: "q-1" })], same, { held: true }))
    .toEqual({ kind: "answered", text: "The lead answered your question “Is the short form meant?”.", reportId: "a-1" });
  const { rerender } = render(<TaskQuestionNotice state={state([question({ report_id: "q-1" })])} held onShow={vi.fn()} />);
  expect(screen.queryByRole("status")).toBeNull();
  rerender(<TaskQuestionNotice state={state([answered({ report_id: "a-1" })])} held onShow={vi.fn()} />);
  expect(screen.getByRole("status").textContent).toContain("The lead answered your question");
});
