/**
 * Target sizes (issue #731): every visible interactive control is at least 24×24 CSS px at desktop
 * (1440×900, WCAG 2.5.8) and at least 44 CSS px tall in the phone layout (390×844), excluding native
 * checkboxes/radios and inline links inside running text.
 */
import { expect, test, type Page } from "@playwright/test";
import { documentsReady, documentsScenario } from "./documentsHelpers";
import { guidelineScenario, loginGuidelineUser } from "./guidelineHelpers";
import { loginExisting } from "./helpers";
import { loginScenarioUser as loginProposalUser, proposalCheckScenario } from "./proposalCheckHelpers";
import { loginScenarioUser, reviewFlowScenario } from "./reviewFlowHelpers";

test.setTimeout(120_000);
test.use({ actionTimeout: 15_000 });

const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };

async function measureTargets(page: Page, minWidth: number, minHeight: number): Promise<string[]> {
  return page.evaluate(({ minW, minH }) => {
    const selector = 'button, a[href], summary, [role="tab"], select, input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"])';
    const offenders: string[] = [];
    for (const el of document.querySelectorAll<HTMLElement>(selector)) {
      if (el.classList.contains("skip-link")) continue;
      const style = getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") continue;
      if (el.closest('[hidden], [inert], [aria-hidden="true"]')) continue;
      // Exclude inline links inside running text prose (not nav/action links).
      if (el.tagName === "A" && !el.classList.contains("btn") && !el.classList.contains("ui-tab") && !el.classList.contains("settings-tab") && !el.classList.contains("shell-nav-link") && !el.classList.contains("practice-step__help") && !el.closest(".guidelines-versions")) {
        const inlineProse = el.closest("p, dd, .guideline-markdown, .help-document, .notice-content, .field-hint");
        if (inlineProse) continue;
      }
      const box = el.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue;
      if (box.width <= 1 && box.height <= 1) continue;
      const w = Math.round(box.width * 10) / 10;
      const h = Math.round(box.height * 10) / 10;
      // The reading-shell breadcrumb link stays 24 px tall on phones so the task header fits one row (<= 80 px, editor-layout.spec.ts).
      const requiredHeight = el.closest(".shell-reading .shell-breadcrumb") ? Math.min(minH, 24) : minH;
      if (w < minW || h < requiredHeight) {
        const label = (el.getAttribute("aria-label") || el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 40);
        offenders.push(`${el.tagName.toLowerCase()}.${String(el.className).trim().replace(/\s+/g, ".")} "${label}" (${w}×${h})`);
      }
    }
    return offenders;
  }, { minW: minWidth, minH: minHeight });
}

test("Documents and Settings targets meet 24×24 desktop and 44px phone", async ({ page }) => {
  const docs = await documentsScenario(page, "S336");
  await loginExisting(page, docs.users.lead);
  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/projects/${encodeURIComponent(docs.project)}/documents`);
  await documentsReady(page);
  expect.soft(await measureTargets(page, 24, 24), "Documents desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Documents phone").toEqual([]);

  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/projects/${encodeURIComponent(docs.project)}/settings/general`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect.soft(await measureTargets(page, 24, 24), "Settings desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Settings phone").toEqual([]);
});

test("Guidelines targets meet 24×24 desktop and 44px phone", async ({ page }) => {
  const guide = await guidelineScenario(page, "PUBLISHED");
  await loginGuidelineUser(page, guide, "ana");
  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/projects/${encodeURIComponent(guide.project)}/guidelines/v1`);
  await expect(page.getByRole("heading", { level: 1, name: "Project guidelines" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Guidelines v1" })).toBeVisible();
  expect.soft(await measureTargets(page, 24, 24), "Guidelines desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Guidelines phone").toEqual([]);
});

test("My tasks and Translation review targets meet 24×24 desktop and 44px phone", async ({ page }) => {
  const tr = await reviewFlowScenario(page, "REVIEW_FLOW");
  await loginScenarioUser(page, tr, "ana");
  await page.setViewportSize(DESKTOP);
  await expect(page.getByRole("heading", { name: "My tasks", level: 1 })).toBeVisible();
  expect.soft(await measureTargets(page, 24, 24), "My tasks desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "My tasks phone").toEqual([]);

  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/tasks/${tr.assignments["failed-translation"]}`);
  await expect(page.locator(".translation-review")).toBeVisible();
  expect.soft(await measureTargets(page, 24, 24), "Translation review desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Translation review phone").toEqual([]);
});

test("Span editor targets meet 24×24 desktop and 44px phone", async ({ page }) => {
  const prop = await proposalCheckScenario(page, "ONE_ASSIGNED");
  await loginProposalUser(page, prop, "tom");
  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/tasks/${prop.assignments.tom}`);
  await expect(page.locator(".text-container")).toBeVisible();
  expect.soft(await measureTargets(page, 24, 24), "Span editor desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Span editor phone").toEqual([]);
});

test("Consolidation targets meet 24×24 desktop and 44px phone", async ({ page }) => {
  const consResp = await page.request.post("/__test_consolidation__", { params: { started: "true", people: "3" }, timeout: 120_000 });
  expect(consResp.ok(), await consResp.text()).toBeTruthy();
  const cons = await consResp.json() as { users: Record<string, string>; assignment_id: number };
  await loginExisting(page, cons.users.lead);
  await page.setViewportSize(DESKTOP);
  await page.goto(`/#/tasks/${cons.assignment_id}`);
  await expect(page.getByRole("heading", { level: 1, name: /^Consolidate / })).toBeVisible({ timeout: 30_000 });
  expect.soft(await measureTargets(page, 24, 24), "Consolidation desktop").toEqual([]);

  await page.setViewportSize(PHONE);
  await page.waitForTimeout(150);
  expect.soft(await measureTargets(page, 24, 44), "Consolidation phone").toEqual([]);
});
