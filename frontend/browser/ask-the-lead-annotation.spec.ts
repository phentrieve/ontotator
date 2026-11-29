/**
 * Issue 597 (rollout step 4 of #561): "Ask the lead" in an annotation and a consolidation.
 * - Annotation: More › Ask the lead… right after Report a text problem…; the passage is the marked text span; no
 *   proposed wording. The question and the lead's answer show under "Questions to the lead" in the findings panel,
 *   the notice above the text says the lead answered, and My tasks shows "Answer from the lead".
 * - Consolidation: Ask the lead… in the header before Report a text problem; the passage is the selected group's.
 * - The two dialogs name each other.
 * Screenshots for human review only (never baselines): ONTOTATOR_SHOTS_DIR, else build/ask-the-lead-annotation.
 */
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import type { components } from "../src/api/generated";
import { authenticatedRequest, loginExisting, selectText } from "./helpers";
import { problemReportScenario } from "./problemReportHelpers";

type ProblemReport = components["schemas"]["ProblemReportView"];

test.setTimeout(240_000);
test.use({ actionTimeout: 15_000, deviceScaleFactor: 2 });

const QUESTION = "Is the hypotonia meant as a finding of the patient here?";
const ANSWER = "Yes, annotate it as a finding of the patient.";
const ASK_NAMES_PROBLEM = "Is the text itself unusable, for example cut off or the wrong text? Use Report a text problem instead: it pauses your task.";
const PROBLEM_NAMES_ASK = "Only a question or a doubt? Use Ask the lead instead: your task stays open.";

