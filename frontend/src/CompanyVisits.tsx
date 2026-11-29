import { useEffect, useState } from 'react';
import { ApiError, operatorRequest, readOperator, useRead } from './api';
import { Notice } from './components';

type Visit = { euid: string; name: string; last_visited_at: string };

const visitedAt = new Intl.DateTimeFormat('ro-RO', {
  dateStyle: 'short', timeStyle: 'medium', timeZone: 'UTC',
});

export function CompanyVisits({ onSessionExpired }: { onSessionExpired: (signedIn: false) => void }) {
  const { load, retry } = useRead<{ items: Visit[] }>('/company-visits', 0, readOperator);
  const [clearing, setClearing] = useState(false);
  const [clearError, setClearError] = useState(false);
  const visits = load.state === 'success' ? load.data.items : [];
  const sessionExpired = load.state === 'error' && load.error instanceof ApiError && load.error.status === 401;

  useEffect(() => {
    if (sessionExpired) onSessionExpired(false);
  }, [onSessionExpired, sessionExpired]);

  async function clearVisits() {
    setClearing(true);
    setClearError(false);
    try {
      await operatorRequest('/company-visits', undefined, { method: 'DELETE' });
      retry();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onSessionExpired(false);
      else setClearError(true);
    } finally {
      setClearing(false);
    }
  }

  return <>
    <div className="flow between">
      <h1>Firme vizitate</h1>
      {visits.length > 0 && <button type="button" disabled={clearing} onClick={clearVisits}>
        {clearing ? 'Se șterge istoricul…' : 'Șterge istoricul'}
      </button>}
    </div>
    {clearError && <Notice state="error" title="Istoricul nu a putut fi șters" />}
    {load.state === 'loading' && <Notice state="loading" title="Se încarcă firmele vizitate" />}
    {load.state === 'error' && !sessionExpired && <Notice state="error" title="Firmele vizitate nu s-au încărcat" retry={retry} error={load.error} />}
    {load.state === 'success' && visits.length === 0 && <Notice state="empty" title="Nu ai vizitat încă nicio firmă." />}
    {visits.length > 0 && <ul className="panel directory-list" aria-label="Firme vizitate">
      {visits.map(visit => <li className="flow between" key={visit.euid}>
        <a className="button" href={`/firma/${encodeURIComponent(visit.euid)}`}><span>{visit.name}</span></a>
        <small>Vizitată la <time dateTime={visit.last_visited_at}>{visitedAt.format(new Date(visit.last_visited_at))} UTC</time></small>
      </li>)}
    </ul>}
  </>;
}
