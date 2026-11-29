/**
 * Issues 554, 555 and 556 (design rule "Panels and actions", docs/design.md): ranked actions instead of overloaded
 * panels, in the real app.
 * - Resolve… opens a dialog: what the reviewer said first, one primary action (two for a query), the rest under
 *   "Other ways…" with one line each; a query shows the proposed text on demand before the decision.
 * - "Edit the translation…" is the one edit action of an accepted version; it asks what changes, with the
 *   consequence of each answer, before the typo-fix or correction dialog opens. No hint line under the buttons.
 * - Text card, Translation part: what Review On and Off mean is behind the (?) of Review; a version not reviewed yet shows
 *   one edit action, Accept this version… and Upload a corrected text… sit under "Other ways…".
 * - Translation dialogs (Translation reviews, Ask a reviewer to correct…, Upload a corrected text…, Correct it myself):
 *   no line under the fields or next to the buttons; a greyed primary says why as its description and tooltip.
 * - Editor, findings panel and details column: a greyed "Add finding without a text span", "Remove" (last mention) and
 *   "Save decision" (unresolved without a reason) say why as their description and tooltip, not as a line under them.
 * Keyboard: focus on the primary action, the menu by arrow keys, Escape back. At 1440 px (deviceScaleFactor 2), at
 * 390 px and in the dark theme: no console errors, no horizontal page scroll, no axe violations in the dialogs.
 */
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { documentsReady, editTranslation, openTextCard, otherVersionAction, rowAction, showSegment, textNamePattern, textVersionItems } from "./documentsHelpers";
import { authenticatedRequest, loginAs, loginThroughForm, openCase, selectText } from "./helpers";
import { leadScenario, type LeadScenario } from "./leadWorkflowHelpers";

test.setTimeout(180_000);
test.use({ actionTimeout: 15_000, deviceScaleFactor: 2 });

const WIDE = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };
const esc = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Screenshots for the design sign-off only (never baselines); ONTOTATOR_SHOTS_DIR overrides the folder. */
async function shot(page: Page, name: string) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${name}: no horizontal scroll`).toBe(true);
  const dir = process.env.ONTOTATOR_SHOTS_DIR ?? resolve(test.info().config.rootDir, "../../build/panels-design/evidence");
  mkdirSync(dir, { recursive: true });
  await page.screenshot({ path: resolve(dir, `${name}.png`) });
}

function consoleErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("pageerror", error => errors.push(error.message));
  return errors;
}

async function loginLead(page: Page, s: LeadScenario) {
  await loginThroughForm(page, s.users.lead, s.display_names.lead, { lastProject: s.project });
  await expect(page).toHaveURL(new RegExp(`#/projects/${esc(s.project)}/documents`));
  await documentsReady(page);
}

async function axe(page: Page): Promise<string[]> {
  const results = await new AxeBuilder({ page }).include(".ui-dialog").analyze();
  return results.violations.flatMap(v => v.nodes.map(n => `${v.id} ${n.target.join(" ")}`));
}

test("1440 px: Resolve… on a rejected translation is a dialog with one primary action and Other ways…", async ({ page }) => {
  await page.setViewportSize(WIDE);
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "REJECTED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.rejected;
  await loginLead(page, s);
  await rowAction(page, "Resolve…", caseId, "de").click();
  const dialog = page.getByRole("dialog", { name: textNamePattern("Resolve rejected translation, ", caseId, "de") });
  // What the reviewer said comes first; nothing is explained under the buttons.
  await expect(dialog).toContainText("Ana Weber rejected this translation.");
  await expect(dialog.locator(".field-hint, .form-hint, .action-reason")).toHaveCount(0);
  const primary = dialog.getByRole("button", { name: "Correct it myself (counts as accepted)…", exact: true });
  await expect(primary).toBeFocused();
  await expect(primary).toHaveClass(/btn-primary/);
  expect(await axe(page)).toEqual([]);
  await shot(page, "resolve-rejected-1440");

  // Other ways… by keyboard: Shift+Tab twice (Cancel, Other ways…), ArrowDown opens at the first item.
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Shift+Tab");
  const other = dialog.getByRole("button", { name: textNamePattern("Other ways to resolve ", caseId, "de") });
  await expect(other).toBeFocused();
  await page.keyboard.press("ArrowDown");
  const menu = page.getByRole("menu");
  await expect(menu.getByRole("menuitem").first()).toBeFocused();
  await expect(menu.getByRole("menuitem", { name: "Reopen Ana Weber's review…", exact: true })).toHaveAccessibleDescription("Ana Weber reviews v1 again, from its current text.");
  await expect(menu.getByRole("menuitem", { name: "Assign a new review…", exact: true })).toHaveAccessibleDescription("Another reviewer reviews v1.");
  await expect(menu.getByRole("menuitem", { name: "Discard the de translation…", exact: true })).toHaveAccessibleDescription("Its versions are marked as discarded. Nothing is deleted.");
  expect(await axe(page)).toEqual([]);
  await shot(page, "resolve-rejected-other-ways-1440");
  // Escape closes the menu, focus goes back to Other ways…; a second Escape closes the dialog, focus back on the row.
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(other).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(rowAction(page, "Resolve…", caseId, "de")).toBeFocused();
  expect(errors).toEqual([]);
});

