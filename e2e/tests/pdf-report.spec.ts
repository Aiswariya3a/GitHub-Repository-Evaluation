import { test, expect } from '@playwright/test';

// PDF reports download from the session and repository pages, and refuse clearly when there's nothing to report.

test.describe('PDF reports', () => {
  test('session and repository reports download as PDFs named after the session', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    let found: any = null;
    for (const s of sessions) {
      const d = await (await page.request.get(`/api/sessions/${s.id}`)).json();
      const r = d.repositories.find((x: any) => x.normalized !== null);
      if (r) { found = { s: d.session, r }; break; }
    }
    test.skip(!found, 'no scored repository');
    const session = await page.request.get(`/sessions/${found.s.id}/report`);
    expect(session.headers()['content-type']).toContain('application/pdf');
    expect((await session.body()).subarray(0, 5).toString()).toBe('%PDF-');
    expect(session.headers()['content-disposition']).toContain('-report.pdf');

    const repo = await page.request.get(`/sessions/${found.s.id}/repositories/${found.r.id}/report`);
    expect(repo.headers()['content-type']).toContain('application/pdf');
    expect(repo.headers()['content-disposition']).toContain(found.r.roll_number);
  });

  test('a repository without an AI score explains why there is no report', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    let found: any = null;
    for (const s of sessions) {
      const d = await (await page.request.get(`/api/sessions/${s.id}`)).json();
      const r = d.repositories.find((x: any) => x.status === 'Completed' && x.normalized === null);
      if (r) { found = { sid: s.id, r }; break; }
    }
    test.skip(!found, 'no imported record');
    await page.goto(`/sessions/${found.sid}/repositories/${found.r.id}/report`);
    await expect(page).toHaveURL(new RegExp(`/repositories/${found.r.id}$`));
    await expect(page.locator('.flash-messages')).toContainText('no AI evaluation to report');
  });

  test('the session marks sheet downloads as an Excel file', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    test.skip(!sessions.length, 'no sessions');
    const res = await page.request.get(`/sessions/${sessions[0].id}/marks.xlsx`);
    expect(res.status()).toBe(200);
    expect(res.headers()['content-type']).toContain('spreadsheetml');
    expect((await res.body()).subarray(0, 2).toString()).toBe('PK');
  });
});
