import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { GuidancePanel } from '../src/guidance.jsx';

afterEach(cleanup);

test('discussion approval displays exact sources and submits their scope hash', async () => {
  const api = vi.fn().mockResolvedValue({});
  const resolved = vi.fn();
  const run = { run_id: 'fixture-run', status: 'waiting_approval', guidance: {
    mode: 'live', discussion_hash: 'a'.repeat(64),
    budget: { limit: { pages: 0, steps: 0, tokens: 0, cost_cents: 0 },
      search: { pages: 2, steps: 2, tokens: 0, cost_cents: 0 } },
    discussion_plan: { targets: [
      { operation: 'github_issue', repository: 'fixture/product', number: 7 },
      { operation: 'hn_comment', item_id: 42 },
    ] },
  } };
  render(<GuidancePanel run={run} api={api} onResolved={resolved} />);
  expect(screen.getByRole('link', { name: 'https://github.com/fixture/product/issues/7' })).toBeTruthy();
  expect(screen.getByRole('link', { name: 'https://news.ycombinator.com/item?id=42' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Approve these reports' }));
  await waitFor(() => expect(api).toHaveBeenCalledWith('/runs/fixture-run/approve', {
    method: 'POST', body: { decision: 'approve', scope_hash: 'a'.repeat(64) },
  }));
  expect(resolved).toHaveBeenCalledOnce();
});
