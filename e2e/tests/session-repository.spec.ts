import { test, expect, Page } from '@playwright/test';

// Sessions → session → repository: one mark, one status, honest states (critique 2026-12-10).

async function sessionWith(page: Page, pick: (data: any) => boolean) {
  const sessions = await (await page.request.get('/api/sessions')).json();
  for (const s of sessions) {
    const data = await (await page.request.get(`/api/sessions/${s.id}`)).json();
    if (pick(data)) return data;
  }
  return null;
}

function expectedStatus(r: any) {
  if (r.status === 'Evaluating') return 'Running';
  if (r.status === 'Failed') return 'Failed';
  if (r.status === 'Pending') return 'Not evaluated';
  if (r.rubric_mismatch) return 'Needs re-evaluation';
  if (r.review_status === 'in_review') return 'Review started';
  if (r.needs_review) return 'Needs review';
  if (r.has_review) return 'Reviewed';
  return r.display_status;
}

test.describe('Sessions list', () => {
  test('cards show the review backlog and keep Delete in the menu, outside the link', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    test.skip(!sessions.length, 'no sessions');
    await page.goto('/sessions');
    for (const s of sessions.slice(0, 4)) {
      const card = page.locator('.new-session-card', { has: page.locator(`a[href="/sessions/${s.id}"]`) });
      await expect(card).toBeVisible();
      if (Number(s.awaiting_review) && Number(s.evaluated_count) === Number(s.repository_count)) {
        await expect(card).toContainText(`${s.awaiting_review} mark${Number(s.awaiting_review) === 1 ? '' : 's'} to review`);
      }
      await expect(card.locator('a .delete-btn')).toHaveCount(0);
      await expect(card.locator('.delete-btn')).toHaveAttribute('aria-label', /Delete session/);
    }
    await expect(page.locator('.session-groups')).not.toContainText('C-trans-Assignment');
  });
});

test.describe('Session page', () => {
  test('each card has one status that matches the review state', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.review_status));
    test.skip(!data, 'no session with reviews');
    await page.goto(`/sessions/${data.session.id}`);
    await page.locator('#repositorySort').selectOption('roll');
    for (const r of data.repositories.slice(0, 12)) {
      const card = page.locator('.repository-card', { has: page.locator(`.repository-card-title[href^="/sessions/${data.session.id}/repositories/${r.id}"]`) });
      await expect(card.locator('.status-badge')).toHaveText(expectedStatus(r));
    }
  });

  test('the summary counts marks to review, the main button leads to them, and the rubric is named', async ({ page }) => {
    const data = await sessionWith(page, d => d.summary.awaiting_review > 0);
    test.skip(!data, 'no session awaiting review');
    await page.goto(`/sessions/${data.session.id}`);
    await expect(page.locator('#sessionRubric')).toContainText(data.session.rubric_name);
    await expect(page.locator('#sessionStats')).toContainText('To review');
    await expect(page.locator('#primaryAction')).toHaveText(/^Review \d+ marks?$/);
    await expect(page.locator('#progressSteps')).toContainText('Reviewed');
    await page.locator('#filterChips [data-filter="review"]').click();
    await expect(page.locator('#filterChips [data-filter="review"]')).toHaveAttribute('aria-pressed', 'true');
    const expected = data.repositories.filter((r: any) => r.needs_review || r.rubric_mismatch).length;
    await expect(page.locator('#repositoryCount')).toHaveText(String(expected));
  });

  test('bulk bar stays hidden until a card is selected by keyboard', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).length > 0);
    test.skip(!data, 'no repositories');
    await page.goto(`/sessions/${data.session.id}`);
    await expect(page.locator('#bulkBar')).toBeHidden();
    const box = page.locator('.repository-card input[type="checkbox"]').first();
    await expect(box).toHaveAttribute('aria-label', /^Select /);
    await box.focus();
    await page.keyboard.press('Space');
    await expect(page.locator('#bulkBar')).toBeVisible();
    await expect(page.locator('#selectedCount')).toHaveText('1');
  });

  test('imported records without an AI score are neutral, not failing', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.status === 'Completed' && r.normalized === null));
    test.skip(!data, 'no imported records');
    await page.goto(`/sessions/${data.session.id}`);
    const r = data.repositories.find((x: any) => x.status === 'Completed' && x.normalized === null);
    const card = page.locator('.repository-card', { has: page.locator(`.repository-card-title[href^="/sessions/${data.session.id}/repositories/${r.id}"]`) });
    await expect(card.locator('.status-badge')).toHaveText('No AI score');
    await expect(card).not.toContainText('0.0/20');
    if (data.summary.average === null) await expect(page.locator('#sessionStats')).toContainText('Class average—');
  });
});

