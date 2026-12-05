import { useCallback, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/dm-sans';
import { readProgress, request } from './api.js';
import { AgentOpsScreen } from './agentops.jsx';
import { Activity, Brand, Notice, PageHeading, Verdict, goals, number } from './display.jsx';
import { DiscoverScreen } from './discover.jsx';
import { GuidancePanel } from './guidance.jsx';
import { AuthScreen, CompareScreen, HistoryScreen, ProfileScreen, ValidateForm } from './screens.jsx';
import './styles.css';

const SESSION_KEY = 'idea-lab-session';
const navigation = [
  { id: 'discover', label: 'Discover', icon: '✦' },
  { id: 'validate', label: 'Validate', icon: '◇' },
  { id: 'history', label: 'Idea history', icon: '▤' },
  { id: 'compare', label: 'Compare', icon: '▥' },
  { id: 'agentops', label: 'AgenticOps', icon: '≋' },
  { id: 'profile', label: 'Profile', icon: '◉' },
];

function savedSession() {
  try {
    const value = JSON.parse(sessionStorage.getItem(SESSION_KEY));
    return value?.access_token && Date.parse(value.expires_at) > Date.now() ? value : null;
  } catch {
    return null;
  }
}

function Sidebar({ session, view, navigate, logout }) {
  return <aside className="sidebar">
    <Brand />
    {session && <nav aria-label="Workspace">
      {navigation.map(({ id, label, icon }) => <button type="button" key={id} className="nav-item"
        aria-current={view === id ? 'page' : undefined} onClick={() => navigate(id)}>
        <span aria-hidden="true">{icon}</span>{label}
      </button>)}
    </nav>}
    {session && <div className="sidebar-account">
      <span className="avatar" aria-hidden="true">{session.account.email[0].toUpperCase()}</span>
      <div><span title={session.account.email}>{session.account.email}</span><button className="text-button" onClick={logout}>Sign out</button></div>
    </div>}
  </aside>;
}

function useRun(api, token, id) {
  const [state, setState] = useState({ id: null, snapshot: null, events: [], pending: false, error: '' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!id || !token) return;
    const controller = new AbortController();
    const signal = controller.signal;
    setState({ id, snapshot: null, events: [], pending: true, error: '' });
    async function track() {
      try {
        const first = await api(`/runs/${id}`, { signal });
        if (!signal.aborted) setState((current) => ({ ...current, snapshot: first }));
        let cursor = 0;
        while (!signal.aborted) {
          await readProgress(id, token, signal, (event) => {
            cursor = event.sequence;
            if (!signal.aborted) setState((current) => ({ ...current, events: [...current.events, event] }));
          }, cursor);
          const snapshot = await api(`/runs/${id}`, { signal });
          const pending = ['queued', 'running'].includes(snapshot.status);
          if (!signal.aborted) setState((current) => ({ ...current, snapshot, pending }));
          if (!pending) break;
        }
      } catch (failure) {
        if (!signal.aborted) setState((current) => ({ ...current, pending: false, error: failure.message }));
      }
    }
    track();
    return () => controller.abort();
  }, [api, id, token, attempt]);

  const current = state.id === id ? state : { snapshot: null, events: [], pending: Boolean(id), error: '' };
  return { ...current, retry: () => setAttempt((value) => value + 1) };
}

function ValidateScreen({ profile, profileError, api, token, runId, onRun, goProfile, compare, openTrace }) {
  const progress = useRun(api, token, runId);
  const run = progress.snapshot;
  const needsGuidance = run?.guidance && ['waiting_clarification', 'waiting_approval'].includes(run.status);
  const [choices, setChoices] = useState(null);
  const [whatIfError, setWhatIfError] = useState('');
  const [applying, setApplying] = useState(false);
  const [reviewState, setReviewState] = useState({ runId: null, items: [] });
  const [reviewing, setReviewing] = useState(null);
  const [challengeError, setChallengeError] = useState('');
  const idea = run?.result ? run.idea_id : null;
  const reviewedRunId = run?.result ? run.run_id : null;
  const version = run?.version;

  useEffect(() => {
    if (!idea) return;
    const controller = new AbortController();
    setWhatIfError('');
    api(`/ideas/${idea}/whatif`, { signal: controller.signal })
      .then((offer) => { if (!controller.signal.aborted) setChoices(offer); })
      .catch((failure) => { if (!controller.signal.aborted) setWhatIfError(failure.message); });
    return () => controller.abort();
  }, [api, idea, version]);

  useEffect(() => {
    if (!reviewedRunId) return;
    const controller = new AbortController();
    setChallengeError('');
    api(`/runs/${reviewedRunId}/challenges`, { signal: controller.signal })
      .then(({ items }) => {
        if (controller.signal.aborted) return;
        setReviewState((current) => {
          if (current.runId !== reviewedRunId) return { runId: reviewedRunId, items };
          const unseen = items.filter((item) => !current.items.some(
            (existing) => existing.review.dimension === item.review.dimension,
          ));
          return { runId: reviewedRunId, items: [...current.items, ...unseen] };
        });
      })
      .catch((failure) => { if (!controller.signal.aborted) setChallengeError(failure.message); });
    return () => controller.abort();
  }, [api, reviewedRunId]);

  async function challenge(dimension) {
    setReviewing(dimension);
    setChallengeError('');
    try {
      const result = await api(`/ideas/${idea}/challenge`, {
        method: 'POST', body: { base_version: version, dimension },
      });
      setReviewState((current) => ({
        runId: reviewedRunId,
        items: current.runId === reviewedRunId
          ? [...current.items.filter((item) => item.review.dimension !== dimension), result]
          : [result],
      }));
    } catch (failure) {
      setChallengeError(failure.message);
    } finally {
      setReviewing(null);
    }
  }

  async function apply(choice) {
    setApplying(true);
    setWhatIfError('');
    try {
      const started = await api(`/ideas/${idea}/whatif`, {
        method: 'POST', body: { base_version: version, change_id: choice.change_id },
      });
      onRun(started.run_id);
    } catch (failure) {
      setWhatIfError(failure.message);
    } finally {
      setApplying(false);
    }
  }

  return <>
    <PageHeading title="Validate an idea" subtitle="See how an idea holds up against your profile and the available evidence."
      action={profile && <button className="profile-chip" onClick={goProfile}>
        <span className="chip-avatar" aria-hidden="true">◉</span>
        <span><strong>{goals[profile.goal]}</strong><small>{number(profile.hours_per_week)} h/week · Team of {profile.team_size}</small></span>
      </button>} />
    <Notice error>{profileError}</Notice>
    {needsGuidance && <GuidancePanel key={`${run.run_id}-${run.status}`} run={run} api={api} onResolved={progress.retry} />}
    <div className="work-grid">
      <ValidateForm profile={profile} api={api} onRun={onRun} goProfile={goProfile} />
      <Activity runId={runId} {...progress} openTrace={openTrace} />
    </div>
    {run?.error && <Notice error>{run.error}</Notice>}
    {run?.result && <Verdict run={run} offer={choices?.idea_id === idea ? choices : null}
      applying={applying} whatIfError={whatIfError} apply={apply} compare={compare}
      reviews={reviewState.runId === reviewedRunId ? reviewState.items : []}
      challenge={run.guidance?.mode === 'live' ? null : challenge} reviewing={reviewing} challengeError={challengeError}
      openRun={(id) => { onRun(id); window.scrollTo({ top: 0, behavior: 'instant' }); }} />}
  </>;
}

