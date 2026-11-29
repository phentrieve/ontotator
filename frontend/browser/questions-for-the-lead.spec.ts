/**
 * Issue 597 (rollout step 2 of #561): the lead sees questions in the usual places.
 * - A question that pauses its asker's task is a decision on Documents: "Answer question…" opens it on Questions.
 * - A question that does not pause is no decision; the text card shows each open question as a notice.
 * - History names each question and its answer.
 * - The asker: "Answer from the lead" in My tasks and a notice in the task until "Show the answer".
 * Screenshots for human review only (never baselines): ONTOTATOR_SHOTS_DIR, else build/questions-for-the-lead.
 */
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { activityLines, documentsReady, documentsTab, rowAction, textCard } from "./documentsHelpers";
import { loginThroughForm } from "./helpers";
import { leadScenario, type LeadPerson, type LeadScenario } from "./leadWorkflowHelpers";

test.setTimeout(240_000);
test.use({ actionTimeout: 15_000, deviceScaleFactor: 2 });

const QUESTION = "I cannot go on without knowing: is muscular hypotonia meant here?";
const ANSWER = "Yes, muscular hypotonia is meant.";
/** The scenario's question on case-0102 (it does not pause). */
const ASKED = "The source says hypotonia. Should it read muscular hypotonia here?";

