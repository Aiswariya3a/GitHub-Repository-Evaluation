import { test, expect } from '@playwright/test';

// Add repositories › Upload Excel: template download, preview with reasons, then add.

async function activeSession(page: any) {
  const sessions = await (await page.request.get('/api/sessions')).json();
  return sessions.find((s: any) => s.status === 'Active');
}

test.describe('Bulk repository import', () => {
  test('the template downloads as an Excel workbook', async ({ page }) => {
    const r = await page.request.get('/api/repositories/import-template.xlsx');
    expect(r.ok()).toBeTruthy();
    expect(r.headers()['content-type']).toContain('spreadsheetml');
    expect((await r.body()).subarray(0, 2).toString()).toBe('PK'); // xlsx is a zip
  });

  test('upload previews every row, skips problems, and adds the rest', async ({ page }) => {
    const s = await activeSession(page);
    test.skip(!s, 'no active session');
    const before = await (await page.request.get(`/api/sessions/${s.id}`)).json();
    const taken = before.repositories[0];
    const stamp = Date.now().toString(36);
    const csv = [
      'Roll number,GitHub repository URL',
      `E2E-${stamp}-1,https://github.com/octocat/Hello-World`,
      `E2E-${stamp}-2,not-a-url`,
      ...(taken ? [`E2E-${stamp}-3,${taken.repo_url}`] : []),
    ].join('\n');

    await page.goto(`/sessions/${s.id}`);
    await page.locator('#addRepositoryButton').click();
    await page.locator('#addModeBulk').click();
    await expect(page.locator('#bulkImport')).toBeVisible();
    await expect(page.locator('#repositoryForm')).toBeHidden();
    await expect(page.locator('#bulkImport a[download]')).toHaveAttribute('href', '/api/repositories/import-template.xlsx');
    await page.locator('#importFile').setInputFiles({ name: 'class.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });

    await expect(page.locator('#importSummary')).toContainText('1 ready to add');
    await expect(page.locator('#importRows tr.is-bad').first()).toContainText('Not a GitHub repository URL');
    if (taken) await expect(page.locator('#importRows')).toContainText('already in the session');
    await expect(page.locator('#importConfirm')).toHaveText('Add 1 repository');

    await page.locator('#importConfirm').click();
    await expect(page.locator('#repositoryDialog')).toBeHidden({ timeout: 30_000 });
    const after = await (await page.request.get(`/api/sessions/${s.id}`)).json();
    const added = after.repositories.find((r: any) => r.roll_number === `E2E-${stamp}-1`);
    expect(added).toBeTruthy();
    await page.request.delete(`/api/sessions/${s.id}/repositories/${added.id}`);
  });

  test('an unreadable file is explained in the dialog', async ({ page }) => {
    const s = await activeSession(page);
    test.skip(!s, 'no active session');
    await page.goto(`/sessions/${s.id}`);
    await page.locator('#addRepositoryButton').click();
    await page.locator('#addModeBulk').click();
    await page.locator('#importFile').setInputFiles({ name: 'old.xls', mimeType: 'application/vnd.ms-excel', buffer: Buffer.from('x') });
    await expect(page.locator('#importError')).toContainText('.xls');
    await expect(page.locator('#importConfirm')).toBeDisabled();
  });

  test('a single repository with a bad URL is refused', async ({ page }) => {
    const s = await activeSession(page);
    test.skip(!s, 'no active session');
    const r = await page.request.post(`/api/sessions/${s.id}/repositories`, { data: { repositories: [{ repo_url: 'https://example.com/x', roll_number: 'X' }] } });
    expect(r.status()).toBe(400);
  });
});
