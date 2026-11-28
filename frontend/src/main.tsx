import { useEffect } from 'react';
import { createRoot } from 'react-dom/client';
import { CompanyPage } from './CompanyPage';
import { Results, Start } from './Registry';
import { useRead, type Edition } from './api';
import { Notice, Shell } from './components';
import './design.css';

const query = new URLSearchParams(location.search);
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
const screen = euid ? 'company' : location.pathname === '/rezultate' ? 'results' : 'start';
const theme = localStorage.getItem('companywatch-theme');
document.documentElement.dataset.theme = theme === 'dark' || theme === 'light'
  ? theme : matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
document.title = ({
  start: 'Caută firme', results: 'Rezultatele căutării', company: 'Profilul firmei',
})[screen] + ' · CompanyWatch';

function App() {
  const { load, retry } = useRead<{ items: Edition[] }>('/versions');
  const editions = load.state === 'success' ? load.data.items : [];
  const current = editions.find(edition => edition.current);
  const pinned = query.get('version');
  const selected = pinned ? editions.find(edition => edition.version_id === pinned) : current;
  const version = selected?.version_id;
  useEffect(() => {
    if (screen !== 'results' || pinned || !version) return;
    const url = new URL(location.href);
    url.searchParams.set('version', version);
    window.history.replaceState(null, '', url);
  }, [pinned, version]);
  const registry = { editions, selected, query };
  return <Shell screen={screen} current={current} historyLink={euid ? '#istoric' : undefined} query={query}>
    {load.state === 'error' && <Notice state="error" title="Edițiile nu s-au încărcat" retry={retry} error={load.error} />}
    {screen === 'start' && <Start {...registry} />}
    {screen !== 'start' && load.state !== 'success' && <h1>{screen === 'results' ? 'Rezultatele căutării' : 'Profilul firmei'}</h1>}
    {screen !== 'start' && load.state === 'loading' && <Notice state="loading" title="Se încarcă edițiile ONRC" />}
    {screen === 'results' && load.state === 'success' && <Results {...registry} />}
    {euid && load.state === 'success' && <CompanyPage editions={editions} current={current} selected={selected} euid={euid} query={query} />}
  </Shell>;
}

const container = document.getElementById('root');
if (container) createRoot(container).render(<App />);