test("1440 px: Resolve… on a legacy queried translation shows the question and the proposed text before the two decisions", async ({ page }) => {
  await page.setViewportSize(WIDE);
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "QUERIED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.take_text;
  await loginLead(page, s);
  await rowAction(page, "Resolve…", caseId, "de").click();
  const dialog = page.getByRole("dialog", { name: textNamePattern("Resolve queried translation, ", caseId, "de") });
  await expect(dialog).toContainText("Ana Weber asked a question about this translation.");
  await expect(dialog.locator(".modal-actions").getByRole("button")).toHaveText(["Other ways…", "Cancel", "Accept v1 as it is…", "Accept the reviewer’s text as v2…"]);
  await dialog.getByText("Show the proposed text (1 passage changed)", { exact: true }).click();
  await expect(dialog.getByRole("region", { name: "Ana Weber’s proposed text, changes to v1", exact: true }).locator("ins")).toHaveText(/muscular/);
  expect(await axe(page)).toEqual([]);
  await shot(page, "resolve-queried-1440");
  expect(errors).toEqual([]);
});

test("1440 px: Edit the translation… asks what changes, then opens the way that fits", async ({ page }) => {
  await page.setViewportSize(WIDE);
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "ACCEPTED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.accepted;
  await loginLead(page, s);
  const card = await openTextCard(page, caseId, "de");
  const [v1] = await (await textVersionItems(card, 1)).all();
  await expect(v1.locator(".text-version-actions").getByRole("button")).toHaveText(["Edit the translation…", "Other ways…", "Translation reviews"]);
  await expect(v1.locator(".text-version-hint")).toHaveCount(0);
  await shot(page, "version-row-1440");

  const edit = v1.getByRole("button", { name: `Edit the translation v1 of ${caseId} de…`, exact: true });
  await edit.click();
  const choice = page.getByRole("dialog", { name: `Edit the translation, ${caseId} de v1`, exact: true });
  const typos = choice.getByRole("radio", { name: "Only spelling, spacing or grammar", exact: true });
  const meaning = choice.getByRole("radio", { name: "The meaning changes", exact: true });
  await expect(typos).toHaveAccessibleDescription("The meaning stays. No review; submitted annotations move to v2.");
  await expect(meaning).toHaveAccessibleDescription("v2 is reviewed again. Annotations stay on v1; you handle the text change after.");
  // Nothing is chosen for the lead; Continue without a choice says so in place.
  await choice.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(choice.getByText("Choose what changes.", { exact: true })).toBeVisible();
  expect(await axe(page)).toEqual([]);
  // Keyboard: the radios by arrow keys, Continue opens the way.
  await typos.focus();
  await page.keyboard.press("Space");
  await expect(typos).toBeChecked();
  await shot(page, "edit-choice-1440");
  await choice.getByRole("button", { name: "Continue", exact: true }).click();
  const fix = page.getByRole("dialog", { name: `Fix typos (no review), ${caseId} de v1`, exact: true });
  await expect(fix.getByRole("textbox", { name: "Corrected text", exact: true })).toBeVisible();
  // Issue 556: the explanations behind (?) pass axe opened as well.
  await fix.getByRole("button", { name: "Help: What did you fix?", exact: true }).click();
  await fix.getByRole("button", { name: "Help: After saving", exact: true }).click();
  expect(await axe(page)).toEqual([]);
  await fix.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(fix).toHaveCount(0);
  // Focus goes back to the button that started it.
  await expect(edit).toBeFocused();

  await edit.click();
  await choice.getByRole("radio", { name: "The meaning changes", exact: true }).check();
  await choice.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("dialog", { name: `Correct it myself, ${caseId} de v1, accepted`, exact: true })).toContainText("The corrected text becomes v2 and is reviewed again.");
  expect(errors).toEqual([]);
});

