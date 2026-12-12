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

  test('each criterion asks what the AI should check, and the description is saved and shown', async ({ page }) => {
    await page.goto('/rubrics/new');
    await expect(page.locator('.criterion-desc-input')).toHaveCount(1);
    await page.fill('#name', 'E2E rubric with descriptions');
    await page.fill('.category-name-input', 'Documentation');
    await page.fill('.criterion-name-input', 'README');
    await page.fill('.criterion-score-input', '4');
    const what = 'The README says what the project does and how to run it, with one example command.';
    await page.fill('.criterion-desc-input', what);
    await expect(page.locator('#rubricTotal')).toContainText('4 points in total');
    await page.locator('button.primary-btn', { hasText: 'Save rubric' }).click();
    await expect(page).toHaveURL(/\/rubrics\/[0-9a-f-]+$/);
    await expect(page.locator('.rubric-criteria')).toContainText(what);
    const versionId = page.url().split('/').pop();
    const saved = (await (await page.request.get(`/api/rubrics/versions/${versionId}`)).json()).rubric;
    expect(saved.categories[0].criteria[0].description).toBe(what);
    expect(saved.categories[0].criteria[0].criterion_key).toBe('readme');
    await page.request.delete(`/api/rubrics/${saved.id}`);
  });

  test('a criterion without a description cannot be saved', async ({ page }) => {
    await page.goto('/rubrics/new');
    await page.fill('#name', 'E2E incomplete rubric');
    await page.fill('.category-name-input', 'Code');
    await page.fill('.criterion-name-input', 'Readability');
    await page.locator('button.primary-btn', { hasText: 'Save rubric' }).click();
    await expect(page).toHaveURL(/\/rubrics\/new$/);
    expect(await page.locator('.criterion-desc-input').evaluate(e => (e as HTMLTextAreaElement).validity.valueMissing)).toBe(true);
  });
});
