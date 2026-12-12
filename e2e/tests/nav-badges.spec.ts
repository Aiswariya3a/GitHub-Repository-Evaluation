import { test, expect } from '@playwright/test';

test.describe('Navigation', () => {
  test('Reviews nav link is present in sidebar and navigates', async ({ page }) => {
    await page.goto('/');
    const link = page.locator('aside.sidebar a', { hasText: 'Reviews' });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/reviews$/);
    await expect(page.locator('#reviewsTable')).toBeVisible();
  });

  test('Audit log link is in the admin part of the sidebar', async ({ page }) => {
    await page.goto('/');
    const link = page.locator('aside.sidebar a', { hasText: 'Audit log' });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/audit$/);
    await expect(page.locator('#auditTable')).toBeVisible();
  });

  test('Reviews appears in the command palette', async ({ page }) => {
    await page.goto('/');
    await page.keyboard.press('Control+k');
    const palette = page.locator('#commandPalette');
    await expect(palette).toBeVisible();
    const results = palette.locator('#commandResults');
    await expect(results.locator('a:has-text("Reviews")')).toBeVisible();
  });

  test('command palette moves the selection with arrow keys and opens it with Enter', async ({ page }) => {
    await page.goto('/');
    await page.keyboard.press('Control+k');
    const options = page.locator('#commandResults .command-result');
    await expect(options.first()).toHaveAttribute('aria-selected', 'true');
    await page.keyboard.press('ArrowDown');
    await expect(options.nth(1)).toHaveAttribute('aria-selected', 'true');
    await expect(options.nth(0)).toHaveAttribute('aria-selected', 'false');
    const href = await options.nth(1).getAttribute('href');
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(new RegExp(href!.replace(/[?]/g, '\\?') + '$'));
  });

  test('reviewed repositories are not listed as awaiting review', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    for (const entry of data.review_queue || []) expect(entry.review_status).not.toBe('reviewed');
  });

  test('old Analytics and Reports pages lead to their new homes', async ({ page }) => {
    await page.goto('/analytics');
    await expect(page).toHaveURL(/\/$/);
    await page.goto('/reports');
    await expect(page).toHaveURL(/\/sessions$/);
  });

  test('Help explains the statuses and the words used', async ({ page }) => {
    await page.goto('/help');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expect(page.locator('main')).toContainText('Needs review');
    await expect(page.locator('main')).toContainText('Rubric');
  });
});
