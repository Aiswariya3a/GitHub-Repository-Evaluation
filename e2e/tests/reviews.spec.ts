import { test, expect } from '@playwright/test';

test.describe('Reviews page', () => {
  test('explains itself and lists marks to review', async ({ page }) => {
    await page.goto('/reviews');
    await expect(page).toHaveTitle(/Reviews/);
    await expect(page.getByRole('heading', { level: 1, name: 'Reviews' })).toBeVisible();
    await expect(page.locator('#reviewsSummary')).not.toHaveText('Loading…');
  });

  test('table has plain columns', async ({ page }) => {
    await page.goto('/reviews');
    const table = page.locator('#reviewsTable');
    await expect(table).toBeVisible();
    for (const col of ['Student', 'Session', 'Mark', 'Why it’s here', 'Status']) {
      await expect(table.locator(`th:has-text("${col}")`)).toHaveCount(1);
    }
  });

  test('every waiting review shows its mark, not a dash', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    let withMark = 0;
    for (const s of sessions) {
      const q = (await (await page.request.get(`/api/reviews/${s.id}`)).json()).queue || [];
      withMark += q.filter((e: any) => e.mark !== null && e.mark !== undefined).length;
    }
    test.skip(!withMark, 'no reviews with a mark');
    await page.goto('/reviews');
    await page.locator('#reviewFilterChips [data-status=""]').click();
    await expect(page.locator('#reviewsBody td[data-label="Mark"] strong').first()).toBeVisible();
  });

  test('filter chips switch between to do, reviewed and all', async ({ page }) => {
    await page.goto('/reviews');
    const chips = page.locator('#reviewFilterChips');
    await expect(chips.locator('[data-status="todo"]')).toHaveAttribute('aria-pressed', 'true');
    await chips.locator('[data-status="reviewed"]').click();
    await expect(chips.locator('[data-status="reviewed"]')).toHaveAttribute('aria-pressed', 'true');
    await expect(chips.locator('[data-status="todo"]')).toHaveAttribute('aria-pressed', 'false');
  });

  test('session filter lists sessions', async ({ page }) => {
    await page.goto('/reviews');
    await expect(page.locator('#sessionFilter option')).not.toHaveCount(1);
  });

  test('the sidebar shows how many marks wait', async ({ page }) => {
    const { count } = await (await page.request.get('/api/reviews/count')).json();
    await page.goto('/reviews');
    if (count) await expect(page.locator('#navReviewCount')).toHaveText(String(count));
    else await expect(page.locator('#navReviewCount')).toBeHidden();
  });
});
