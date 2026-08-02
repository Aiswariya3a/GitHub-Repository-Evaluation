import { test, expect } from '@playwright/test';

test.describe('Review Queue Page (Phase 12-01)', () => {
  test('navigates to /reviews and renders the queue page', async ({ page }) => {
    await page.goto('/reviews');
    await expect(page).toHaveTitle(/Reviews/);
    await expect(page.getByRole('heading', { name: /Human-in-the-Loop Reviews/i })).toBeVisible();
  });

  test('renders the stats grid with four KPI cards', async ({ page }) => {
    await page.goto('/reviews');
    const stats = page.locator('#reviewsStats');
    await expect(stats).toBeVisible();
    for (const label of ['Pending', 'In Review', 'Reviewed', 'Total Flagged']) {
      await expect(stats.locator(`text=${label}`).first()).toBeVisible();
    }
  });

  test('renders the review queue table with expected columns', async ({ page }) => {
    await page.goto('/reviews');
    const table = page.locator('#reviewsTable');
    await expect(table).toBeVisible();
    for (const col of ['Session', 'Repository', 'Roll Number', 'Score', 'Flag Reason', 'Status', 'Actions']) {
      await expect(table.locator(`th:has-text("${col}")`)).toHaveCount(1);
    }
  });

  test('status filter chips toggle and reload', async ({ page }) => {
    await page.goto('/reviews');
    const chips = page.locator('#reviewFilterChips');
    await expect(chips.locator('button').first()).toHaveClass(/active/);
    await chips.locator('button[data-status="reviewed"]').click();
    await expect(chips.locator('button[data-status="reviewed"]')).toHaveClass(/active/);
    await expect(chips.locator('button[data-status="pending"]')).not.toHaveClass(/active/);
  });

  test('session filter dropdown is populated', async ({ page }) => {
    await page.goto('/reviews');
    const sessionFilter = page.locator('#sessionFilter');
    await expect(sessionFilter).toBeVisible();
    await expect(sessionFilter.locator('option')).not.toHaveCount(0);
  });

  test('shows reviewed rows with reduced-opacity class', async ({ page }) => {
    await page.goto('/reviews');
    const reviewedRows = page.locator('#reviewsBody tr.reviewed-row');
    if (await reviewedRows.count() > 0) {
      await expect(reviewedRows.first()).toBeVisible();
    }
  });

  test('pending rows expose a Start Review action', async ({ page }) => {
    await page.goto('/reviews');
    const startBtn = page.locator('#reviewsBody button:has-text("Start Review")').first();
    if (await startBtn.count() > 0) {
      await expect(startBtn).toBeVisible();
    }
  });
});
