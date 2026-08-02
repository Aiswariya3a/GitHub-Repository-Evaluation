import { test, expect } from '@playwright/test';

test.describe('Dashboard Review Integration (Phase 12-01 + 13-01)', () => {
  test('dashboard health panel shows pending reviews count', async ({ page }) => {
    await page.goto('/');
    const pendingValue = page.locator('#pendingValue');
    await expect(pendingValue).toBeVisible({ timeout: 10_000 });
    const value = Number(await pendingValue.textContent());
    expect(value).toBeGreaterThanOrEqual(0);
  });

  test('pending reviews metric matches dashboard API', async ({ page }) => {
    const api = await page.request.get('/api/dashboard');
    expect(api.ok()).toBeTruthy();
    const data = await api.json();

    await page.goto('/');
    const pendingValue = page.locator('#pendingValue');
    await expect(pendingValue).toBeVisible({ timeout: 10_000 });
    await expect(pendingValue).toHaveText(String(data.pending_reviews || 0));
  });

  test('activity feed rows carry review status attributes', async ({ page }) => {
    const api = await page.request.get('/api/dashboard');
    expect(api.ok()).toBeTruthy();
    const data = await api.json();
    const flagged = (data.recent_activity || []).filter((x: any) => x.needs_review || x.has_review);

    await page.goto('/');
    const feed = page.locator('#recentActivity');
    await expect
      .poll(async () => {
        const rows = await feed.locator('.av3-row').count();
        const text = (await feed.textContent()) ?? '';
        return rows > 0 || text.includes('No recent activity');
      }, { timeout: 20_000 })
      .toBe(true);

    for (const entry of flagged) {
      const row = feed.locator(`.av3-row[href="/sessions/${entry.session_id}/repositories/${entry.id}"]`);
      if (await row.count() > 0) {
        await expect(row.locator('.review-badge-sm')).toBeVisible();
      }
    }
  });

  test('leaderboard entries carry review status attributes', async ({ page }) => {
    const api = await page.request.get('/api/dashboard');
    expect(api.ok()).toBeTruthy();
    const data = await api.json();
    const flagged = (data.leaderboard || []).filter((x: any) => x.needs_review || x.has_review);

    await page.goto('/');
    const leaderboard = page.locator('#leaderboard');
    await expect
      .poll(async () => {
        const rows = await leaderboard.locator('.lr3-row').count();
        const text = (await leaderboard.textContent()) ?? '';
        return rows > 0 || text.includes('No data');
      }, { timeout: 20_000 })
      .toBe(true);

    for (const entry of flagged) {
      const row = leaderboard.locator(`.lr3-row[href="/sessions/${entry.session_id}/repositories/${entry.id}"]`);
      if (await row.count() > 0) {
        await expect(row.locator('.review-badge-sm')).toBeVisible();
      }
    }
  });
});
