import { test, expect } from '@playwright/test';

test.describe('Audit Log Page (Phase 13-02)', () => {
  test('navigates to /audit and renders the audit page', async ({ page }) => {
    await page.goto('/audit');
    await expect(page).toHaveTitle(/Audit Log/);
    await expect(page.getByRole('heading', { name: /Audit Log/i })).toBeVisible();
  });

  test('renders the audit data table with expected columns', async ({ page }) => {
    await page.goto('/audit');
    const table = page.locator('#auditTable');
    await expect(table).toBeVisible();
    for (const col of ['Timestamp', 'Session', 'Repository', 'Action', 'Performed By', 'Details']) {
      await expect(table.locator(`th:has-text("${col}")`)).toHaveCount(1);
    }
  });

  test('populates audit rows from the API', async ({ page }) => {
    await page.goto('/audit');
    const rows = page.locator('#auditBody tr');
    await expect(rows.first()).toBeVisible({ timeout: 10_000 });
  });

  test('renders action badges with color-coded classes', async ({ page }) => {
    await page.goto('/audit');
    const badges = page.locator('#auditBody .audit-action-badge');
    await expect(badges.first()).toBeVisible({ timeout: 10_000 });
    const classes = ['badge-blue', 'badge-orange', 'badge-green', 'badge-gray'];
    const firstClass = await badges.first().getAttribute('class');
    expect(classes.some((c) => firstClass?.includes(c))).toBeTruthy();
  });

  test('filters audit rows by action type', async ({ page }) => {
    await page.goto('/audit');
    const actionFilter = page.locator('#actionFilter');
    await expect(actionFilter.locator('option')).not.toHaveCount(0);

    const optionCount = await actionFilter.locator('option').count();
    if (optionCount > 1) {
      const value = await actionFilter.locator('option').nth(1).getAttribute('value');
      await actionFilter.selectOption(value || '');
      await expect(page.locator('#auditBody tr').first()).toBeVisible({ timeout: 10_000 });
    }
  });

  test('audit rows link to repository detail pages', async ({ page }) => {
    await page.goto('/audit');
    const links = page.locator('#auditBody a[href*="/repositories/"]');
    await expect(links.first()).toBeVisible({ timeout: 10_000 });
    const href = await links.first().getAttribute('href');
    expect(href).toMatch(/\/sessions\/[^/]+\/repositories\/[^/]+/);
  });
});