function App() {
  const [session, setSession] = useState(savedSession);
  const [view, setView] = useState('validate');
  const [profile, setProfile] = useState(undefined);
  const [profileError, setProfileError] = useState('');
  const [profileAttempt, setProfileAttempt] = useState(0);
  const [runId, setRunId] = useState(null);
  const [discoveryRun, setDiscoveryRun] = useState(null);
  const [comparisonRun, setComparisonRun] = useState('');
  const [monitorRun, setMonitorRun] = useState('');
  const token = session?.access_token;

  const forgetSession = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY);
    setSession(null);
    setProfile(undefined);
    setProfileError('');
    setRunId(null);
    setDiscoveryRun(null);
    setComparisonRun('');
    setMonitorRun('');
  }, []);

  const api = useCallback(async (path, options) => {
    try {
      return await request(path, { ...options, token });
    } catch (failure) {
      if (failure.status === 401 && token) forgetSession();
      throw failure;
    }
  }, [token, forgetSession]);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    setProfileError('');
    api('/profile', { signal: controller.signal })
      .then((saved) => { if (!controller.signal.aborted) setProfile(saved); })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure.status === 404) setProfile(null);
        else if (failure.status !== 401) setProfileError(failure.message);
      });
    return () => controller.abort();
  }, [token, api, profileAttempt]);

  function navigate(screen) {
    setView(screen);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function signedIn(value, newAccount) {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(value));
    setSession(value);
    navigate(newAccount ? 'profile' : 'validate');
  }

  async function signOut() {
    try {
      await api('/auth/logout', { method: 'POST' });
    } catch {
      // Clear the browser session even if the server is unreachable.
    } finally {
      forgetSession();
      navigate('validate');
    }
  }

  function openRun(id) {
    setRunId(id);
    navigate('validate');
  }

  const currentLabel = session ? navigation.find(({ id }) => id === view)?.label : 'Account';
  return <div className="app-layout">
    <Sidebar session={session} view={view} navigate={navigate} logout={signOut} />
    <div className="main-layout">
      <header className="topbar"><span>Workspace <span aria-hidden="true">/</span> <strong>{currentLabel}</strong></span>
        <span className="mode"><i aria-hidden="true" />Recorded mode</span></header>
      <main className={`content ${session ? '' : 'signed-out'}`} id="content">
        {!session && <AuthScreen onSession={signedIn} />}
        {session && view === 'profile' && (profile === undefined ? <>
          <PageHeading title="Student profile" subtitle="Your goal and available time shape each new verdict." />
          <Notice error={Boolean(profileError)}>{profileError || 'Loading profile…'}</Notice>
          {profileError && <button className="button secondary" onClick={() => setProfileAttempt((attempt) => attempt + 1)}>Retry profile</button>}
        </> : <ProfileScreen profile={profile} api={api} onSaved={(value) => { setProfile(value); setProfileError(''); }} />)}
        {session && view === 'validate' && <ValidateScreen profile={profile} profileError={profileError} api={api} token={token}
          runId={runId} onRun={setRunId} goProfile={() => navigate('profile')}
          compare={(id) => { setComparisonRun(id); navigate('compare'); }}
          openTrace={(id) => { setMonitorRun(id); navigate('agentops'); }} />}
        {session && view === 'discover' && <DiscoverScreen api={api} profile={profile} runId={discoveryRun}
          onRun={setDiscoveryRun} openVerdict={openRun} goProfile={() => navigate('profile')} />}
        {session && view === 'history' && <HistoryScreen api={api} open={openRun} start={() => { setRunId(null); navigate('validate'); }} />}
        {session && view === 'compare' && <CompareScreen api={api} initial={comparisonRun} open={openRun} />}
        {session && view === 'agentops' && <AgentOpsScreen api={api} initialRun={monitorRun} openVerdict={openRun} />}
      </main>
    </div>
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
