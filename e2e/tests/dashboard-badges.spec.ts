import { test, expect } from '@playwright/test';

test.describe('Dashboard: instructor to-do list', () => {
  test('review count matches the API and one definition of "awaiting review"', async ({ page }) => {
    const api = await page.request.get('/api/dashboard');
    expect(api.ok()).toBeTruthy();
    const data = await api.json();
    expect(data.pending_reviews).toBe(data.review_total);

    await page.goto('/');
    await expect(page.locator('#reviewCount')).toHaveText(String(data.review_total), { timeout: 10_000 });
  });

  test('review queue rows link to the scores awaiting review', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    await page.goto('/');
    const list = page.locator('#reviewList');
    await expect(list).not.toHaveAttribute('aria-busy', 'true', { timeout: 10_000 });

    const queue = data.review_queue || [];
    if (!queue.length) {
      await expect(list).toContainText('Nothing to review');
      return;
    }
    for (const entry of queue) {
      const row = list.locator(`a.db-row[href="/sessions/${entry.session_id}/repositories/${entry.id}?tab=review"]`);
      await expect(row).toBeVisible();
      // One chip per row, and the most serious reason wins.
      if (entry.rubric_mismatch) await expect(row).toContainText('Needs re-evaluation');
      else if (entry.review_status === 'in_review') await expect(row).toContainText('Review started');
      expect(await row.locator('.db-chip').count()).toBeLessThanOrEqual(1);
    }
    await expect(page.locator('#reviewNext')).toHaveAttribute('href', `/sessions/${queue[0].session_id}/repositories/${queue[0].id}?tab=review`);
  });

  test('"Review the next score" opens the repository on its Review tab', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    test.skip(!(data.review_queue || []).length, 'review queue is empty');
    await page.goto('/');
    await page.locator('#reviewNext').click();
    await expect(page).toHaveURL(/\?tab=review$/);
    await expect(page.locator('#tab-review')).toHaveClass(/active/);
    await expect(page.locator('#repositoryTabs button[data-tab="review"]')).toHaveClass(/active/);
  });

  test('queued scores add up to the same maximum on the repository page', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    for (const entry of data.review_queue || []) {
      const detail = await (await page.request.get(`/api/sessions/${entry.session_id}/repositories/${entry.id}`)).json();
      const ev = detail.repository.evaluation_result;
      if (!ev || entry.rubric_mismatch) continue;
      const max = ev.criterion_results.reduce((n: number, c: any) => n + Number(c.max_score || 0), 0);
      const total = ev.criterion_results.reduce((n: number, c: any) => n + Number(c.score || 0), 0);
      expect(max).toBeCloseTo(Number(ev.max_score), 2);
      expect(total / max * 20).toBeCloseTo(Number(entry.normalized_to_20), 1);
    }
  });

  test('"Also needs attention" lists the API\'s rows and never repeats the review queue', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    await page.goto('/');
    await expect(page.locator('#attentionCount')).toHaveText(String(data.attention_total), { timeout: 10_000 });
    const queued = new Set((data.review_queue || []).map((x: any) => x.id));
    for (const entry of data.attention || []) {
      expect(queued.has(entry.id)).toBe(false);
      await expect(page.locator(`#attentionList a.db-row[href^="/sessions/${entry.session_id}/repositories/${entry.id}"]`)).toBeVisible();
    }
  });

  test('score bands add up to every evaluated repository', async ({ page }) => {
    const data = await (await page.request.get('/api/dashboard')).json();
    const d = data.score_distribution;
    const bands = ['low', 'review', 'track', 'strong', 'unscored'].reduce((n, k) => n + Number(d[k] || 0), 0);
    expect(bands).toBe(Number(data.metrics.evaluated_count));
  });
});