test("390 px: the Resolve dialog and its menu fit the phone", async ({ page }) => {
  await page.setViewportSize(PHONE);
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "QUERIED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.take_text;
  await loginLead(page, s);
  await rowAction(page, "Resolve…", caseId, "de").click();
  const dialog = page.getByRole("dialog", { name: textNamePattern("Resolve queried translation, ", caseId, "de") });
  await expect(dialog).toContainText("Ana Weber asked a question about this translation.");
  await expect(dialog.getByRole("button", { name: "Accept the reviewer’s text as v2…", exact: true })).toBeVisible();
  const box = (await dialog.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(PHONE.width);
  await shot(page, "resolve-queried-390");
  await dialog.getByRole("button", { name: textNamePattern("Other ways to resolve ", caseId, "de") }).click();
  const menu = (await page.getByRole("menu").boundingBox())!;
  expect(menu.x).toBeGreaterThanOrEqual(0);
  expect(menu.x + menu.width).toBeLessThanOrEqual(PHONE.width);
  await shot(page, "resolve-queried-other-ways-390");
  expect(errors).toEqual([]);
});

test("dark theme: the Resolve dialog keeps its contrast", async ({ page }) => {
  await page.setViewportSize(WIDE);
  await page.emulateMedia({ colorScheme: "dark" });
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "QUERIED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.take_text;
  await loginLead(page, s);
  await rowAction(page, "Resolve…", caseId, "de").click();
  const dialog = page.getByRole("dialog", { name: textNamePattern("Resolve queried translation, ", caseId, "de") });
  await dialog.getByText("Show the proposed text (1 passage changed)", { exact: true }).click();
  await expect(dialog.getByRole("region", { name: "Ana Weber’s proposed text, changes to v1", exact: true })).toBeVisible();
  expect(await axe(page)).toEqual([]);
  await shot(page, "resolve-queried-dark-1440");
  expect(errors).toEqual([]);
});

test("text card, Translation: Review explains itself on demand, the version's other ways sit in one menu", async ({ page }) => {
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "ACCEPTED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.unreviewed;
  await page.setViewportSize(WIDE);
  await loginLead(page, s);
  for (const [viewport, scheme, name] of [[WIDE, "light", "1440"], [WIDE, "dark", "dark-1440"], [PHONE, "light", "390"], [PHONE, "dark", "dark-390"]] as const) {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ colorScheme: scheme });
    const card = await openTextCard(page, caseId, "de");
    await showSegment(card, "Translation");
    const part = card.getByRole("region", { name: "Translation", exact: true });
    // No line under the Review choices: the meaning is the choices' description and opens behind the (?).
    const review = part.getByRole("radiogroup", { name: "Review", exact: true });
    const meaning = "On: a person reviews the translation before annotation. Off: the translation is annotated as it is.";
    await expect(review).toHaveAccessibleDescription(meaning);
    await expect(part.getByText(meaning, { exact: true })).toBeHidden();
    const help = part.getByRole("button", { name: "Help: Review", exact: true });
    await help.click();
    await expect(part.getByText(meaning, { exact: true })).toBeVisible();
    const [v1] = await (await textVersionItems(card, 1)).all();
    await expect(v1.locator(".text-version-actions").getByRole("button")).toHaveText(["Fix typos (no review)…", "Other ways…", "Translation reviews"]);
    expect(await axe(page)).toEqual([]);
    await shot(page, `card-translation-${name}`);
    await help.press("Escape");
    await expect(help).toHaveAttribute("aria-expanded", "false");
    await v1.getByRole("button", { name: `Other ways to change v1 of ${caseId} de`, exact: true }).click();
    const menu = page.getByRole("menu", { name: `Other ways to change v1 of ${caseId} de`, exact: true });
    await expect(menu.getByRole("menuitem")).toHaveCount(2);
    await expect(menu.getByRole("menuitem", { name: "Accept this version…", exact: true }))
      .toHaveAccessibleDescription("Checked elsewhere: you accept it with a reason, without a review here.");
    const box = (await menu.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(viewport.width);
    await shot(page, `card-translation-other-ways-${name}`);
    await page.keyboard.press("Escape");
  }
  expect(errors).toEqual([]);
});

