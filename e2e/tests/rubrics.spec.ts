import { test, expect } from '@playwright/test';

test.describe('Rubrics', () => {
  test('the list shows each rubric as a readable card', async ({ page }) => {
    const rubrics = await (await page.request.get('/api/rubrics')).json();
    test.skip(!rubrics.length, 'no rubrics');
    await page.goto('/rubrics');
    const cards = page.locator('.rubric-item');
    await expect(cards).toHaveCount(rubrics.length);
    const first = cards.first();
    await expect(first.locator('h3')).toBeVisible();
    await expect(first.locator('.rubric-item-facts')).toContainText('Criteria');
    await expect(first.locator('a.secondary-btn', { hasText: 'Open' })).toBeVisible();
    const box = await first.boundingBox();
    expect(box!.width).toBeGreaterThan(280); // a card, not a squeezed row
  });

  test('a rubric shows criteria as words, never as internal keys', async ({ page }) => {
    const rubrics = await (await page.request.get('/api/rubrics')).json();
    test.skip(!rubrics.length, 'no rubrics');
    for (const r of rubrics) {
      await page.goto(`/rubrics/${r.version_id}`);
      await expect(page.locator('.rubric-group-card').first()).toBeVisible();
      const names = await page.locator('.rubric-criteria li span, .rubric-group-card h3').allTextContents();
      for (const n of names) expect(n).not.toMatch(/^[a-z0-9]+_[a-z0-9_]+$/);
    }
  });

  test('the editor asks only for names and points, with a running total', async ({ page }) => {
    const rubrics = await (await page.request.get('/api/rubrics')).json();
    const own = rubrics.find((r: any) => !r.is_read_only);
    test.skip(!own, 'no editable rubric');
    await page.goto(`/rubrics/${own.version_id}?edit=1`);
    await expect(page.locator('#editor')).toBeVisible();
    await expect(page.locator('#viewer')).toBeHidden();
    await expect(page.locator('#rubricTotal')).toContainText('points in total');
    await expect(page.locator('.criterion-key, .criterion-key-input')).toHaveCount(0);
    const values = await page.locator('.criterion-name-input').evaluateAll(els => els.map(e => (e as HTMLInputElement).value));
    for (const v of values) expect(v).not.toMatch(/^[a-z0-9]+_[a-z0-9_]+$/);
  });
});
