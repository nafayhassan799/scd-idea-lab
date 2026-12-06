import { randomUUID } from 'node:crypto';
import { test, expect } from '@playwright/test';

// This opt-in test must be pointed at the isolated M10-backed browser stack.
test('live browser path produces an attributable M10 score', async ({ page }) => {
  test.skip(process.env.SCD_M10_BROWSER_TEST !== '1', 'Requires the isolated live M10 stack');
  test.setTimeout(180_000);
  let result = null;
  page.on('response', async (response) => {
    if (!response.url().includes('/runs/') || response.status() !== 200) return;
    try {
      const data = await response.json();
      if (data.result?.scores) result = data.result;
    } catch { /* Other run endpoints do not return a verdict JSON body. */ }
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Email').fill(`m10-${randomUUID()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill(`test-${randomUUID()}`);
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await page.getByLabel('Skills', { exact: false }).fill('Python, SQL');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('status')).toHaveText('Profile saved.');
  await page.getByRole('button', { name: 'Validate', exact: true }).click();
  await page.getByRole('button', { name: 'Use example' }).click();
  await page.getByRole('radio', { name: 'Live evidence' }).check();
  await page.getByLabel('Idea title').fill('Expense tracking for student societies');
  await page.getByLabel('Idea description').fill('Help student societies track expenses and keep a clear record of club spending.');
  await page.getByLabel('Target audience').fill('student societies');
  await page.getByLabel('Core feature').fill('expense tracking');
  await page.getByRole('button', { name: 'Run validation' }).click();
  await expect(page.getByRole('region', { name: 'Verdict', exact: true })).toBeVisible({ timeout: 150_000 });
  await expect.poll(() => result?.scores?.length ?? 0, { timeout: 10_000 }).toBe(6);
  const summary = { verdict: result.verdict, evidence: result.evidence?.length ?? 0,
    scores: result.scores.map(({ dimension, status, model }) => ({ dimension, status, model })) };
  console.log('M10_BROWSER_RESULT', JSON.stringify(summary));
  expect(summary.evidence).toBeGreaterThan(0);
  const expectedModel = process.env.SCD_M10_EXPECTED_MODEL || 'qwen2.5-1.5b-m10-63f44df27a93e5dc';
  const tunedScores = result.scores.filter((score) => score.status === 'scored' && score.model === expectedModel);
  expect(tunedScores.length).toBeGreaterThan(0);
  const evidenceIds = new Set(result.evidence.map((item) => item.evidence_id));
  for (const score of tunedScores) {
    expect(score.evidence_ids.length).toBeGreaterThan(0);
    expect(score.evidence_ids.every((id) => evidenceIds.has(id))).toBe(true);
  }
});
