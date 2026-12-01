import { useState } from "react";
import { api, type ProblemReportView } from "../api/client";
import { reportTitle } from "../problems/labels";
import { Button, InlineMessage } from "../ui";
import { SHOW_ANSWER, taskQuestionNotice } from "./labels";
import type { TaskQuestions } from "./useTaskQuestions";

/**
 * The task's notice of the asker's questions to the lead (issue 597), above the review: "The lead answered your
 * question “…”." with "Show the answer", or, while nothing is answered, "Your question “…” waits for the lead's answer.
 * You can keep working." A question that pauses the task has the paused banner instead. "Show the answer" and closing
 * the notice read the answer: My tasks then no longer says "Answer from the lead". An open question's notice closes
 * for this visit only.
 */
export function TaskQuestionNotice({ state, held = false, onShow }: {
  state: TaskQuestions;
  /** The task is paused (by a question, a report or the lead): suppress the "You can keep working." open-question notice. */
  held?: boolean;
  /** Brings "Questions to the lead" into view. */
  onShow: () => void;
}): JSX.Element | null {
  const [closed, setClosed] = useState<string | null>(null);
  const notice = taskQuestionNotice(state.questions ?? [], text => reportTitle(text), { held });
  if (!notice || closed === `${notice.kind}:${notice.reportId}`) return null;
  const read = () => {
    for (const question of state.questions ?? []) {
      if (!question.answered) continue;
      void api.markProblemReportSeen(question.report_id).then((value: ProblemReportView) => state.put(value), () => undefined);
    }
  };
  const close = () => { setClosed(`${notice.kind}:${notice.reportId}`); if (notice.kind === "answered") read(); };
  return <InlineMessage tone="info" onDismiss={close}>
    <span className="task-question-notice">{notice.text}{" "}
      {notice.kind === "answered" && <Button size="sm" onClick={() => { onShow(); read(); }}>{SHOW_ANSWER}</Button>}
    </span>
  </InlineMessage>;
}
