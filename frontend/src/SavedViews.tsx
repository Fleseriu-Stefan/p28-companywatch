import { formatDate, useRead, type SavedView } from './api';
import { Notice } from './components';

type SavedViewSummary = Pick<SavedView, 'slug' | 'kind'> & { edition: string; created_at: string };

const kinds = { search: 'Căutare', analysis: 'Analiză' };
const createdAt = new Intl.DateTimeFormat('ro-RO', {
  dateStyle: 'short', timeStyle: 'medium', timeZone: 'UTC',
});

export function SavedViews() {
  const { load, retry } = useRead<{ items: SavedViewSummary[] }>('/saved-views');
  const views = load.state === 'success' ? load.data.items : [];
  return <>
    <h1>Vizualizări salvate</h1>
    {load.state === 'loading' && <Notice state="loading" title="Se încarcă vizualizările salvate" />}
    {load.state === 'error' && <Notice state="error" title="Vizualizările salvate nu s-au încărcat" retry={retry} error={load.error} />}
    {load.state === 'success' && views.length === 0 && <Notice state="empty" title="Nu există vizualizări salvate">
      <a href="/analiza">Deschide analiza</a>
    </Notice>}
    {views.length > 0 && <ul className="panel saved-views-list" aria-label="Vizualizări disponibile">
      {views.map(view => <li className="flow between" key={view.slug}>
        <a className="button" href={`/v/${encodeURIComponent(view.slug)}`}><span>{view.slug}</span></a>
        <div className="flow">
          <small>{kinds[view.kind]}</small>
          <small>Ediția din <time dateTime={view.edition}>{formatDate(view.edition)}</time></small>
          <small>Salvată la <time dateTime={view.created_at}>{createdAt.format(new Date(view.created_at))} UTC</time></small>
        </div>
      </li>)}
    </ul>}
  </>;
}