async function shot(page: Page, name: string) {
  const dir = process.env.ONTOTATOR_SHOTS_DIR ?? resolve(test.info().config.rootDir, "../../build/ask-the-lead-annotation");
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

/** The lead answers the newest open question of the project through the API. */
async function answerAsLead(page: Page, project: string, lead: string) {
  await page.goto("about:blank");
  await page.context().clearCookies();
  await loginExisting(page, lead);
  const listed = await authenticatedRequest(page, `/api/v1/projects/${encodeURIComponent(project)}/problem-reports?kind=question&state=open`);
  expect(listed.ok(), await listed.text()).toBeTruthy();
  const body = await listed.json() as ProblemReport[] | { items: ProblemReport[] };
  const open = Array.isArray(body) ? body : body.items;
  expect(open).toHaveLength(1);
  const answered = await authenticatedRequest(page, `/api/v1/problem-reports/${open[0].report_id}/actions`, "POST", {
    request_id: crypto.randomUUID(), expected_revision: open[0].revision, action: "answer", reason: ANSWER, assignment_ids: [], take_proposed_text: false,
  });
  expect(answered.ok(), await answered.text()).toBeTruthy();
  return open[0];
}

const questions = (page: Page) => page.getByRole("region", { name: "Questions to the lead" });
const notice = (page: Page) => page.locator(".notice").filter({ has: page.locator(".task-question-notice") });

for (const [width, scheme] of [[1440, "light"], [390, "dark"]] as const) {
  test(`${width} px, ${scheme}: annotation asks from More with the marked span; the answer shows in the findings panel`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 700 ? 844 : 900 });
    await page.emulateMedia({ colorScheme: scheme });
    const errors = consoleErrors(page);
    const s = await problemReportScenario(page, "base");
    await loginExisting(page, s.users.reporter);
    await page.goto(`/#/tasks/${s.tasks.reporter}`);
    await expect(page.locator(".text-container")).toBeVisible();
    // No question yet: nothing under the findings.
    await expect(questions(page)).toHaveCount(0);

    // Mark a passage (a new finding's span), then More › Ask the lead….
    const text = await page.locator(".text-container").innerText();
    const passage = text.trim().split(/\s+/).slice(0, 2).join(" ");
    const start = text.indexOf(passage);
    await selectText(page, start, start + passage.length);
    await page.getByRole("button", { name: "More actions", exact: true }).click();
    const items = await page.getByRole("menuitem").evaluateAll(nodes => nodes.map(node => node.getAttribute("aria-label") ?? node.textContent ?? ""));
    expect(items.indexOf("Ask the lead…")).toBe(items.findIndex(item => item.startsWith("Report a text problem…")) + 1);
    await page.getByRole("menuitem", { name: "Ask the lead…" }).click();
    const ask = page.getByRole("dialog", { name: "Ask the lead" });
    await expect(ask.getByRole("textbox", { name: /Passage you ask about/ })).toHaveValue(passage);
    await expect(ask.getByRole("textbox", { name: /Your wording/ })).toHaveCount(0);
    await expect(ask.getByText(ASK_NAMES_PROBLEM)).toBeVisible();
    await ask.getByRole("textbox", { name: /Your question/ }).fill(QUESTION);
    await shot(page, `annotation-ask-${width}-${scheme}`);
    await ask.getByRole("button", { name: "Send question" }).click();
    await expect(ask).toHaveCount(0);
    if (width < 700) await page.getByRole("button", { name: /^Findings/ }).click();
    await expect(questions(page)).toContainText("Waiting for the lead's answer");
    await expect(questions(page)).toContainText(QUESTION);
    await expect(questions(page)).toContainText(passage);
    await expect(questions(page).getByRole("button", { name: "Ask the lead…" })).toHaveCount(0);
    await expect(notice(page)).toContainText("waits for the lead's answer. You can keep working.");

    // "Report a text problem" names "Ask the lead" while the task is open.
    await page.getByRole("button", { name: "More actions", exact: true }).click();
    await page.getByRole("menuitem", { name: /^Report a text problem…/ }).click();
    const report = page.getByRole("dialog", { name: "New problem report" });
    await expect(report.getByText(PROBLEM_NAMES_ASK)).toBeVisible();
    await report.getByRole("button", { name: "Cancel" }).click();

    await answerAsLead(page, s.project, s.users.lead);

    // The asker: "Answer from the lead" in My tasks, the notice and the answer in the findings panel.
    await page.goto("about:blank");
    await page.context().clearCookies();
    await loginExisting(page, s.users.reporter);
    await page.goto("/#/?status=all");
    await expect(page.getByText("Answer from the lead").first()).toBeVisible();
    await page.goto(`/#/tasks/${s.tasks.reporter}`);
    await expect(notice(page)).toContainText(`The lead answered your question “${QUESTION}”.`);
    await shot(page, `annotation-answered-notice-${width}-${scheme}`);
    await notice(page).getByRole("button", { name: "Show the answer" }).click();
    await expect(page.locator("#task-questions-heading")).toBeFocused();
    await expect(questions(page)).toContainText(`Answer from the lead: ${ANSWER}`);
    await shot(page, `annotation-answer-${width}-${scheme}`);
    expect(errors).toEqual([]);
  });

  test(`${width} px, ${scheme}: consolidation asks from the header with the selected group's passage`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 700 ? 844 : 900 });
    await page.emulateMedia({ colorScheme: scheme });
    const errors = consoleErrors(page);
    const response = await page.request.post("/__test_consolidation__", { params: { started: "true", consolidator: "adj" }, timeout: 120_000 });
    expect(response.ok(), await response.text()).toBeTruthy();
    const s = await response.json() as { project: string; users: Record<string, string>; assignment_id: number };
    await loginExisting(page, s.users.adj);
    await page.goto(`/#/tasks/${s.assignment_id}`);
    await expect(page.locator(".cons-group-expanded")).toBeVisible();
    const group = ((await page.locator(".cons-group-expanded .cons-group-title").textContent()) ?? "").trim();
    const header = page.locator(".cons-header-actions");
    const ask = header.getByRole("button", { name: "Ask the lead…" });
    await expect(ask).toBeVisible();
    expect(await ask.evaluate(button => {
      const report = [...button.parentElement!.querySelectorAll("button")].find(other => /^Report a text problem/.test(other.textContent ?? ""));
      return !!report && !!(button.compareDocumentPosition(report) & Node.DOCUMENT_POSITION_FOLLOWING);
    })).toBe(true);
    await shot(page, `consolidation-header-${width}-${scheme}`);
    await ask.click();
    const dialog = page.getByRole("dialog", { name: "Ask the lead" });
    await expect(dialog.getByRole("textbox", { name: /Passage you ask about/ })).toHaveValue(group);
    await expect(dialog.getByRole("textbox", { name: /Your wording/ })).toHaveCount(0);
    await dialog.getByRole("textbox", { name: /Your question/ }).fill(QUESTION);
    await dialog.getByRole("button", { name: "Send question" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(questions(page)).toContainText("Waiting for the lead's answer");
    await expect(notice(page)).toContainText("waits for the lead's answer. You can keep working.");
    await questions(page).scrollIntoViewIfNeeded();
    await shot(page, `consolidation-asked-${width}-${scheme}`);

    await answerAsLead(page, s.project, s.users.lead);
    await page.goto("about:blank");
    await page.context().clearCookies();
    await loginExisting(page, s.users.adj);
    await page.goto(`/#/tasks/${s.assignment_id}`);
    await expect(notice(page)).toContainText(`The lead answered your question “${QUESTION}”.`);
    await notice(page).getByRole("button", { name: "Show the answer" }).click();
    await expect(page.locator("#task-questions-heading")).toBeFocused();
    await expect(questions(page)).toContainText(`Answer from the lead: ${ANSWER}`);
    await shot(page, `consolidation-answer-${width}-${scheme}`);
    expect(errors).toEqual([]);
  });
}
