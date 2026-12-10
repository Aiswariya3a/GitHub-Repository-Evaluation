import { test, expect } from '@playwright/test';

// Session + repository with an active review_queue entry (from live data).
const SESSION_ID = '89e151f3-3fd6-47f0-a4a4-70f9dff55eb9';
const REPO_ID = '263b09e7-8394-4f09-ad83-6aa03cc0cbfd';

test.describe('Review Panel on Repository Detail (Phase 12-02)', () => {
  test('Review tab is present in the tab bar', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await expect(page.locator('#repositoryTabs button[data-tab="review"]')).toBeVisible();
  });

  test('opening Review tab renders the review panel content', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const panel = page.locator('#reviewPanelContent');
    await expect(panel).toBeVisible({ timeout: 10_000 });
  });

  test('review panel is not empty state when queue entry exists', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const panel = page.locator('#reviewPanelContent');
    await expect(panel).not.toHaveText(/no review data yet/i, { timeout: 10_000 });
  });

  test('review panel exposes score override inputs for criteria', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const inputs = page.locator('#reviewPanelContent input.rc-instructor-input');
    await expect(inputs.first()).toBeVisible({ timeout: 10_000 });
  });

  test('reasoning box appears when a score is changed', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const input = page.locator('#reviewPanelContent input.rc-instructor-input').first();
    await expect(input).toBeVisible({ timeout: 10_000 });
    const ai = await input.getAttribute('data-ai');
    await input.fill(String((parseFloat(ai || '0') || 0) + 1));
    await input.blur();
    const reasonBox = page.locator('#reviewPanelContent textarea[data-fk]').first();
    await expect(reasonBox).toBeVisible();
  });

  test('audit trail timeline renders when history exists', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const history = page.locator('#reviewPanelContent .rc-history');
    if (await history.count() > 0) {
      await expect(history).toBeVisible();
      await history.locator('.rc-history-toggle').click();
      await expect(history.locator('.audit-entry').first()).toBeVisible();
    }
  });

  test('overall score auto-calculates', async ({ page }) => {
    await page.goto(`/sessions/${SESSION_ID}/repositories/${REPO_ID}`);
    await page.locator('#repositoryTabs button[data-tab="review"]').click();
    const overall = page.locator('#reviewPanelContent .rc-overall-value');
    await expect(overall).toBeVisible({ timeout: 10_000 });
    await expect(overall).not.toHaveText('NaN');
  });
});
