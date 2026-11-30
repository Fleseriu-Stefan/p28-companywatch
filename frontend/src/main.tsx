import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Account } from './Account';
import { Analysis } from './Analysis';
import { Changelog } from './Changelog';
import { CompanyPage } from './CompanyPage';
import { CompanyVisits } from './CompanyVisits';
import { DataDocumentation } from './DataDocumentation';
import { Results, Start } from './Registry';
import { SavedViews } from './SavedViews';
import { ApiError, readOperator, useRead, type Edition, type Operator, type SavedView } from './api';
import { Notice, Shell } from './components';
import './design.css';

const initialQuery = new URLSearchParams(location.search);
const companyPrefix = '/firma/';
function companyEuid() {
  if (!location.pathname.startsWith(companyPrefix)) return null;
  try {
    return decodeURIComponent(location.pathname.slice(companyPrefix.length)) || null;
  } catch {
    return null;
  }
}
const euid = companyEuid();
const savedSlug = /^\/v\/([^/]+)$/.exec(location.pathname)?.[1];
const routeScreen = euid ? 'company' : location.pathname === '/editii' ? 'changelog'
  : location.pathname === '/analiza' ? 'analysis'
  : location.pathname === '/vizualizari' ? 'saved-views'
  : location.pathname === '/vizitate' ? 'company-visits'
  : location.pathname === '/despre-date' ? 'data-documentation'
  : location.pathname === '/rezultate' || savedSlug ? 'results' : 'start';
const theme = localStorage.getItem('companywatch-theme');
document.documentElement.dataset.theme = theme === 'dark' || theme === 'light'
  ? theme : matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
const screenTitles = {
  start: 'Caută firme', results: 'Rezultatele căutării', company: 'Profilul firmei',
  changelog: 'Compară ediții', analysis: 'Analiză ONRC', 'saved-views': 'Vizualizări salvate',
  'company-visits': 'Firme vizitate', 'data-documentation': 'Despre date',
};

function App() {
  const [operator, setOperator] = useState<Operator | false | null>(null);
  const signedIn = operator === null ? null : Boolean(operator);
  useEffect(() => {
    readOperator<Operator>('/auth/me').then(
      user => setOperator(current => current ?? user),
      () => setOperator(current => current ?? false),
    );
  }, []);
  const { load, retry } = useRead<{ items: Edition[] }>('/versions');
  const saved = useRead<SavedView>(savedSlug ? `/saved-views/${encodeURIComponent(savedSlug)}` : null);
  const savedView = saved.load.state === 'success' ? saved.load.data : undefined;
  const savedAnalysis = savedView?.kind === 'analysis' ? savedView : undefined;
  const screen = savedAnalysis ? 'analysis' : routeScreen;
  const screenTitle = savedAnalysis ? 'Vizualizare salvată' : screenTitles[screen];
  useEffect(() => { document.title = screenTitle + ' · CompanyWatch'; }, [screenTitle]);
  const query = savedSlug ? new URLSearchParams() : initialQuery;
  if (savedView?.kind === 'search') {
    for (const [key, value] of Object.entries(savedView.filters)) if (value) query.set(key, value);
    query.set('version', savedView.version_id);
  }
  const editions = load.state === 'success' ? load.data.items : [];
  const current = editions.find(edition => edition.current);
  const pinned = query.get('version');
  const selected = pinned ? editions.find(edition => edition.version_id === pinned) : current;
  const version = selected?.version_id;
  useEffect(() => {
    if (screen !== 'results' || savedSlug || pinned || !version) return;
    const url = new URL(location.href);
    url.searchParams.set('version', version);
    window.history.replaceState(null, '', url);
  }, [pinned, screen, version]);
  const registry = { editions, selected, query };
  const account = <Account operator={operator} onChange={setOperator} />;
  const awaitsEditions = screen !== 'start' && screen !== 'saved-views' && screen !== 'company-visits'
    && screen !== 'data-documentation';
  return <Shell screen={screen} current={current} signedIn={signedIn === true} query={query} account={account}>
    {(awaitsEditions || screen === 'start') && load.state === 'error' && <Notice state="error" title="Edițiile nu s-au încărcat" retry={retry} error={load.error} />}
    {screen === 'start' && <Start {...registry} />}
    {screen === 'saved-views' && <SavedViews />}
    {screen === 'data-documentation' && <DataDocumentation curator={Boolean(operator && operator.role === 'curator')} />}
    {screen === 'company-visits' && (signedIn
      ? <CompanyVisits onSessionExpired={setOperator} />
      : <>
        <h1>Firme vizitate</h1>
        {signedIn === null
          ? <Notice state="loading" title="Se verifică autentificarea" />
          : <Notice state="empty" title="Autentifică-te pentru a vedea firmele vizitate." />}
      </>)}
    {awaitsEditions && load.state !== 'success' && <h1>{screenTitle}</h1>}
    {awaitsEditions && load.state === 'loading' && <Notice state="loading" title="Se încarcă edițiile ONRC" />}
    {savedSlug && saved.load.state === 'loading' && <Notice state="loading" title="Se încarcă vizualizarea salvată" />}
    {savedSlug && saved.load.state === 'error' && (saved.load.error instanceof ApiError && saved.load.error.status === 404
      ? <Notice state="empty" title="Vizualizarea salvată nu este disponibilă"><a href="/">Revino la căutare</a></Notice>
      : <Notice state="error" title="Vizualizarea salvată nu s-a încărcat" retry={saved.retry} error={saved.load.error} />)}
    {screen === 'results' && load.state === 'success' && (!savedSlug || saved.load.state === 'success')
      && <Results {...registry} signedIn={signedIn === true} onSignOut={() => setOperator(false)} />}
    {euid && load.state === 'success' && <CompanyPage editions={editions} current={current} selected={selected}
      euid={euid} query={query} signedIn={signedIn === true} />}
    {screen === 'changelog' && load.state === 'success' && <Changelog editions={editions} current={current} query={query} />}
    {screen === 'analysis' && load.state === 'success' && <Analysis editions={editions} current={current}
      saved={savedAnalysis} signedIn={signedIn === true} onSignOut={() => setOperator(false)} />}
  </Shell>;
}

const container = document.getElementById('root');
if (container) createRoot(container).render(<App />);