test.describe('Repository page', () => {
  test('shows the server mark out of 20, no letter grade, and the tab in the URL', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.normalized !== null && !r.rubric_mismatch));
    test.skip(!data, 'no scored repository');
    const r = data.repositories.find((x: any) => x.normalized !== null && !x.rubric_mismatch);
    await page.goto(`/sessions/${data.session.id}/repositories/${r.id}`);
    await expect(page.locator('.grade-mark-value')).toHaveText(`${Number(r.normalized).toFixed(1)}/20`);
    await expect(page.locator('#gradeSummary')).not.toContainText('Grade');
    await expect(page.locator('#sessionBack')).toHaveText(data.session.name);
    await page.locator('#repositoryTabs [data-tab="scores"]').click();
    await expect(page).toHaveURL(/\?tab=scores$/);
    await expect(page.locator('#tabbtn-scores')).toHaveAttribute('aria-selected', 'true');
    const header = page.locator('.eval-category-header').first();
    await header.focus();
    await page.keyboard.press('Enter');
    await expect(header).toHaveAttribute('aria-expanded', 'true');
    await page.locator('#tabbtn-scores').focus();
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('#tabbtn-collaboration')).toBeFocused();
  });

  test('a result scored with another rubric is blocked from review', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.rubric_mismatch));
    test.skip(!data, 'no rubric mismatch in this database');
    const r = data.repositories.find((x: any) => x.rubric_mismatch);
    await page.goto(`/sessions/${data.session.id}/repositories/${r.id}?tab=review`);
    await expect(page.locator('#gradingBanner')).toContainText('Scored with another rubric');
    await expect(page.locator('#reviewPanelContent')).toContainText('can’t be reviewed');
    await expect(page.locator('#reviewPanelContent [data-approve]')).toHaveCount(0);
  });

  test('criteria the AI could not score are a separate state, not weaknesses', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.unevaluated_count > 0 && !r.rubric_mismatch));
    test.skip(!data, 'no partially scored repository');
    const r = data.repositories.find((x: any) => x.unevaluated_count > 0 && !x.rubric_mismatch);
    await page.goto(`/sessions/${data.session.id}/repositories/${r.id}`);
    await expect(page.locator('#gradingBanner')).toContainText('not scored');
    await expect(page.locator('.grade-chip')).toHaveText('Provisional');
    await expect(page.locator('#overviewContent')).toContainText('Not scored by the AI');
    await expect(page.locator('#overviewContent')).not.toContainText('Criterion was not evaluated');
  });

  test('a score above the criterion maximum is refused before saving', async ({ page }) => {
    const data = await sessionWith(page, d => (d.repositories || []).some((r: any) => r.needs_review && !r.rubric_mismatch));
    test.skip(!data, 'no repository awaiting review');
    const r = data.repositories.find((x: any) => x.needs_review && !x.rubric_mismatch);
    await page.goto(`/sessions/${data.session.id}/repositories/${r.id}?tab=review`);
    const input = page.locator('#reviewPanelContent .rc-instructor-input').first();
    await expect(input).toBeVisible({ timeout: 10_000 });
    const max = Number(await input.getAttribute('data-max'));
    await input.fill(String(max + 3));
    await input.press('Enter');
    await expect(page.locator('#reviewPanelContent .rc-error').first()).toContainText(`Max is ${max}`);
    await expect(page.locator('#reviewPanelContent .rc-approve-btn').first()).toBeDisabled();
  });

  test('a missing repository gets a page with a way back', async ({ page }) => {
    const sessions = await (await page.request.get('/api/sessions')).json();
    test.skip(!sessions.length, 'no sessions');
    const response = await page.goto(`/sessions/${sessions[0].id}/repositories/00000000-0000-4000-8000-00000000dead`);
    expect(response!.status()).toBe(404);
    await expect(page.locator('h1')).toHaveText('Repository not found');
    await expect(page.locator('.error-page a', { hasText: 'Back to the session' })).toHaveAttribute('href', `/sessions/${sessions[0].id}`);
  });
});

test.describe('Phones (390px)', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('session and repository pages do not scroll sideways', async ({ page }) => {
    test.setTimeout(120_000); // loads up to 12 pages
    const sessions = await (await page.request.get('/api/sessions')).json();
    for (const s of sessions.slice(0, 6)) {
      const data = await (await page.request.get(`/api/sessions/${s.id}`)).json();
      await page.goto(`/sessions/${s.id}`);
      await page.locator('.repository-card, .polished-empty').first().waitFor();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
      const r = (data.repositories || [])[0];
      if (!r) continue;
      await page.goto(`/sessions/${s.id}/repositories/${r.id}`);
      await page.locator('#overviewContent .skeleton-block').first().waitFor({ state: 'detached', timeout: 10_000 }).catch(() => {});
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
  });
});
