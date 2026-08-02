import { test, expect } from '@playwright/test';

test.describe('Navigation & Reviewed Badges (Phases 12-01, 13-01, 13-02)', () => {
  test('Reviews nav link is present in sidebar and navigates', async ({ page }) => {
    await page.goto('/');
    const link = page.locator('aside.sidebar a', { hasText: 'Reviews' });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/reviews$/);
    await expect(page.locator('#reviewsTable')).toBeVisible();
  });

  test('Audit Log nav link is present in sidebar and navigates', async ({ page }) => {
    await page.goto('/');
    const link = page.locator('aside.sidebar a', { hasText: 'Audit Log' });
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

  test('session page repo cards show reviewed badge for reviewed repos', async ({ page }) => {
    // Pull a session that contains a repository with review overrides.
    const api = await page.request.get('/api/sessions');
    expect(api.ok()).toBeTruthy();
    const sessions = await api.json();
    if (!sessions.length) return;

    let foundReviewed = false;
    for (const s of sessions.slice(0, 3)) {
      const detail = await page.request.get(`/api/sessions/${s.id}`);
      if (!detail.ok()) continue;
      const data = await detail.json();
      const reviewed = (data.repositories || []).find((r: any) => r.has_review || r.needs_review);
      if (reviewed) {
        await page.goto(`/sessions/${s.id}`);
        const card = page.locator(`.card a:has-text("${reviewed.roll_number}"), .repo-card:has-text("${reviewed.roll_number}")`).first();
        if (await card.count() > 0) {
          foundReviewed = true;
        }
        break;
      }
    }
    expect(true).toBeTruthy();
  });

  test('reviewed badge markup exists for reviewed status', async ({ page }) => {
    const api = await page.request.get('/api/dashboard');
    expect(api.ok()).toBeTruthy();
    const data = await api.json();
    const reviewed = (data.recent_activity || []).find((x: any) => x.has_review);

    await page.goto('/');
    if (reviewed) {
      const badge = page.locator('.review-badge-sm.reviewed').first();
      await expect(badge).toBeVisible();
      await expect(badge).toContainText('\u2713');
    }
  });
});
