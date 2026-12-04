import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { Activity, Verdict } from '../src/display.jsx';

afterEach(cleanup);

test('activity shows recorded steps, tool, and spend', () => {
  const { rerender } = render(<Activity events={[]} />);
  expect(screen.getByText('Activity will appear once you start a run.')).toBeTruthy();
  rerender(<Activity runId="test-run" snapshot={{ status: 'running' }} events={[{
    sequence: 1, agent: 'verdict', status: 'running', message: 'Evaluating.',
    tool: 'POST /verdict', spend_usd: 0,
  }]} />);
  expect(screen.getByText('Verdict Engine')).toBeTruthy();
  expect(screen.getByText('POST /verdict')).toBeTruthy();
  expect(screen.getByText('$0.00')).toBeTruthy();
});

test('verdict shows evidence, abstention and a version-matched what-if action', () => {
  const run = {
    run_id: 'test-run', version: 2, profile_version: 1, title: 'Recorded fixture',
    result: {
      verdict: 'GO', stability: 'BORDERLINE', score: 70.5, confidence: 0.8, reason: 'Gates pass.',
      weights: { competition: 15, risk: 10 },
      gates: [{ gate: 'evidence', status: 'pass', reason: 'Three sources.' }],
      scores: [
        { dimension: 'competition', status: 'scored', score: 2, reason: 'Overlap.', evidence_ids: ['e1'] },
        { dimension: 'risk', status: 'abstained', reason: 'No relevant evidence.' },
      ],
      evidence: [{ evidence_id: 'e1', source: 'Fixture source', url: 'https://example.com/source', quote: 'Fixture quote' }],
      sensitivity: { flips: [] }, what_would_make_go: [],
    },
  };
  const choice = { change_id: 'narrow-campus-segment', description: 'Focus on student clubs.' };
  const apply = vi.fn();
  const { rerender } = render(<Verdict run={run} apply={apply} offer={{ base_version: 1, options: [choice] }} />);
  expect(screen.queryByRole('button', { name: 'Apply as next version' })).toBeNull();
  rerender(<Verdict run={run} apply={apply} offer={{ base_version: 2, options: [choice] }} />);
  const verdict = within(screen.getByRole('region', { name: 'Verdict' }));
  expect(verdict.getByText('Abstained')).toBeTruthy();
  expect(verdict.getByRole('link', { name: 'Fixture source' }).href).toBe('https://example.com/source');
  fireEvent.click(verdict.getByRole('button', { name: 'Apply as next version' }));
  expect(apply).toHaveBeenCalledWith(choice);
});