async function shot(page: Page, name: string) {
  const dir = process.env.ONTOTATOR_SHOTS_DIR ?? resolve(test.info().config.rootDir, "../../build/questions-for-the-lead");
  mkdirSync(dir, { recursive: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${name}: no horizontal scroll`).toBe(true);
  await page.screenshot({ path: resolve(dir, `${name}.png`) });
}

function consoleErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("pageerror", error => errors.push(error.message));
  return errors;
}

async function login(page: Page, s: LeadScenario, who: LeadPerson) {
  await page.goto("about:blank");
  await page.context().clearCookies();
  if (who !== "lead") return loginThroughForm(page, s.users[who], s.display_names[who]);
  await loginThroughForm(page, s.users.lead, s.display_names.lead, { lastProject: s.project });
}

async function openReview(page: Page, assignmentId: number) {
  await page.goto(`/#/tasks/${assignmentId}`);
  await expect(page.getByRole("region", { name: "Translation review" })).toBeVisible();
}

async function askWithPause(page: Page) {
  await page.locator(".ask-lead-entry").click();
  const ask = page.getByRole("dialog", { name: "Ask the lead" });
  await ask.getByRole("textbox", { name: /Your question/ }).fill(QUESTION);
  await ask.getByRole("checkbox", { name: "Pause my task until the lead answers" }).check();
  await ask.getByRole("button", { name: "Send question" }).click();
  await expect(ask).toHaveCount(0);
  await expect(page.locator(".paused-notice")).toBeVisible();
}

/** The text card of a case's de text, opened through the URL (the table and the narrow cards alike). */
async function openCard(page: Page, s: LeadScenario, caseId: string) {
  await page.goto(`/#/projects/${encodeURIComponent(s.project)}/documents?panel=${encodeURIComponent(`${caseId}:de`)}`);
  await documentsReady(page);
  const card = textCard(page, caseId, "de");
  await expect(card).toBeVisible();
  return card;
}

const notice = (page: Page) => page.locator(".notice").filter({ has: page.locator(".task-question-notice") });

for (const width of [1440, 390] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`${width} px, ${scheme}: a pausing question is a decision, the card notices questions, History and the asker's notice`, async ({ page }) => {
      await page.setViewportSize(width === 1440 ? { width, height: 900 } : { width, height: 844 });
      await page.emulateMedia({ colorScheme: scheme });
      const errors = consoleErrors(page);
      const s = await leadScenario(page, "QUESTION_FOR_LEAD");
      const cases = s.cases!, tasks = s.tasks!;
      const tag = `${width}-${scheme}`;

      // The asker of case-0102 sees their open question above the review (it does not pause).
      await login(page, s, "ana");
      await openReview(page, tasks.asked);
      await expect(notice(page)).toContainText(`Your question “${ASKED}” waits for the lead's answer. You can keep working.`);
      // case-0101: a question that pauses has the paused banner, not the notice.
      await openReview(page, tasks.ask);
      await askWithPause(page);
      await expect(notice(page)).toHaveCount(0);

      // The lead: case-0101 needs a decision, case-0102 does not.
      await login(page, s, "lead");
      await documentsReady(page);
      await documentsTab(page, "Needs your decision").click();
      await expect(rowAction(page, "Answer question…", cases.ask, "de")).toBeVisible();
      await expect(page.getByRole("button", { name: `Text ${cases.asked} de`, exact: true })).toHaveCount(0);
      await shot(page, `documents-${tag}`);

      // The text card: the question's notice with the step.
      const card = await openCard(page, s, cases.ask);
      const banner = card.locator(".text-card-banner").filter({ hasText: "Open question to the lead" });
      await expect(banner.locator(".text-card-banner-title")).toHaveText(`Open question to the lead: ${QUESTION}`);
      await expect(banner).toContainText("Their task is paused until you answer.");
      await shot(page, `card-pausing-${tag}`);

      // A question that does not pause: the notice links to it.
      const other = await openCard(page, s, cases.asked);
      const otherBanner = other.locator(".text-card-banner").filter({ hasText: "Open question to the lead" });
      await expect(otherBanner).toContainText("Their task stays open.");
      await expect(otherBanner.getByRole("link", { name: `Answer question…, ${ASKED}` })).toBeVisible();
      await shot(page, `card-open-${tag}`);

      // "Answer question…" in the row opens the question on Questions; the lead answers it there.
      await page.goto(`/#/projects/${encodeURIComponent(s.project)}/documents`);
      await documentsReady(page);
      await documentsTab(page, "Needs your decision").click();
      await rowAction(page, "Answer question…", cases.ask, "de").click();
      await expect(page.getByRole("heading", { name: "Questions", level: 1 })).toBeVisible();
      const item = page.getByRole("listitem").filter({ hasText: QUESTION });
      await item.getByRole("button", { name: "Answer…" }).click();
      const answer = page.getByRole("dialog", { name: /^Answer Ana Weber/ });
      await answer.getByRole("textbox", { name: /Your answer/ }).fill(ANSWER);
      await answer.getByRole("button", { name: "Send answer" }).click();
      await expect(answer).toHaveCount(0);

      // The decision is gone; History names the question and the answer.
      const answered = await openCard(page, s, cases.ask);
      await expect(answered.locator(".text-card-banner").filter({ hasText: "Open question to the lead" })).toHaveCount(0);
      await answered.getByRole("button", { name: /^History \(\d+\)$/ }).click();
      await expect(activityLines(answered).filter({ hasText: "question asked by Ana Weber" })).toContainText(QUESTION);
      await expect(activityLines(answered).filter({ hasText: "answered by you" })).toContainText(ANSWER);
      await shot(page, `history-${tag}`);

      // The asker: "Answer from the lead" in My tasks, the notice in the task until "Show the answer".
      await login(page, s, "ana");
      await page.goto("/#/?status=all");
      const row = page.getByTestId("task-row").filter({ hasText: cases.ask });
      await expect(row.getByText("Answer from the lead")).toBeVisible();
      await openReview(page, tasks.ask);
      await expect(notice(page)).toContainText(`The lead answered your question “${QUESTION}”.`);
      await shot(page, `task-answered-${tag}`);
      await notice(page).getByRole("button", { name: "Show the answer" }).click();
      await expect(notice(page)).toHaveCount(0);
      await expect(page.locator("#task-questions-heading")).toBeFocused();
      await page.goto("/#/?status=all");
      await expect(page.getByTestId("task-row").filter({ hasText: cases.ask }).getByText("Answer from the lead")).toHaveCount(0);
      expect(errors).toEqual([]);
    });
  }
}
