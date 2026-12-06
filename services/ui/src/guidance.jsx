import { useState } from 'react';
import { Notice, PanelHeading, number } from './display.jsx';

const units = [
  ['pages', 'Pages'],
  ['tokens', 'Tokens'],
  ['steps', 'Steps'],
  ['cost_cents', 'Cost'],
];

function showUsage(key, value) {
  return key === 'cost_cents' ? `$${(value / 100).toFixed(2)}` : number(value);
}

export function GuidancePanel({ run, api, onResolved }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const budget = run.guidance.budget;
  const live = run.guidance.mode === 'live';
  const discussion = run.guidance.discussion_plan;

  function decision(value) {
    return discussion ? { decision: value, scope_hash: run.guidance.discussion_hash } : { decision: value };
  }

  async function send(action, body) {
    setBusy(true);
    setError('');
    try {
      await api(`/runs/${run.run_id}/${action}`, { method: 'POST', body });
      onResolved();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  if (run.status === 'waiting_clarification') {
    return <section className="panel guidance-panel" aria-label="Clarification needed">
      <PanelHeading title="Who would use this first?" detail="The answer determines whether the recorded evidence search covers your audience." />
      <div className="button-group">
        <button className="button primary" disabled={busy} onClick={() => send('answer', { audience: 'student-clubs' })}>Student clubs</button>
        <button className="button secondary" disabled={busy} onClick={() => send('answer', { audience: 'other' })}>Another audience</button>
      </div>
      <Notice error>{error}</Notice>
    </section>;
  }

  return <section className="panel guidance-panel" aria-label="Budget approval">
    <PanelHeading title="Approve deeper evidence search?"
      detail={discussion ? 'Review the exact public reports before collecting them. These project-affiliated reports are grouped as one origin.' : live ? 'This public npm search needs a budget increase. Scoring uses evidence already in the knowledge index.' : 'The recorded search for student clubs exceeds this run’s limits. Choose whether to use the additional evidence.'} />
    {discussion && <ul>{discussion.targets.map((target) => {
      const url = target.operation === 'github_issue'
        ? `https://github.com/${target.repository}/issues/${target.number}`
        : `https://news.ycombinator.com/item?id=${target.item_id}`;
      return <li key={url}><a href={url} target="_blank" rel="noreferrer">{url}</a></li>;
    })}</ul>}
    <div className="table-scroll"><table className="guidance-budget">
      <thead><tr><th scope="col">Resource</th><th scope="col">Run limit</th><th scope="col">{live ? 'Proposed limit' : 'Recorded estimate'}</th></tr></thead>
      <tbody>{units.map(([key, label]) => <tr key={key}>
        <th scope="row">{label}</th><td>{showUsage(key, budget.limit[key])}</td>
        <td className={budget.search[key] > budget.limit[key] ? 'over-limit' : undefined}>
          {showUsage(key, budget.search[key])}{budget.search[key] > budget.limit[key] && ' · Over limit'}
        </td>
      </tr>)}</tbody>
    </table></div>
    <p className="subtle">{discussion ? 'Collection uses no paid model calls. Project-affiliated reports do not become independent sources.' : live ? 'The public npm search uses no paid model calls.' : 'Recorded usage only. Actual cost is $0.00.'}</p>
    <div className="button-group">
      <button className="button primary" disabled={busy} onClick={() => send('approve', decision('approve'))}>{discussion ? 'Approve these reports' : live ? 'Approve public search' : 'Approve recorded search'}</button>
      <button className="button secondary" disabled={busy} onClick={() => send('approve', decision('decline'))}>Continue without search</button>
    </div>
    <Notice error>{error}</Notice>
  </section>;
}
