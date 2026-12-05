import { randomUUID } from 'node:crypto';
import { test, expect } from '@playwright/test';

// Opt-in: performs approved public M5 reads and writes to the configured M6 index.
test('reviewed public discussions require approval and remain product evidence', async ({ page }) => {
  test.skip(process.env.SCD_DISCUSSION_LIVE_TEST !== '1', 'Requires explicit authorization and the isolated live stack');
  test.setTimeout(180_000);
  let runId = null;
  page.on('response', async (response) => {
    if (!response.url().endsWith('/validate') || response.status() !== 202) return;
    try { runId = (await response.json()).run_id; } catch { /* Ignore non-run responses. */ }
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Email').fill(`discussion-${randomUUID()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill(`test-${randomUUID()}`);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await page.getByLabel('Skills', { exact: false }).fill('Python, SQL');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Profile saved.');
  await page.getByRole('button', { name: 'Validate', exact: true }).click();
  await page.getByRole('radio', { name: 'Live evidence' }).check();
  await page.getByLabel('Idea title').fill('Scheduling for student societies');
  await page.getByLabel('Idea description').fill('Help student societies schedule meetings and avoid booking conflicts.');
  await page.getByLabel('Target audience').fill('student societies');
  await page.getByLabel('Core feature').fill('appointment scheduling');
  await page.getByLabel('Review four public scheduling reports about Thunderbird Appointment').check();
  await page.getByRole('button', { name: 'Run validation' }).click();
  const approval = page.getByRole('region', { name: 'Budget approval' });
  await expect(approval).toBeVisible();
  await expect(approval.getByRole('link')).toHaveCount(4);
  await expect(approval).toContainText('grouped as one origin');
  const activity = page.getByRole('region', { name: 'Run activity' });
  await expect(activity).not.toContainText('M5 /fetch and M6 /internal/discussions');
  console.log('DISCUSSION_WAITING_RUN', runId);
  await approval.getByRole('button', { name: 'Approve these reports' }).click();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toBeVisible({ timeout: 150_000 });
  console.log('DISCUSSION_BROWSER_RUN', runId);
  console.log('DISCUSSION_BROWSER_ACTIVITY', await activity.innerText());
  await expect(activity).toContainText(/Reviewed discussion collection completed; indexed changes: [1-5]/);
});

test('declining reviewed discussions does not start collection', async ({ page }) => {
  test.skip(process.env.SCD_DISCUSSION_LIVE_TEST !== '1', 'Requires the isolated live stack');
  test.setTimeout(180_000);
  let runId = null;
  page.on('response', async (response) => {
    if (!response.url().endsWith('/validate') || response.status() !== 202) return;
    try { runId = (await response.json()).run_id; } catch { /* Ignore non-run responses. */ }
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Email').fill(`discussion-decline-${randomUUID()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill(`test-${randomUUID()}`);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await page.getByLabel('Skills', { exact: false }).fill('Python, SQL');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Profile saved.');
  await page.getByRole('button', { name: 'Validate', exact: true }).click();
  await page.getByRole('radio', { name: 'Live evidence' }).check();
  await page.getByLabel('Idea title').fill('Scheduling for student societies');
  await page.getByLabel('Idea description').fill('Help student societies schedule meetings and avoid booking conflicts.');
  await page.getByLabel('Target audience').fill('student societies');
  await page.getByLabel('Core feature').fill('appointment scheduling');
  await page.getByLabel('Review four public scheduling reports about Thunderbird Appointment').check();
  await page.getByRole('button', { name: 'Run validation' }).click();
  const approval = page.getByRole('region', { name: 'Budget approval' });
  await expect(approval).toBeVisible();
  await approval.getByRole('button', { name: 'Continue without search' }).click();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toBeVisible({ timeout: 150_000 });
  const activity = page.getByRole('region', { name: 'Run activity' });
  await expect(activity).not.toContainText('M5 /fetch and M6 /internal/discussions');
  console.log('DISCUSSION_DECLINED_RUN', runId);
  console.log('DISCUSSION_DECLINED_ACTIVITY', await activity.innerText());
});
