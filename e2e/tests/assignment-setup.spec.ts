import { test, expect } from '@playwright/test';

// Assignment setup: the evaluator is told individual/team, the AI policy, starter code, deadline and branch.

test.describe('Assignment setup', () => {
  test('a new session cannot be created without saying who does the work and the AI policy', async ({ page }) => {
    await page.goto('/sessions?new=1');
    const dialog = page.locator('#sessionDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#sessionName').fill('E2E setup ' + Date.now().toString(36));
    await expect(page.locator('#sessionRubric option').first()).not.toHaveText('Loading rubrics…');

    // Team shows the team size and turns on "branches and PRs expected" unless changed by hand.
    await dialog.getByLabel(/^Team/).check();
    await expect(page.locator('#newTeamSize')).toBeVisible();
    await expect(page.locator('#newWorkflow')).toBeChecked();
    await dialog.getByLabel(/^Individual/).check();
    await expect(page.locator('#newTeamSize')).toBeHidden();
    await expect(page.locator('#newWorkflow')).not.toBeChecked();

    // The AI policy is a required choice: the browser blocks the submit.
    await dialog.getByRole('button', { name: 'Create session' }).click();
    await expect(dialog).toBeVisible();
    await dialog.getByLabel(/^Allowed if disclosed/).check();
    await dialog.locator('summary').click();
    await page.locator('#newDeadline').fill('2026-08-01T23:59');
    await page.locator('#newBranch').fill('submission');
    await dialog.getByRole('button', { name: 'Create session' }).click();
    await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);

    const id = page.url().split('/').pop()!;
    const session = (await (await page.request.get(`/api/sessions/${id}`)).json()).session;
    expect(session.settings).toMatchObject({ work_mode: 'individual', ai_policy: 'disclose', git_workflow: false, branch: 'submission' });
    expect(new Date(session.settings.deadline).getTime()).toBe(new Date('2026-08-01T23:59').getTime());
    await expect(page.locator('#sessionSetup')).toContainText('Individual');
    await expect(page.locator('#sessionSetup')).toContainText('AI allowed if disclosed');
    await expect(page.locator('#sessionSetup')).toContainText('Branch submission');
    await page.request.delete(`/api/sessions/${id}`);
  });

  test('an older session asks for its setup, and saving it updates the page', async ({ page }) => {
    const create = await page.request.post('/api/sessions', { data: { name: 'E2E legacy ' + Date.now().toString(36),
      settings: { work_mode: 'team', ai_policy: 'allowed' } } });
    test.skip(!create.ok(), 'could not create a session');
    const id = (await create.json()).id;
    await page.goto(`/sessions/${id}`);
    await expect(page.locator('#sessionSetup')).toContainText('Team');

    await page.locator('#sessionSetup [data-edit-setup]').click();
    const dialog = page.locator('#setupDialog');
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel(/^Team/)).toBeChecked();
    await page.locator('#editTeamSize').fill('1');
    await dialog.getByRole('button', { name: 'Save setup' }).click();
    await expect(dialog).toBeVisible();  // the browser refuses a team of 1 before sending
    expect(await page.locator('#editTeamSize').evaluate((i: HTMLInputElement) => i.validity.rangeUnderflow)).toBe(true);
    await page.locator('#editTeamSize').fill('3');
    await dialog.getByLabel(/^Not allowed/).check();
    await dialog.getByRole('button', { name: 'Save setup' }).click();
    await expect(dialog).toBeHidden();
    await expect(page.locator('#sessionSetup')).toContainText('Team of 3');
    await expect(page.locator('#sessionSetup')).toContainText('AI tools not allowed');
    await page.request.delete(`/api/sessions/${id}`);
  });

  test('sessions created before this feature show that the setup is missing', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    const legacy = sessions.find((s: any) => !s.settings || !s.settings.work_mode);
    test.skip(!legacy, 'every session has a setup');
    await page.goto(`/sessions/${legacy.id}`);
    await expect(page.locator('#setupBanner')).toContainText('Tell the AI about this assignment');
    await page.locator('#setupBanner [data-edit-setup]').click();
    await expect(page.locator('#setupDialog')).toBeVisible();
  });

  test('the setup API refuses bad values', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    test.skip(!sessions.length, 'no sessions');
    const r = await page.request.put(`/api/sessions/${sessions[0].id}/settings`, { data: { work_mode: 'individual', ai_policy: 'allowed', branch: '../x' } });
    expect(r.status()).toBe(400);
    expect((await r.json()).error).toContain('branch');
  });
});
