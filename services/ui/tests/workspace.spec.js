import { randomUUID } from 'node:crypto';
import { test, expect } from '@playwright/test';

async function registerAndSaveProfile(page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Email').fill(`ui-${randomUUID()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill(`test-${randomUUID()}`);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Student profile' })).toBeVisible();
  await page.getByLabel('Skills', { exact: false }).fill('Python, SQL');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Profile saved.');
  await page.getByRole('button', { name: 'Validate', exact: true }).click();
  await page.getByRole('button', { name: 'Use example' }).click();
}

test('live validation waits for public search approval and shows verified citations', async ({ page }) => {
  test.skip(process.env.SCD_LIVE_VALIDATION_TEST !== '1', 'Requires the live services and an indexed corpus');
  await registerAndSaveProfile(page);
  await page.getByRole('radio', { name: 'Live evidence' }).check();
  await page.getByLabel('Idea title').fill('Expense tracking for student societies');
  await page.getByLabel('Idea description').fill('Help student societies track expenses and keep a clear record of club spending.');
  await page.getByLabel('Target audience').fill('student societies');
  await page.getByLabel('Core feature').fill('expense tracking');
  await page.getByLabel('Public npm search').fill('expense tracking');
  await page.getByRole('button', { name: 'Run validation' }).click();
  const activity = page.getByRole('region', { name: 'Run activity' });
  await expect(page.getByRole('region', { name: 'Budget approval' })).toBeVisible();
  await expect(activity.getByText('POST /fetch', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Approve public search' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await expect(verdict).toBeVisible({ timeout: 50_000 });
  await expect(activity).toContainText('M9 verified');
  await expect(activity).toContainText('Public search ·');
  await expect(verdict.getByText('Verified indexed evidence')).toBeVisible();
  await expect(verdict.getByRole('link', { name: /npm|github|hackernews/i }).first()).toHaveAttribute('href', /^https:/);
  await expect(verdict.getByRole('form', { name: 'Live scope revision' })).toBeVisible();
});

test('live verdict supports a citation challenge and a what-if revision', async ({ page }) => {
  test.skip(process.env.SCD_LIVE_VALIDATION_TEST !== '1', 'Requires the live services and an indexed corpus');
  test.setTimeout(60_000);
  await registerAndSaveProfile(page);
  await page.getByRole('radio', { name: 'Live evidence' }).check();
  await page.getByLabel('Idea title').fill('Expense tracking for student societies');
  await page.getByLabel('Idea description').fill('Help student societies keep a clear record of club spending.');
  await page.getByLabel('Target audience').fill('student societies');
  await page.getByLabel('Core feature').fill('expense tracking');
  await page.getByRole('button', { name: 'Run validation' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await verdict.getByRole('button', { name: /Challenge .* claim/ }).first().click({ timeout: 25_000 });
  await expect(verdict.getByText('Claim defended', { exact: true })).toBeVisible({ timeout: 12_000 });
  const edit = verdict.getByRole('form', { name: 'Live scope revision' });
  await edit.getByLabel('Core feature').fill('expense approvals');
  await edit.getByRole('button', { name: 'Apply as next version' }).click();
  await expect(verdict.getByText('Idea version 2', { exact: false })).toBeVisible({ timeout: 25_000 });
  const activity = page.getByRole('region', { name: 'Run activity' });
  await expect(activity.getByText('M9 POST /revise').first()).toBeVisible();
  await expect(activity.getByText('POST /fetch', { exact: true })).toHaveCount(0);
});

test('student can validate, apply what-if, compare versions and reopen history', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByRole('button', { name: 'Run validation' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await expect(verdict.getByText('BORDERLINE', { exact: true })).toBeVisible();
  await expect(verdict.getByText('70.5', { exact: false })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Run activity' })).toContainText('POST /verdict');
  await expect(verdict.getByRole('link', { name: 'fixture-forum' }).first()).toBeVisible();
  await verdict.getByRole('button', { name: 'Apply as next version' }).click();
  await expect(verdict.getByText('Idea version 2', { exact: false })).toBeVisible();
  await expect(verdict.getByText('STABLE', { exact: true })).toBeVisible();
  await expect(verdict.getByText('73.5', { exact: false })).toBeVisible();
  await verdict.getByRole('button', { name: 'Compare this version' }).click();
  await page.getByLabel('First run').selectOption({ label: 'Campus import helper · v1' });
  await page.getByLabel('Second run').selectOption({ label: 'Campus import helper · v2' });
  await page.getByRole('button', { name: 'Compare runs' }).click();
  const table = page.getByRole('table');
  await expect(table.getByRole('rowheader')).toHaveCount(6);
  const competition = table.getByRole('row').filter({ has: page.getByRole('rowheader', { name: 'Competition', exact: true }) });
  await expect(competition.getByRole('cell').first()).toContainText('2 / 5');
  await expect(competition.getByRole('cell').last()).toContainText('3 / 5');
  await page.getByRole('button', { name: 'Idea history' }).click();
  await page.getByRole('button', { name: 'View versions' }).click();
  await page.getByRole('button', { name: 'Open v1' }).click();
  await expect(verdict.getByText('BORDERLINE', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to Idea Lab' })).toBeVisible();
});

test('thin-evidence case is usable on a phone and shows abstentions', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await registerAndSaveProfile(page);
  await page.getByText('Thin evidence', { exact: true }).click();
  await page.getByRole('button', { name: 'Run validation' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await expect(verdict.getByText('INSUFFICIENT EVIDENCE', { exact: true })).toBeVisible();
  await expect(verdict.getByText('Abstained', { exact: true })).toHaveCount(6);
  await expect(verdict.getByRole('button', { name: 'Apply as next version' })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('a student can challenge a claim, see the review, and reopen the revised verdict', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByRole('button', { name: 'Run validation' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await verdict.getByRole('button', { name: 'Challenge Demand & pain claim', exact: true }).click();
  await expect(verdict.getByText('Claim defended', { exact: true })).toBeVisible();
  await expect(verdict.getByText('BORDERLINE', { exact: true })).toBeVisible();
  await verdict.getByRole('button', { name: 'Challenge Risk claim', exact: true }).click();
  await expect(verdict.getByText('Claim removed', { exact: true })).toBeVisible();
  await expect(verdict.getByText('The cited build-time estimate gives no evidence', { exact: false })).toBeVisible();
  await verdict.getByRole('button', { name: 'Open revised verdict' }).click();
  await expect(verdict.getByText('INSUFFICIENT EVIDENCE', { exact: true })).toBeVisible();
  await expect(verdict.getByText('Idea version 2', { exact: false })).toBeVisible();
  await expect(verdict.getByText('Abstained', { exact: true })).toHaveCount(1);
  await expect(page.getByRole('region', { name: 'Run activity' })).toContainText('POST /check');
});

test('Discover ranks evidence-backed ideas and opens the Validate verdict', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByRole('button', { name: 'Discover', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Discover ideas' })).toBeVisible();
  await page.getByRole('button', { name: 'Find ideas' }).click();
  const results = page.getByRole('region', { name: 'Discover results' });
  await expect(results.getByText('completed', { exact: true })).toBeVisible();
  await expect(results.locator('.candidate-heading h3')).toHaveText([
    'Campus import helper', 'Flaky test triage digest',
  ]);
  await expect(results.getByText('GO', { exact: true })).toBeVisible();
  await expect(results.getByText('PIVOT', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Discover debate' })).toContainText('The proposal was removed.');
  await results.getByText('Profile fit & gap evidence', { exact: true }).first().click();
  await expect(results.getByRole('link', { name: 'fixture-forum' }).first()).toBeVisible();
  await results.getByRole('button', { name: 'Open verdict' }).first().click();
  await expect(page.getByRole('region', { name: 'Verdict' }).getByText('BORDERLINE', { exact: true })).toBeVisible();
});

test('live Discover reports when no indexed niche matches', async ({ page }) => {
  test.skip(process.env.SCD_LIVE_DISCOVER_TEST !== '1', 'Requires the live Trends and validation services');
  await registerAndSaveProfile(page);
  await page.getByRole('button', { name: 'Discover', exact: true }).click();
  await page.getByLabel('Evidence source').selectOption('live');
  await page.getByLabel('Niche', { exact: true }).fill('unmatched-integration-fixture-niche');
  await page.getByRole('button', { name: 'Find ideas' }).click();
  const results = page.getByRole('region', { name: 'Discover results' });
  await expect(results.getByText('No indexed niche matched your search.')).toBeVisible({ timeout: 12_000 });
  await expect(results.getByRole('button', { name: 'Open verdict' })).toHaveCount(0);
});

test('guided Validate pauses for clarification and approval before the recorded search', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByText('Guided search', { exact: true }).click();
  await page.getByRole('button', { name: 'Run validation' }).click();
  const clarification = page.getByRole('region', { name: 'Clarification needed' });
  await expect(clarification.getByRole('heading', { name: 'Who would use this first?' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toHaveCount(0);
  await clarification.getByRole('button', { name: 'Student clubs' }).click();
  const approval = page.getByRole('region', { name: 'Budget approval' });
  await expect(approval.getByRole('row', { name: /Cost/ })).toContainText('$0.04 · Over limit');
  await approval.getByRole('button', { name: 'Approve recorded search' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await expect(verdict.getByText('GO', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Run activity' })).toContainText('$0.04 simulated');
  await expect(page.getByRole('region', { name: 'Run activity' })).toContainText('$0.00');
});

test('declining the recorded search continues to a thin-evidence verdict', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByText('Guided search', { exact: true }).click();
  await page.getByRole('button', { name: 'Run validation' }).click();
  await page.getByRole('button', { name: 'Student clubs' }).click();
  await page.getByRole('button', { name: 'Continue without search' }).click();
  const verdict = page.getByRole('region', { name: 'Verdict', exact: true });
  await expect(verdict.getByText('INSUFFICIENT EVIDENCE', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Run activity' })).toContainText('Deep search declined.');
  await expect(page.getByRole('region', { name: 'Run activity' })).not.toContainText('simulated');
});

test('AgenticOps shows the real run trace and replays its saved verdict', async ({ page }) => {
  await registerAndSaveProfile(page);
  await page.getByRole('button', { name: 'Run validation' }).click();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'View trace', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'AgenticOps', exact: true })).toBeVisible();
  const trace = page.getByRole('region', { name: 'Run trace', exact: true });
  const completed = trace.getByRole('row').filter({ hasText: 'Verdict ready.' });
  await expect(completed.getByRole('cell').last()).toHaveText(/.+ ms/);
  await expect(page.getByRole('heading', { name: 'Measured agent latency' })).toBeVisible();
  await trace.getByRole('button', { name: 'Replay verdict', exact: true }).click();
  await expect(trace.getByRole('status')).toContainText('Replay matches the saved verdict');
  await trace.getByRole('button', { name: 'Open verdict', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toBeVisible();
});

test('an identical validation shows its verdict cache hit', async ({ page }) => {
  await registerAndSaveProfile(page);
  const activity = page.getByRole('region', { name: 'Run activity' });
  await page.getByRole('button', { name: 'Run validation' }).click();
  await expect(activity.getByText('Verdict cache miss', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Run validation' }).click();
  await expect(activity.getByText('Verdict cache hit', { exact: true })).toBeVisible();
});