test("translation dialogs: no line under the fields or next to the buttons; greyed actions say why on demand", async ({ page }) => {
  const errors = consoleErrors(page);
  const s = await leadScenario(page, "ACCEPTED_TRANSLATION_FOR_LEAD");
  const caseId = s.cases!.accepted;
  await page.setViewportSize(WIDE);
  await loginLead(page, s);
  const hints = ".field-hint, .form-hint, .action-reason, .dialog-footer-reason";
  for (const [viewport, scheme, name] of [[WIDE, "light", "1440"], [WIDE, "dark", "dark-1440"], [PHONE, "light", "390"], [PHONE, "dark", "dark-390"]] as const) {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ colorScheme: scheme });
    const card = await openTextCard(page, caseId, "de");

    // Translation reviews: the title names the text and version, not the document id.
    let [v1] = await (await textVersionItems(card, 1)).all();
    await v1.getByRole("button", { name: "Translation reviews for v1", exact: true }).click();
    const reviews = page.getByRole("dialog", { name: `Translation reviews, ${caseId} de v1`, exact: true });
    await expect(reviews.getByRole("listitem").first()).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await shot(page, `translation-reviews-${name}`);
    await reviews.getByRole("button", { name: "Close", exact: true }).last().click();
    await expect(reviews).toHaveCount(0);

    // Ask a reviewer to correct…: Cancel, then the greyed primary whose reason is its description, not a footer line.
    [v1] = await (await textVersionItems(card, 1)).all();
    await otherVersionAction(page, v1, `v1 of ${caseId} de`, "Ask a reviewer to correct…");
    const ask = page.getByRole("dialog", { name: /^Ask a reviewer to correct, / });
    const footer = ask.locator(".modal-actions");
    await expect(footer.getByRole("button")).toHaveText(["Cancel", "Ask the reviewer"]);
    const primary = footer.getByRole("button", { name: "Ask the reviewer", exact: true });
    await expect(primary).toHaveAccessibleDescription("Choose a reviewer and enter a reason.");
    await expect(ask.getByText("Choose a reviewer and enter a reason.", { exact: true })).toBeHidden();
    await expect(ask.locator(hints)).toHaveCount(0);
    await primary.focus();
    await expect(ask.getByText("Choose a reviewer and enter a reason.", { exact: true })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await shot(page, `ask-reviewer-${name}`);
    await footer.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(ask).toHaveCount(0);

    // Upload a corrected text…: one line on what the text becomes; the file rule behind a (?); Check changes says why it is greyed.
    [v1] = await (await textVersionItems(card, 1)).all();
    await otherVersionAction(page, v1, `v1 of ${caseId} de`, "Upload a corrected text…");
    const upload = page.getByRole("dialog", { name: `Upload a corrected text, ${caseId} de v1`, exact: true });
    await expect(upload.getByText("The text becomes v2, a correction of v1, and starts with review On.", { exact: true })).toBeVisible();
    await expect(upload.locator(hints)).toHaveCount(0);
    const check = upload.getByRole("button", { name: "Check changes", exact: true });
    await expect(check).toHaveAccessibleDescription("Paste the text first.");
    await expect(upload.locator(".modal-actions").getByRole("button")).toHaveText(["Cancel", "Check changes"]);
    expect(await axe(page)).toEqual([]);
    await shot(page, `upload-${name}`);
    await upload.getByRole("radio", { name: "Choose file", exact: true }).check({ force: true });
    await upload.getByRole("button", { name: "Help: Text file", exact: true }).click();
    await expect(upload.getByText("One UTF-8 text file (.txt). The file name does not matter here.", { exact: true })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await upload.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(upload).toHaveCount(0);

    // Correct it myself: what follows in the first line, no hint under the warning.
    [v1] = await (await textVersionItems(card, 1)).all();
    await editTranslation(page, v1, caseId, "meaning");
    const correct = page.getByRole("dialog", { name: `Correct it myself, ${caseId} de v1, accepted`, exact: true });
    await expect(correct).toContainText("The corrected text becomes v2 and is reviewed again.");
    await expect(correct.getByText("Annotation has work on v1.", { exact: true })).toBeVisible();
    await expect(correct.locator(hints)).toHaveCount(0);
    expect(await axe(page)).toEqual([]);
    await shot(page, `correct-myself-${name}`);
    await correct.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(correct).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

/** The editor's own fixture project (tests/browser_server.py FIXTURE_SPECS). */
const EDITOR_PROJECT = "browser-fixture-panels-design";
const editorHints = ".field-hint:not(.field-hint-error), .form-hint, .action-reason";

for (const [width, scheme] of [[1440, "light"], [390, "dark"]] as const) {
  test(`editor, ${width} px ${scheme}: greyed actions in the findings panel and the details say why on demand`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 700 ? 844 : 900 });
    await page.emulateMedia({ colorScheme: scheme });
    const errors = consoleErrors(page);
    const phone = width < 700;
    const pane = (name: "Findings" | "Details") => phone ? page.getByRole("button", { name, exact: true }).first().click() : Promise.resolve();

    // A project that requires a text span: the finding's only mention cannot be removed.
    await loginAs(page, `panels-annotator-${width}`, [EDITOR_PROJECT]);
    const rule = await authenticatedRequest(page, `/api/v1/projects/${EDITOR_PROJECT}/settings`, "PATCH", { allow_spanless_findings: false });
    expect(rule.ok(), await rule.text()).toBeTruthy();
    try {
      await page.goto(`/#/?project=${EDITOR_PROJECT}`);
      await openCase(page, { projectKey: EDITOR_PROJECT });
      await selectText(page, 0, 9);
      await pane("Details");
      await page.locator(".candidate-card").filter({ hasText: "HP:0001252" }).first().click();
      const details = page.locator("#details-column");
      await expect(details.getByRole("heading", { name: "Mentions (1)" })).toBeVisible();
      const remove = details.getByRole("button", { name: "Remove", exact: true });
      await expect(remove).toHaveAttribute("aria-disabled", "true");
      await expect(remove).toHaveAccessibleDescription("This project requires a text span for findings.");
      await expect(details.locator(editorHints)).toHaveCount(0);
      // Focus shows the reason in place; a press opens no confirmation.
      await remove.focus();
      await expect(details.locator(".ui-reason-tip[data-shown]")).toHaveText("This project requires a text span for findings.");
      await shot(page, `editor-remove-${width}-${scheme}`);
      await remove.click({ force: true });
      await expect(details.getByRole("group", { name: "Confirm mention removal" })).toHaveCount(0);

      await pane("Findings");
      const findings = page.locator("#findings-column");
      const add = findings.getByRole("button", { name: "Add finding without a text span", exact: true });
      await expect(add).toHaveAttribute("aria-disabled", "true");
      await expect(add).toHaveAccessibleDescription("This project requires a text span for findings.");
      await expect(findings.getByText("This project requires a text span for findings.", { exact: true })).toBeHidden();
      await add.focus();
      await expect(findings.locator(".ui-reason-tip[data-shown]")).toBeVisible();
      await shot(page, `editor-add-spanless-${width}-${scheme}`);
    } finally {
      const restored = await authenticatedRequest(page, `/api/v1/projects/${EDITOR_PROJECT}/settings`, "PATCH", { allow_spanless_findings: true });
      expect(restored.ok()).toBeTruthy();
    }

    // Proposals: Unresolved without a reason. One line before "Save decision"; what is missing is its reason.
    await page.goto("about:blank");
    await page.context().clearCookies();
    await loginAs(page, `panels-reviewer-${width}`, [EDITOR_PROJECT], { proposals: true });
    await page.goto(`/#/?project=${EDITOR_PROJECT}`);
    await openCase(page, { projectKey: EDITOR_PROJECT });
    await pane("Findings");
    await page.locator('.sidebar [data-list-key^="target:"]').first().click();
    await pane("Details");
    const details = page.locator("#details-column");
    await details.getByRole("button", { name: /Unresolved/ }).click();
    await expect(details.getByText("Unresolved decision not saved yet.", { exact: true })).toBeVisible();
    const save = details.getByRole("button", { name: "Save decision", exact: true });
    await expect(save).toHaveAccessibleDescription("Enter a reason first.");
    await expect(details.locator(editorHints)).toHaveCount(0);
    await save.focus();
    await expect(details.locator(".ui-reason-tip[data-shown]")).toHaveText("Enter a reason first.");
    await shot(page, `editor-save-decision-${width}-${scheme}`);
    await details.getByRole("textbox", { name: "Reviewer note" }).fill("Needs a second look");
    await expect(save).not.toHaveAttribute("aria-disabled", "true");
    expect(errors).toEqual([]);
  });
}
