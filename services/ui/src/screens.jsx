import { useEffect, useState } from 'react';
import { request } from './api.js';
import { Badge, Notice, PageHeading, PanelHeading, dimensions, goals, number } from './display.jsx';

export function AuthScreen({ onSession }) {
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    const credentials = Object.fromEntries(new FormData(event.currentTarget));
    setError('');
    setBusy(true);
    try {
      if (register) await request('/auth/register', { method: 'POST', body: credentials });
      const session = await request('/auth/login', { method: 'POST', body: credentials });
      onSession(session, register);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="auth-layout">
    <section className="auth-form">
      <PageHeading title={register ? 'Create your account' : 'Sign in to Idea Lab'}
        subtitle={register ? 'Set up your profile so verdicts can reflect your time and skills.' : 'Open your profile, saved ideas, and validation runs.'} />
      <form className="panel form-stack" onSubmit={submit}>
        <label>Email<input name="email" type="email" autoComplete="email" required placeholder="student@example.com" /></label>
        <label>Password<input name="password" type="password" minLength={8} maxLength={128} required
          autoComplete={register ? 'new-password' : 'current-password'} placeholder={register ? 'At least 8 characters' : 'Your password'} /></label>
        <Notice error>{error}</Notice>
        <button className="button primary full" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
        <p className="switch-auth">{register ? 'Already have an account?' : 'New to Idea Lab?'}{' '}
          <button type="button" className="text-button" disabled={busy} onClick={() => { setRegister(!register); setError(''); }}>
            {register ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </form>
    </section>
    <section className="auth-guide">
      <div className="guide-art" aria-hidden="true">
        <div className="guide-orbit orbit-one" /><div className="guide-orbit orbit-two" />
        <div className="guide-orbit orbit-three" /><div className="guide-center"><i /><i /><i /><i /></div>
      </div>
      <h2>How ideas are evaluated</h2>
      <p>Each verdict uses your goals, skills, and available time alongside six evidence-based scores.</p>
      <ul className="guide-dimensions">
        {Object.entries(dimensions).map(([key, label]) => <li key={key}><span />{label}</li>)}
      </ul>
    </section>
  </div>;
}

export function ProfileScreen({ profile, api, onSaved }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [success, setSuccess] = useState(false);

  async function save(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const split = (value) => value.split(',').map((entry) => entry.trim()).filter(Boolean);
    const body = {
      skills: split(fields.skills), interests: split(fields.interests),
      hours_per_week: Number(fields.hours_per_week), weeks_available: Number(fields.weeks_available),
      team_size: Number(fields.team_size), compute: fields.compute, goal: fields.goal,
    };
    setBusy(true);
    setError('');
    setSuccess(false);
    try {
      onSaved(await api('/profile', { method: 'PUT', body }));
      setSuccess(true);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <PageHeading title="Student profile" subtitle="Your goal and available time shape each new verdict." />
    <section className="panel form-panel">
      <PanelHeading title="Profile details" action={profile && <span className="version-label">Version {profile.version}</span>} />
      <form key={profile?.version || 0} className="form-stack" onSubmit={save}>
        <div className="field-grid">
          <label>Goal<select name="goal" defaultValue={profile?.goal || 'portfolio'}>
            {Object.entries(goals).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
          <label>Compute<select name="compute" defaultValue={profile?.compute || 'laptop'}>
            <option value="laptop">Laptop</option><option value="free_gpu">Free GPU</option><option value="paid">Paid compute</option>
          </select></label>
        </div>
        <div className="field-grid three">
          <label>Hours per week<input name="hours_per_week" type="number" step="any" min="0" required defaultValue={profile?.hours_per_week ?? 10} /></label>
          <label>Weeks available<input name="weeks_available" type="number" min="1" required defaultValue={profile?.weeks_available ?? 8} /></label>
          <label>Team size<input name="team_size" type="number" min="1" required defaultValue={profile?.team_size ?? 2} /></label>
        </div>
        <label>Skills<input name="skills" defaultValue={profile?.skills.join(', ')} placeholder="Python, React, SQL" />
          <small>Separate entries with commas.</small></label>
        <label>Interests<input name="interests" defaultValue={profile?.interests.join(', ')} placeholder="Education, productivity" /></label>
        <Notice error>{error}</Notice>
        <Notice>{success && 'Profile saved.'}</Notice>
        <button className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button>
      </form>
    </section>
  </>;
}

const schedulingDiscussions = {
  topic: 'scheduling',
  card_id: 'card_8d750dba58fc6713d6a549cb5b45d70e',
  product_source_id: 'github:524992125',
  targets: [
    { operation: 'github_issue', repository: 'thunderbird/appointment', number: 722 },
    { operation: 'github_issue', repository: 'thunderbird/appointment', number: 1040 },
    { operation: 'github_issue', repository: 'thunderbird/appointment', number: 905 },
    { operation: 'hn_comment', item_id: 47786264 },
  ],
};

export function ValidateForm({ profile, api, onRun, goProfile }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [draft, setDraft] = useState({ title: '', idea: '', fixture: 'portfolio' });
  const [live, setLive] = useState({ audience: '', feature: '', public_search: '', include_discussion: false });
  const liveMode = draft.fixture === 'live';

  function fillExample() {
    setDraft({
      title: 'Campus import helper',
      idea: 'Help student societies validate CSV headers and import member lists. The idea targets clubs that repeatedly upload spreadsheets.',
      fixture: 'portfolio',
    });
    setError('');
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const { include_discussion, ...liveFields } = live;
      const body = liveMode ? { ...draft, live: { ...liveFields, public_search: live.public_search.trim() || null,
        ...(include_discussion ? { discussion: schedulingDiscussions } : {}) } } : draft;
      onRun((await api('/validate', { method: 'POST', body })).run_id);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel" aria-label="Idea brief">
    <PanelHeading title="Idea brief" detail="Describe the problem and who faces it." action={<button className="button secondary compact" onClick={fillExample}>Use example</button>} />
    <form className="form-stack" onSubmit={submit}>
      <label>Idea title<input required minLength={liveMode ? 2 : 1} maxLength={liveMode ? 150 : 160} placeholder="e.g. Campus import helper"
        value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} /></label>
      <label>Idea description<textarea required minLength={liveMode ? 5 : 1} maxLength={liveMode ? 1200 : 4000} rows={5} placeholder="Who would use this and what would it help them do?"
        value={draft.idea} onChange={(event) => setDraft({ ...draft, idea: event.target.value })} /></label>
      <fieldset><legend>Validation mode</legend><div className="segments">
        {[['portfolio', 'Portfolio example'], ['thin-evidence', 'Thin evidence'], ['guided-evidence', 'Guided search'], ['live', 'Live evidence']].map(([value, label]) => <label key={value}>
          <input type="radio" name="fixture" value={value} checked={draft.fixture === value}
            onChange={() => setDraft({ ...draft, fixture: value })} /><span>{label}</span>
        </label>)}
      </div><small>{liveMode ? 'Score against the indexed public evidence.' : draft.fixture === 'guided-evidence' ? 'Try the clarification and recorded budget decision.' : 'Demo evidence and scores come from the selected scenario.'}</small></fieldset>
      {liveMode && <>
        <label>Target audience<input required minLength={2} maxLength={96} value={live.audience}
          onChange={(event) => setLive({ ...live, audience: event.target.value })} /></label>
        <label>Core feature<input required minLength={2} maxLength={96} value={live.feature}
          onChange={(event) => setLive({ ...live, feature: event.target.value })} /></label>
        <label>Public npm search (optional)<input minLength={2} maxLength={80} value={live.public_search}
          disabled={live.include_discussion}
          onChange={(event) => setLive({ ...live, public_search: event.target.value })} />
          <small>Use public keywords. The Tool Layer sends them to npm only after approval.</small>
        </label>
        {import.meta.env.VITE_DISCUSSION_COLLECTION === '1' && <>
          <label><input type="checkbox" checked={live.include_discussion} disabled={!!live.public_search.trim()}
            onChange={(event) => setLive({ ...live, include_discussion: event.target.checked })} />
            Review four public scheduling reports about Thunderbird Appointment</label>
          <small>Review the exact sources and approve their collection before they are read.</small>
        </>}
      </>}
      <Notice error>{error}</Notice>
      {profile === null && <div className="notice">Save your student profile to run a validation. <button type="button" className="text-button" onClick={goProfile}>Set up profile</button></div>}
      <button className="button primary" disabled={!profile || busy}>{busy ? 'Starting…' : 'Run validation'}</button>
    </form>
  </section>;
}

function useList(api, path) {
  const [list, setList] = useState([]);
  const [next, setNext] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    api(path, { signal: controller.signal })
      .then((page) => { setList(page.items); setNext(page.next_offset); })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [api, path]);

  async function loadMore() {
    setBusy(true);
    setError('');
    try {
      const page = await api(`${path}?offset=${next}`);
      setList((items) => [...items, ...page.items.filter((row) => !items.some((item) => item.run_id === row.run_id))]);
      setNext(page.next_offset);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return { list, next, busy, error, loadMore };
}

function RunRow({ run, open, title }) {
  return <div className="run-row">
    <div><strong>{title || run.title}</strong><small>{new Date(run.created_at).toLocaleDateString()} · Profile v{run.profile_version}</small></div>
    <Badge value={run.status} />
    <button className="button secondary compact" onClick={() => open(run.run_id)}>Open v{run.version}</button>
  </div>;
}

function Versions({ api, idea, open }) {
  const { list, next, busy, error, loadMore } = useList(api, `/ideas/${idea.idea_id}/versions`);
  return <div className="versions">
    <Notice error>{error}</Notice>
    {busy && list.length === 0 && <p className="subtle">Loading versions…</p>}
    {list.map((run) => <RunRow key={run.run_id} run={run} open={open} title={`Version ${run.version}`} />)}
    {next != null && <button className="button secondary compact" disabled={busy} onClick={loadMore}>Load older versions</button>}
  </div>;
}

export function HistoryScreen({ api, open, start }) {
  const { list, next, busy, error, loadMore } = useList(api, '/ideas');
  const [expanded, setExpanded] = useState(null);
  return <>
    <PageHeading title="Idea history" subtitle="Reopen a verdict or review how an idea changed."
      action={<button className="button primary" onClick={start}>New validation</button>} />
    <section className="panel history-list" aria-label="Saved ideas">
      <PanelHeading title="Saved ideas" detail="Latest version of each idea" />
      <Notice error>{error}</Notice>
      {busy && list.length === 0 && <p className="subtle">Loading ideas…</p>}
      {!busy && !error && list.length === 0 && <p className="subtle">Completed and in-progress ideas will appear here.</p>}
      {list.map((idea) => <article className="history-item" key={idea.idea_id}>
        <RunRow run={idea} open={open} />
        <button className="text-button" aria-expanded={expanded === idea.idea_id}
          onClick={() => setExpanded(expanded === idea.idea_id ? null : idea.idea_id)}>
          {expanded === idea.idea_id ? 'Hide versions' : 'View versions'}
        </button>
        {expanded === idea.idea_id && <Versions api={api} idea={idea} open={open} />}
      </article>)}
      {next != null && <button className="button secondary compact" disabled={busy} onClick={loadMore}>Load more ideas</button>}
    </section>
  </>;
}

function ScoreCell({ score }) {
  return <><strong>{score.status === 'scored' ? `${number(score.score)} / 5` : 'Abstained'}</strong><small>{score.reason}</small></>;
}

export function CompareScreen({ api, initial, open }) {
  const { list, next, busy, error, loadMore } = useList(api, '/runs');
  const [left, setLeft] = useState(initial || '');
  const [right, setRight] = useState('');
  const [comparison, setComparison] = useState(null);
  const [comparing, setComparing] = useState(false);
  const [comparisonError, setComparisonError] = useState('');
  const runs = list.filter((run) => run.status === 'completed');

  async function compare(event) {
    event.preventDefault();
    setComparing(true);
    setComparison(null);
    setComparisonError('');
    try {
      setComparison(await api(`/compare?left=${left}&right=${right}`));
    } catch (failure) {
      setComparisonError(failure.message);
    } finally {
      setComparing(false);
    }
  }

  return <>
    <PageHeading title="Compare verdicts" subtitle="See how two runs differ across the six scoring dimensions." />
    <section className="panel form-panel">
      <PanelHeading title="Select two runs" />
      <form className="form-stack" onSubmit={compare}>
        <div className="field-grid">
          {[['First run', left, setLeft], ['Second run', right, setRight]].map(([label, selected, setValue]) => <label key={label}>{label}
            <select value={selected} onChange={(event) => { setValue(event.target.value); setComparison(null); }} required>
              <option value="">Select a completed run</option>
              {runs.map((run) => <option key={run.run_id} value={run.run_id}>{run.title} · v{run.version}</option>)}
              {selected && !runs.some((run) => run.run_id === selected) && <option value={selected}>Selected version</option>}
            </select>
          </label>)}
        </div>
        <Notice error>{error || comparisonError}</Notice>
        {!busy && runs.length < 2 && <p className="subtle">Run at least two validations, or apply a what-if to create a second version.</p>}
        <div className="button-group">
          <button className="button primary" disabled={!left || !right || left === right || comparing}>{comparing ? 'Comparing…' : 'Compare runs'}</button>
          {next != null && <button type="button" className="button secondary" disabled={busy} onClick={loadMore}>Load more runs</button>}
        </div>
      </form>
    </section>
    {comparison && <section className="panel comparison">
      <PanelHeading title="Comparison" />
      <div className="table-scroll"><table>
        <thead><tr><th scope="col">Dimension</th>
          {[comparison.left, comparison.right].map((run) => <th key={run.run_id} scope="col">
            <button className="text-button" onClick={() => open(run.run_id)}>{run.title} · v{run.version}</button>
            <div className="badge-group"><Badge value={run.result.verdict} /><Badge value={run.result.stability} /></div>
            <small>Weighted score {number(run.result.score)}</small>
          </th>)}
        </tr></thead>
        <tbody>{comparison.dimensions.map((row) => <tr key={row.dimension}>
          <th scope="row">{dimensions[row.dimension]}</th><td><ScoreCell score={row.left} /></td><td><ScoreCell score={row.right} /></td>
        </tr>)}</tbody>
      </table></div>
    </section>}
  </>;
}
